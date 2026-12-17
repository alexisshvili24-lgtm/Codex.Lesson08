"""Synthetic provider SSE, actual ASGI streaming and real local MCP.
Only TESTER runs these tests; no external network or real credentials.
"""
import asyncio
from contextlib import asynccontextmanager, closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx

from backend.config import Config, ROOT
from backend.contracts import Operation
from backend.journal import JournalUnavailable
from backend.llm_probe import reply_prefix, expected_reply, TOOL
from backend.llm_stream import LLMError, URL, cost_from_usage, http_transport
from backend.main import create_app
from backend.settings import LLM
from test_backend import bounded_async, request
from test_settings import MemorySource, SyntheticKeyMetadata

KEY="synthetic-task15-credential"
EXPECTED="Ресторан открыт с 12:00 до 24:00. Вместимость столиков: 2, 4 и 10 гостей."
PATH="/api/settings/llm-probe"
JSON_HEADERS=[(b"content-type",b"application/json")]


def frame(obj):
    return ("data: "+json.dumps(obj,ensure_ascii=False)+"\r\n\r\n").encode("utf-8")


def delta(value,finish=None,**meta):
    return frame({"id":"synthetic-completion","model":LLM,
                  "choices":[{"index":0,"delta":value,"finish_reason":finish}],**meta})


def usage(value):
    # Preserve exact wire decimal representation, not a Python float.
    return ('data: {"choices":[],"usage":{"total_tokens":12,"cost_rub":'+value+'}}\n\n').encode()


def tool_frames(name=TOOL,cost="0.00123456789"):
    return [delta({"tool_calls":[{"index":0,"id":"call_1","type":"function",
                                  "function":{"name":name,"arguments":"{"}}]}),
            delta({"tool_calls":[{"index":0,"function":{"arguments":"}"}}]}),
            delta({},"tool_calls"),usage(cost),b"data: [DONE]\n\n"]


def final_frames(text=EXPECTED,*,single=False,raw=None,cost="0.00234567891"):
    source=raw if raw is not None else json.dumps(
        {"reply_text":text,"action":"info","slots":{}},ensure_ascii=False)
    parts=[source] if single else [source[:31],source[31:58],source[58:]]
    return [*(delta({"content":part}) for part in parts if part),
            delta({},"stop"),*([] if cost is None else [usage(cost)]),b"data: [DONE]\n\n"]


class Response:
    def __init__(self,frames,status=200,media="text/event-stream",gate=None,break_body=False):
        self.frames=frames
        self.status_code=status
        self.headers={"content-type":media}
        self.gate=gate
        self.break_body=break_body

    async def aiter_bytes(self):
        for index,packet in enumerate(self.frames):
            if index==1 and self.gate is not None:
                await asyncio.wait_for(self.gate.wait(),timeout=8)
            # Exercise arbitrary byte and UTF-8 boundaries.
            split=max(1,len(packet)//2)
            yield packet[:split]
            yield packet[split:]
        if self.break_body:
            raise httpx.ReadError("synthetic transport")


class ProbeTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg=Config(db_path=Path(tmp.name)/"data.sqlite3",log_path=Path(tmp.name)/"events.jsonl")
        self.vault=MemorySource()
        self.responses=[]
        self.calls=[]
        self.after_first=None
        self.metadata=SyntheticKeyMetadata()
        self.app=create_app(self.cfg,secret_source=self.vault,llm_transport=self.transport,provider_transport=self.metadata)

    @asynccontextmanager
    async def transport(self,key,payload):
        self.assertEqual(key,KEY)
        self.calls.append(payload)
        if not self.responses:
            raise AssertionError("Unexpected paid request")
        value=self.responses.pop(0)
        if isinstance(value,Exception):
            raise value
        try:
            yield value
        finally:
            if len(self.calls)==1 and self.after_first is not None:
                self.after_first()

    async def save(self):
        status,_,raw=await request(self.app,"/api/settings/key","PUT",
                                    json.dumps({"api_key":KEY}).encode(),JSON_HEADERS,timeout=25)
        self.assertEqual(status,200)
        self.assertNotIn(KEY.encode(),raw)

    def good_responses(self,**kwargs):
        self.responses=[Response(tool_frames()),Response(final_frames(**kwargs))]

    async def api(self,data=None,headers=JSON_HEADERS):
        status,h,raw=await request(self.app,PATH,"POST",
            json.dumps(data if data is not None else {"confirm_paid":True,"probe_id":uuid4().hex}).encode(),
            headers,timeout=25)
        self.assertNotIn(KEY.encode(),raw)
        self.assertEqual(h[b"cache-control"],b"no-store")
        if status==200:
            self.assertTrue(h[b"content-type"].startswith(b"application/x-ndjson"))
            return status,[json.loads(line) for line in raw.splitlines()]
        return status,json.loads(raw)

    def query(self,sql):
        with closing(sqlite3.connect(self.cfg.db_path)) as conn:
            conn.row_factory=sqlite3.Row
            return [dict(row) for row in conn.execute(sql)]

    def costs(self):
        return self.query("SELECT status,cost_status,cost_rub,operation_id,call_id,dialog_id FROM usage_events ORDER BY rowid")

    def no_secret(self):
        self.assertNotIn(KEY.encode(),self.cfg.log_path.read_bytes())
        self.assertNotIn(KEY.encode(),self.cfg.db_path.read_bytes())

    def terminal(self,result,kind,code=None):
        status,events=result
        self.assertEqual(status,200)
        self.assertEqual(events[-1]["type"],kind)
        self.assertEqual(sum(event["type"] in ("result","error") for event in events),1)
        if code:
            self.assertEqual(events[-1]["code"],code)
        return events

    @bounded_async
    async def test_real_mcp_streaming_json_and_exact_costs(self):
        self.good_responses()
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            events=self.terminal(await self.api(),"result")
            self.assertEqual(events[-1]["text"],EXPECTED)
            self.assertGreaterEqual(events[-1]["text_updates"],2)
            self.assertEqual(events[-1]["calls"],2)
            self.assertEqual(self.metadata.calls,[KEY,KEY,KEY])
            updates=[e for e in events if e["type"]=="key_usage"]
            self.assertEqual(len(updates),2)
            self.assertTrue(all(e["key_usage_rub"]=="12.345678901" and not e["key_usage_stale"] for e in updates))
            self.assertTrue(events[-1]["all_costs_actual"])
            self.assertEqual([x["tool_choice"] for x in self.calls],["required","none"])
            for p in self.calls:
                self.assertEqual(p["model"],LLM)
                self.assertTrue(p["stream"])
                self.assertEqual(p["response_format"],{"type":"json_object"})
                self.assertEqual([t["function"]["name"] for t in p["tools"]],[TOOL])
                self.assertNotIn(KEY,json.dumps(p))
            tool=self.calls[1]["messages"][-1]
            self.assertEqual((tool["role"],tool["tool_call_id"]),("tool","call_1"))
            self.assertEqual(json.loads(tool["content"])["data"]["open_hour"],12)
            costs=self.costs()
            self.assertEqual([x["cost_rub"] for x in costs],["0.00123456789","0.00234567891"])
            self.assertEqual([x["status"] for x in costs],["ok","ok"])
            self.assertEqual(len({x["operation_id"] for x in costs}),1)
            self.assertEqual(len({x["call_id"] for x in costs}),2)
            self.assertTrue(all(x["dialog_id"] is None for x in costs))
            self.assertEqual([e for e in events if e["type"]=="cost"][-1]["totals"]["total_rub"],"0.00358024680")
            self.assertEqual(self.query("SELECT count(*) AS n FROM reservations"),[{"n":20}])
            logs=self.app.state.journal.read_events()
            self.assertTrue(any(x["component"]=="mcp" and x["operation"]=="tools/call" for x in logs))
            self.assertTrue(any(x["component"]=="llm" and x["step"]=="raw_frame" for x in logs))
            self.assertEqual(sum(x["component"]=="llm" and x["step"]=="request" for x in logs),2)
        self.no_secret()

    @bounded_async
    async def test_partial_text_forwarded_before_provider_finishes(self):
        gate=asyncio.Event()
        self.responses=[Response(tool_frames()),Response(final_frames(),gate=gate)]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            body=json.dumps({"confirm_paid":True,"probe_id":uuid4().hex}).encode()
            scope={"type":"http","asgi":{"version":"3.0","spec_version":"2.4"},
                   "http_version":"1.1","method":"POST","scheme":"http","path":PATH,
                   "raw_path":PATH.encode(),"query_string":b"","root_path":"",
                   "headers":JSON_HEADERS,"client":("127.0.0.1",1),
                   "server":("127.0.0.1",8768),"state":{}}
            sent=False
            complete=asyncio.Event()
            events=[]
            starts=[]
            async def receive():
                nonlocal sent
                if not sent:
                    sent=True
                    return {"type":"http.request","body":body,"more_body":False}
                await complete.wait()
                return {"type":"http.disconnect"}
            async def send(message):
                if message["type"]=="http.response.start":
                    starts.append(message)
                else:
                    for line in message.get("body",b"").splitlines():
                        event=json.loads(line)
                        events.append(event)
                        if event["type"]=="text" and not gate.is_set():
                            self.assertNotEqual(event["text"],EXPECTED)
                            self.assertTrue(message["more_body"])
                            gate.set()
                    if not message.get("more_body",False):
                        complete.set()
            await asyncio.wait_for(self.app(scope,receive,send),timeout=25)
            self.assertTrue(gate.is_set() and complete.is_set())
            self.assertEqual(len(starts),1)
            self.assertEqual(events[-1]["type"],"result")

    @bounded_async
    async def test_explicit_consent_missing_key_and_origin(self):
        async with self.app.router.lifespan_context(self.app):
            for value in ({"confirm_paid":False,"probe_id":uuid4().hex},
                          {"confirm_paid":1,"probe_id":uuid4().hex},
                          {"confirm_paid":True,"probe_id":"bad"},
                          {"confirm_paid":True,"probe_id":uuid4().hex,"prompt":"custom"}):
                status,result=await self.api(value)
                self.assertEqual((status,result["error"]["code"]),(422,"INVALID_INPUT"))
            self.terminal(await self.api(),"error","KEY_MISSING")
            status,result=await self.api(headers=JSON_HEADERS+
                [(b"host",b"127.0.0.1:8768"),(b"origin",b"https://untrusted.invalid")])
            self.assertEqual((status,result["error"]["code"]),(403,"ORIGIN_REJECTED"))
            self.assertEqual(self.costs(),[])
            self.assertEqual(self.calls,[])

    @bounded_async
    async def test_transport_failure_is_one_separate_unknown_attempt(self):
        self.responses=[httpx.ConnectError("synthetic"),Response(tool_frames()),Response(final_frames())]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            events=self.terminal(await self.api(),"error","LLM_TRANSPORT")
            rows=self.costs()
            self.assertEqual(len(self.calls),1)
            self.assertEqual(len(self.responses),2)
            self.assertEqual(len(rows),1)
            self.assertEqual((rows[0]["status"],rows[0]["cost_status"],rows[0]["cost_rub"]),("error","unknown",None))
            self.assertEqual([x for x in events if x["type"]=="cost"][-1]["totals"]["unknown_count"],1)
            self.assertFalse(any(x["type"]=="reset" for x in events))

    @bounded_async
    async def test_second_step_transport_failure_stops_without_retry(self):
        self.responses=[Response(tool_frames()),httpx.ReadError("synthetic"),Response(final_frames())]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(),"error","LLM_TRANSPORT")
            self.assertEqual(len(self.calls),2)
            self.assertEqual(len(self.responses),1)
            self.assertEqual([r["cost_status"] for r in self.costs()],["actual","unknown"])

    @bounded_async
    async def test_explicit_http_error_even_broken_body_never_retries(self):
        self.responses=[Response([],status=401,media="application/json",break_body=True)]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(),"error","LLM_INVALID_KEY")
            self.assertEqual(len(self.calls),1)
            self.assertEqual(len(self.costs()),1)

    @bounded_async
    async def test_invalid_json_does_not_retry_and_cost_is_preserved(self):
        self.responses=[Response(tool_frames()),Response(final_frames(raw='{"reply_text":"oops","action":"info"}'))]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(),"error","LLM_JSON_CONTRACT")
            self.assertEqual(len(self.calls),2)
            self.assertEqual([r["cost_rub"] for r in self.costs()],["0.00123456789","0.00234567891"])

    @bounded_async
    async def test_forbidden_write_tool_never_executed(self):
        self.responses=[Response(tool_frames("create_reservation"))]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(),"error","LLM_TOOL_REJECTED")
            self.assertEqual(len(self.calls),1)
            self.assertEqual(self.query("SELECT count(*) AS n FROM reservations"),[{"n":20}])
            self.assertFalse(any(x["component"]=="mcp" and x["operation"]=="tools/call"
                                 for x in self.app.state.journal.read_events()))

    @bounded_async
    async def test_single_chunk_does_not_prove_progressive_text(self):
        self.good_responses(single=True)
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(),"error","LLM_STREAM_NOT_DEMONSTRATED")
            self.assertEqual(len(self.calls),2)

    @bounded_async
    async def test_replay_does_not_charge_again(self):
        self.good_responses()
        data={"confirm_paid":True,"probe_id":uuid4().hex}
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(data),"result")
            self.terminal(await self.api(data),"error","PROBE_REPLAY")
            self.assertEqual(len(self.calls),2)
            self.assertEqual(len(self.costs()),2)

    @bounded_async
    async def test_key_deleted_between_calls_stops_second_paid_step(self):
        self.responses=[Response(tool_frames())]
        self.after_first=lambda:self.app.state.settings_service.delete_key(Operation.new())
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(),"error","KEY_CHANGED")
            self.assertEqual(len(self.calls),1)
            self.assertEqual(self.costs()[0]["cost_rub"],"0.00123456789")

    @bounded_async
    async def test_missing_usage_is_unknown_not_free(self):
        self.good_responses(cost=None)
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            events=self.terminal(await self.api(),"result")
            self.assertFalse(events[-1]["all_costs_actual"])
            self.assertEqual(self.costs()[1]["cost_status"],"unknown")
            self.assertIsNone(self.costs()[1]["cost_rub"])

    @bounded_async
    async def test_final_http_audit_failure_does_not_emit_success(self):
        self.good_responses()
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            journal=self.app.state.journal
            original=journal.write
            def fail(**kw):
                if kw["component"]=="http" and kw["operation"]==PATH and kw["step"]=="response":
                    raise JournalUnavailable("synthetic failure")
                return original(**kw)
            with patch.object(journal,"write",side_effect=fail):
                self.terminal(await self.api(),"error","JOURNAL_UNAVAILABLE")
            self.assertEqual(len(self.calls),2)
            self.assertEqual(len(self.costs()),2)

    @bounded_async
    async def test_secret_reflection_in_provider_metadata_is_not_returned(self):
        bad=[delta({"tool_calls":[{"index":0,"id":"call_1","type":"function",
             "function":{"name":TOOL,"arguments":"{}"}}]},model=KEY),
             delta({},"tool_calls"),usage("0.001"),b"data: [DONE]\n\n"]
        self.responses=[Response(bad)]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.terminal(await self.api(),"error","LLM_FORMAT")
            self.assertEqual(len(self.calls),1)
        self.no_secret()

    def test_prefix_and_exact_decimal_contract(self):
        self.assertEqual(reply_prefix(r'{"reply_text":"\u0420\u04'),"Р")
        self.assertEqual(reply_prefix(r'{"reply_text":"Ресторан открыт'),"Ресторан открыт")
        self.assertEqual(reply_prefix(r'{"action":"info","reply_text":"bad'),"bad")
        self.assertEqual(reply_prefix(r'{"slots":{"name":"reply_text","reply_text":"nested"},"action":"visit","reply_text":"Сколь'),"Сколь")
        self.assertEqual(reply_prefix(r'{"slots":{"reply_text":"nested"}'),"")
        self.assertEqual(reply_prefix(r'{"action":"visit","slots":{"name":"x\"}'),"")
        self.assertEqual(reply_prefix(r'{"action":"visit","reply_text":"\uD83D'),"")
        self.assertEqual(reply_prefix(r'{"action":"visit","reply_text":"\uD83D\uDE00'),"😀")
        self.assertEqual(reply_prefix(r'{"slots":{},"reply_text":"а\"б\\в"}'), 'а"б\\в')
        self.assertEqual(reply_prefix(r'{"action":"visit","reply_text":null}'),"")
        self.assertEqual(reply_prefix(r'{"reply\u005ftext":"да"}'),"да")
        self.assertEqual(cost_from_usage({"cost_rub":Decimal("0.0000123456789")}).cost_rub,
                         Decimal("0.0000123456789"))
        self.assertEqual(cost_from_usage({"cost_rub":Decimal("NaN")}).cost_status,"unknown")

    def test_task15_launch_and_fixed_endpoint_contract(self):
        previous=json.loads((ROOT/".bridge/tasks/task-14/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-15/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":15,"branch":"bridge/task-15","worktree":"task-15"})
        self.assertEqual(URL,"https://polza.ai/api/v1/chat/completions")
        html=(ROOT/"index.html").read_text(encoding="utf-8")
        self.assertIn('id="llm-probe"',html)
        self.assertIn("Проверить DeepSeek (платно)",html)


if __name__=="__main__":
    unittest.main()
