"""Synthetic SSE + actual MCP + SQLite and ASGI chat tests. TESTER only."""
import asyncio
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4
from zoneinfo import ZoneInfo
from unittest.mock import patch

from backend.config import Config, ROOT
from backend.contracts import Operation
from backend.booking_tools import WriteGrant
from backend.dialog_agent import Slots, Plan, ExtractedPlan, CancelIntent, parse_plan, normalize_plan, choose_tool, READ_TOOLS, LOCAL_REPLY, CalendarPlan, CalendarReply, normalize_calendar, allowed_dates, cancel_parameters, FACT_MARKER, CANCEL_ABSENT, CAPACITY_TEXT
from backend.dialog_agent import FIRST_CONTRACT, FIRST_INTEGRATION_CONTRACT, declarations
from backend.llm_stream import LLMError
from backend.schema import BOOKING_PROMPT, CANCELLATION_PROMPT, DIALOG_PROMPT
from backend.dialog_store import EMPTY
from backend.main import create_app
from backend.journal import JournalUnavailable
from test_backend import bounded_async, request
from test_llm_probe import Response, delta, usage, KEY, EXPECTED, JSON_HEADERS
from test_settings import MemorySource, SyntheticKeyMetadata

NOW=datetime(2026,12,10,10,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
PATH="/api/dialogs/turn"


def slots(**updates):
    return {**EMPTY,**updates}


def wire_slots(s,now=NOW):
    """Project legacy fixture data into the new provider-facing shape.
    Expected persisted slots and server arithmetic assertions are unchanged."""
    values=dict(s)
    weekday=values.pop("weekday",None)
    offset=values.pop("day_offset",None)
    if "date" not in values:
        if offset is None and weekday is not None and weekday!=now.weekday():
            offset=(weekday-now.weekday())%7
        values["date"]=(now.date()+timedelta(days=offset)).isoformat() if offset is not None else None
    return values


def wire_plan(value,now=NOW):
    return {**value,"slots":wire_slots(value["slots"],now)} if "slots" in value else value


def json_frames(value,cost="0.00123456789",now=NOW):
    s=json.dumps(wire_plan(value,now),ensure_ascii=False)
    return [delta({"content":s[:32]}),delta({"content":s[32:64]}),delta({"content":s[64:]}),
            delta({},"stop"),*([] if cost is None else [usage(cost)]),b"data: [DONE]\n\n"]


def tool_frames(name,args,cost="0.00234567891",now=NOW):
    if name in (*READ_TOOLS,LOCAL_REPLY):
        args=wire_plan(args,now)
    elif name=="cancel_reservation":
        args=wire_slots(args,now)
    return [delta({"tool_calls":[{"index":0,"id":"call_dialog","type":"function",
                         "function":{"name":name,"arguments":json.dumps(args,ensure_ascii=False)}}]}),
            delta({},"tool_calls"),*([] if cost is None else [usage(cost)]),b"data: [DONE]\n\n"]


class WaitingResponse(Response):
    """The provider sends a heartbeat or reasoning, then stalls."""
    def __init__(self,frames):
        super().__init__(frames)
        self.ready=asyncio.Event()
        self.closed=asyncio.Event()

    async def aiter_bytes(self):
        try:
            for packet in self.frames:
                yield packet
            self.ready.set()
            await asyncio.Event().wait()
        finally:
            self.closed.set()


class DialogTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg=Config(db_path=Path(tmp.name)/"data.sqlite3",log_path=Path(tmp.name)/"events.jsonl")
        self.vault=MemorySource()
        self.responses=[]
        self.calls=[]
        self.metadata=SyntheticKeyMetadata()
        self.app=self.new_app()

    def new_app(self):
        app=create_app(self.cfg,secret_source=self.vault,llm_transport=self.transport,provider_transport=self.metadata)
        app.state.dialog_agent.store.now=lambda:NOW
        app.state.restaurant_mcp.tools.clock=lambda:NOW
        return app

    @asynccontextmanager
    async def transport(self,key,payload):
        self.assertEqual(key,KEY)
        self.calls.append(payload)
        if not self.responses:
            raise AssertionError("Unexpected synthetic request")
        yield self.responses.pop(0)

    async def api(self,path,method="GET",value=None,app=None,headers=JSON_HEADERS):
        status,_,raw=await request(app or self.app,path,method,
            json.dumps(value,ensure_ascii=False).encode() if value is not None else b"",headers,timeout=27)
        self.assertNotIn(KEY.encode(),raw)
        return status,json.loads(raw)

    async def good(self,path,method="GET",value=None,app=None):
        status,payload=await self.api(path,method,value,app)
        self.assertEqual(status,200,payload)
        self.assertTrue(payload["ok"])
        return payload["data"]

    async def create(self):
        return await self.good("/api/dialogs","POST",{})

    async def save(self):
        await self.good("/api/settings/key","PUT",{"api_key":KEY})

    async def turn(self,ident,text,turn_id=None,proposal_id=None):
        data={"dialog_id":ident,"turn_id":turn_id or uuid4().hex,"text":text,"proposal_id":proposal_id}
        status,h,raw=await request(self.app,PATH,"POST",json.dumps(data,ensure_ascii=False).encode(),JSON_HEADERS,timeout=27)
        self.assertEqual(status,200)
        self.assertTrue(h[b"content-type"].startswith(b"application/x-ndjson"))
        self.assertNotIn(KEY.encode(),raw)
        events=[json.loads(line) for line in raw.splitlines()]
        self.assertEqual(sum(e["type"] in ("result","error") for e in events),1)
        return events

    def queue(self,action,s,text,tool=None,args=None,cost="0.00345678912"):
        # Native semantic tool arguments are the extracted plan. MCP receives
        # only canonical arguments calculated by the server, not this envelope.
        now=self.app.state.dialog_agent.store.now()
        if tool:
            self.responses.append(Response(tool_frames(tool,{"action":action,"slots":s},now=now)))
            self.responses.append(Response(json_frames({"reply_text":text,"action":action,"slots":s},cost=cost,now=now)))
        else:
            self.responses.append(Response(tool_frames(LOCAL_REPLY,{"reply_text":text,"action":action,"slots":s},cost=cost,now=now)))

    def query(self,sql):
        with closing(sqlite3.connect(self.cfg.db_path)) as conn:
            conn.row_factory=sqlite3.Row
            return [dict(row) for row in conn.execute(sql)]

    def result(self,events):
        self.assertEqual(events[-1]["type"],"result",events[-1])
        return events[-1]["dialog"]

    @bounded_async
    async def test_prompt_editor_shows_actual_default_and_saved_override(self):
        path="/api/prompt/editor"
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            defaults=await self.good(path)
            self.assertEqual(defaults["sequential"],FIRST_CONTRACT)
            self.assertIn(FIRST_INTEGRATION_CONTRACT,defaults["sequential_rules"])
            self.assertIn("[[REDIRECT]]",defaults["realtime_rules"])
            self.assertIn("[[FACTS]]",defaults["sequential_final"])
            await self.good(path,"PUT",{"mode":"realtime","text":"Голосовая инструкция"})
            await self.good(path,"PUT",{"mode":"sequential","text":"Текстовая инструкция"})
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            saved=await self.good(path)
            self.assertEqual(saved["realtime"],"Голосовая инструкция")
            self.assertEqual(saved["sequential"],"Текстовая инструкция")
            ident=(await self.create())["id"]
            self.queue("other",slots(),"На какой день нужен столик?")
            self.result(await self.turn(ident,"Хочу забронировать столик"))
            system=self.calls[-1]["messages"][0]["content"]
            self.assertTrue(system.startswith(saved["sequential"]+"\n"))
            self.assertIn(FIRST_INTEGRATION_CONTRACT,system)
            self.assertNotIn(saved["realtime"],system)

    @bounded_async
    async def test_info_native_tool_mcp_streaming_cost_and_history(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("info",slots(),FACT_MARKER+" Чем ещё помочь?","get_restaurant_info",{})
            events=await self.turn(ident,"Какие часы работы?")
            d=self.result(events)
            self.assertEqual(d["turns"][0]["reply_text"],EXPECTED+" Чем ещё помочь?")
            self.assertEqual(d["turns"][0]["state"],"completed")
            self.assertEqual(d["costs"]["total_rub"],"0.00580246803")
            self.assertEqual(len([e for e in events if e["type"]=="cost"]),2)
            self.assertGreaterEqual(len([e for e in events if e["type"]=="text"]),2)
            self.assertEqual([x["tool_choice"] for x in self.calls],["required","none"])
            self.assertEqual(self.metadata.calls,[KEY,KEY,KEY])
            self.assertEqual(len(self.calls[1]["tools"]),1)
            self.assertNotIn("response_format",self.calls[0])
            self.assertEqual(self.calls[1]["response_format"],{"type":"json_object"})
            self.assertIn(LOCAL_REPLY,[t["function"]["name"] for t in self.calls[0]["tools"]])
            self.assertNotIn('"title":',json.dumps(self.calls[0]["tools"]))
            self.assertLess(len(self.calls[1]["messages"][0]["content"]),len(self.calls[0]["messages"][0]["content"]))
            first=self.calls[0]["messages"][0]["content"]
            final=self.calls[1]["messages"][0]["content"]
            self.assertTrue(first.startswith(FIRST_CONTRACT+"\n"+FIRST_INTEGRATION_CONTRACT+"\nДанные сервера: "))
            self.assertNotIn(FIRST_CONTRACT,final)
            self.assertNotIn(FIRST_INTEGRATION_CONTRACT,final)
            self.assertTrue(final.startswith(DIALOG_PROMPT))
            self.assertIn("[[FACTS]]",final)
            for payload in self.calls:
                self.assertEqual(payload["max_tokens"],2048)
                self.assertTrue(payload["stream"])
                self.assertNotIn("provider",payload)
                self.assertNotIn("reasoning",payload)
            self.assertEqual(self.calls[1]["messages"][-1]["tool_call_id"],"call_dialog")
            self.assertEqual(json.loads(self.calls[1]["messages"][-1]["content"])["data"]["open_hour"],12)
            self.assertTrue(all(set(t["function"]["name"] for t in p["tools"])<=set((*READ_TOOLS,LOCAL_REPLY)) for p in self.calls))
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.assertEqual(self.query("SELECT DISTINCT dialog_id FROM usage_events"),[{"dialog_id":ident}])
            self.assertEqual(self.query("SELECT count(DISTINCT call_id) AS n FROM usage_events"),[{"n":2}])
            logs=self.app.state.journal.read_events()
            self.assertTrue(any(x["component"]=="mcp" and x["operation"]=="tools/call" and x["dialog_id"]==ident for x in logs))
        self.assertNotIn(KEY.encode(),self.cfg.log_path.read_bytes())

    @bounded_async
    async def test_clarification_and_resume_updated_prompt(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("visit",slots(name="Анна"),"На какой день планируете визит?")
            self.result(await self.turn(ident,"Меня зовут Анна."))
            self.assertEqual(len(self.calls),1)
            await self.good("/api/prompt","PUT",{"text":"Новый общий промпт. Уточняй параметры."})
        app=self.new_app()
        self.app=app
        async with app.router.lifespan_context(app):
            stored=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(stored["slots"]["name"],"Анна")
            self.assertEqual(len(stored["turns"]),1)
            self.assertEqual((await self.good("/api/prompt"))["text"],"Новый общий промпт. Уточняй параметры.")
            s=slots(name="Анна",weekday=4,day_offset=1)
            self.queue("visit",s,"Сколько будет гостей?")
            updated=self.result(await self.turn(ident,"Завтра."))
            self.assertEqual(updated["slots"],s)
            self.assertEqual(len(updated["turns"]),2)
            self.assertIn("Новый общий промпт",self.calls[1]["messages"][0]["content"])
            self.assertIn(FIRST_CONTRACT,self.calls[1]["messages"][0]["content"])
            self.assertEqual(self.calls[1]["messages"][1]["content"],"Меня зовут Анна.")
            self.assertEqual(self.calls[1]["messages"][2]["content"],"На какой день планируете визит?")
            clean=await self.create()
            self.assertEqual(clean["slots"],EMPTY)
            self.assertEqual(clean["turns"],[])
            self.assertEqual(clean["costs"]["total_rub"],"0")
            self.assertEqual(len(await self.good("/api/dialogs")),2)

    @bounded_async
    async def test_availability_native_mcp_and_no_booking(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            s=slots(name="Анна",weekday=4,day_offset=1,guests=4,start_hour=21,end_hour=22,duration_hours=1)
            args={k:s[k] for k in ("weekday","day_offset","guests","start_hour","end_hour")}
            self.queue("visit",s,FACT_MARKER,"check_availability",args)
            d=self.result(await self.turn(ident,"Анна, завтра четверо с 21 до 22, забронируйте."))
            self.assertTrue(d["availability_checked"])
            self.assertIsNotNone(d["proposal"])
            self.assertIsNone(d["reservation"])
            self.assertEqual(d["slots"],s)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM processed_operations"),[{"n":0}])

    @bounded_async
    async def test_past_and_cancel_do_not_call_mcp_or_write(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.app.state.dialog_agent.store.now=lambda:NOW.replace(hour=22)
            s=slots(weekday=3,day_offset=0,guests=2,start_hour=18,end_hour=20,duration_hours=2)
            self.queue("availability",s,FACT_MARKER)
            d=self.result(await self.turn(ident,"Сегодня на двоих с 18 до 20."))
            self.assertFalse(d["availability_checked"])
            self.responses.append(Response(tool_frames(LOCAL_REPLY,{"reply_text":FACT_MARKER,"action":"cancel","slots":s})))
            self.result(await self.turn(ident,"Отмени бронь"))
            self.assertEqual(len(self.calls),2)
            self.assertTrue(all(p["tool_choice"]=="required" for p in self.calls))
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])

    @bounded_async
    async def test_missing_key_user_turn_saved_and_no_provider_call(self):
        async with self.app.router.lifespan_context(self.app):
            ident=(await self.create())["id"]
            events=await self.turn(ident,"Привет")
            self.assertEqual(events[-1]["code"],"KEY_MISSING")
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(d["turns"][0]["state"],"error")
            self.assertEqual(d["turns"][0]["user_text"],"Привет")
            self.assertEqual(self.calls,[])
            self.assertEqual(d["costs"]["total_rub"],"0")

    @bounded_async
    async def test_invalid_key_real_turn_does_not_retry_and_keeps_history(self):
        # An actual dialog uses the same adapter as the compatibility probe.
        # Explicit HTTP 401 must remain terminal even if its body is broken.
        self.responses=[Response([],status=401,media="application/json",break_body=True)]
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            tid=uuid4().hex
            events=await self.turn(ident,"Проверка неверного ключа",tid)
            self.assertEqual(events[-1]["code"],"LLM_INVALID_KEY")
            self.assertEqual(events[-1]["message"],"Провайдер отклонил API-ключ.")
            self.assertFalse(any(e["type"] in ("text","result") for e in events))
            self.assertEqual(len([e for e in events if e["type"]=="cost"]),1)
            self.assertEqual(len(self.calls),1)
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(d["turns"][0]["error_code"],"LLM_INVALID_KEY")
            self.assertEqual(d["turns"][0]["state"],"error")
            self.assertEqual(d["turns"][0]["user_text"],"Проверка неверного ключа")
            self.assertIsNone(d["turns"][0]["reply_text"])
            self.assertEqual(d["costs"]["count"],1)
            self.assertEqual(d["costs"]["unknown_count"],1)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.assertEqual((await self.turn(ident,"Проверка неверного ключа",tid))[-1]["code"],"TURN_REPLAY")
            self.assertEqual(len(self.calls),1)

    @bounded_async
    async def test_invalid_plan_and_unsupported_tool_stop_without_success(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.responses=[Response(json_frames({"action":"confirmed","slots":{}}))]
            self.assertEqual((await self.turn(ident,"Подтверди"))[-1]["code"],"LLM_JSON_CONTRACT")
            self.responses=[Response(tool_frames("create_reservation",{}))]
            self.assertEqual((await self.turn(ident,"Создай бронь"))[-1]["code"],"LLM_TOOL_REJECTED")
            self.assertEqual(len(self.calls),2)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual([x["state"] for x in d["turns"]],["error","error"])

    @bounded_async
    async def test_reply_order_replays_real_tomorrow_single_content_frame(self):
        # Minimal synthetic reconstruction of the owner-observed incident:
        # only public contract fields, no actual provider IDs/logs or secrets.
        monday=datetime(2026,12,14,9,42,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.app.state.dialog_agent.store.now=lambda:monday
        self.app.state.restaurant_mcp.tools.clock=lambda:monday
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("visit",slots(),"На какой день планируете визит?")
            self.result(await self.turn(ident,"Привет. Я хочу забронировать столик."))
            s=slots(weekday=1,day_offset=1)
            text="Сколько будет гостей?"
            self.queue("visit",s,text)
            self.responses[-1]=Response(tool_frames(LOCAL_REPLY,{"action":"visit","slots":s,"reply_text":text},cost="0.00345678912",now=monday))
            events=await self.turn(ident,"Давай на завтра.")
            d=self.result(events)
            self.assertEqual([e["text"] for e in events if e["type"]=="text"],[text])
            self.assertEqual(events[-1]["text_updates"],1)
            self.assertEqual(d["turns"][-1]["reply_text"],text)
            self.assertEqual(d["turns"][-1]["state"],"completed")
            self.assertEqual(d["slots"],s)
            self.assertEqual(d["costs"]["total_rub"],"0.00691357824")
            self.assertEqual(d["costs"]["count"],2)
            self.assertEqual(len(self.calls),2)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.assertFalse(self.responses)

    @bounded_async
    async def test_reply_order_streams_late_field_and_rejects_changed_slots(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            s=slots()
            self.queue("info",s,FACT_MARKER,"get_restaurant_info",{})
            head=json.dumps({"action":"info","slots":wire_slots(s)},ensure_ascii=False)[:-1]+',"reply_text":'
            expected=EXPECTED+" Чем ещё помочь?"
            quoted=json.dumps(FACT_MARKER+" Чем ещё помочь?",ensure_ascii=False)
            self.responses[-1]=Response([delta({"content":head+quoted[:12]}),
                delta({"content":quoted[12:30]}),delta({"content":quoted[30:]+"}"}),
                delta({},"stop"),usage("0.00345678912"),b"data: [DONE]\n\n"])
            events=await self.turn(ident,"Какие часы работы?")
            d=self.result(events)
            texts=[e["text"] for e in events if e["type"]=="text"]
            self.assertGreaterEqual(len(texts),2)
            self.assertEqual(texts[-1],expected)
            self.assertTrue(all(expected.startswith(x) for x in texts))
            self.assertEqual(d["turns"][-1]["state"],"completed")
            # Correct text cannot authorize changed structured fields.
            self.queue("info",s,FACT_MARKER,"get_restaurant_info",{})
            self.responses[-1]=Response(json_frames({"action":"info","slots":slots(name="Подмена"),
                                                      "reply_text":FACT_MARKER},cost="0.00345678912"))
            events=await self.turn(ident,"Какие часы работы?")
            self.assertEqual(events[-1]["code"],"LLM_FACT_MISMATCH")
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(d["turns"][-1]["state"],"error")
            self.assertIsNone(d["turns"][-1]["reply_text"])
            self.assertEqual(d["slots"],s)
            self.assertEqual(d["costs"]["count"],4)
            self.assertEqual(len(self.calls),4)
            failed=[x for x in self.app.state.journal.read_events()
                    if x["component"]=="dialog" and x["step"]=="failed"]
            self.assertEqual(failed[-1]["error"]["validation"],{
                "action_matches":True,"slots_match":False,
                "stream_matches":True,"safe_prefix":True})
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])

    @bounded_async
    async def test_wrong_facts_never_stream_or_persist_as_reply(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("info",slots(),"Все столики свободны. Бронь создана.","get_restaurant_info",{})
            self.responses[-1]=Response(json_frames({"action":"info","slots":slots(),
                "reply_text":"Все столики свободны. Бронь создана."},cost="0.00345678912"))
            events=await self.turn(ident,"Какие столы?")
            self.assertEqual(events[-1]["code"],"LLM_FACT_MISMATCH")
            self.assertFalse(any(e["type"]=="text" and "Бронь создана" in e["text"] for e in events))
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(d["turns"][0]["state"],"error")
            self.assertIsNone(d["turns"][0]["reply_text"])
            self.assertEqual(d["costs"]["count"],2)

    @bounded_async
    async def test_replay_different_dialog_and_unknown_cost(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            a=(await self.create())["id"];b=(await self.create())["id"]
            tid=uuid4().hex
            self.queue("visit",slots(),"На какой день планируете визит?",cost=None)
            d=self.result(await self.turn(a,"Хочу стол",tid))
            self.assertEqual(d["costs"]["unknown_count"],1)
            self.assertEqual((await self.turn(a,"Хочу стол",tid))[-1]["code"],"TURN_REPLAY")
            self.assertEqual((await self.turn(b,"Повтор",tid))[-1]["code"],"TURN_REPLAY")
            self.assertEqual(len(self.calls),1)
            self.assertEqual((await self.good("/api/dialogs/get","POST",{"dialog_id":b}))["costs"]["count"],0)

    @bounded_async
    async def test_protected_text_origin_and_input_validation(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.assertEqual((await self.turn(ident,"мой "+KEY))[-1]["code"],"SECRET_IN_TEXT")
            status,p=await self.api("/api/prompt","PUT",{"text":KEY})
            self.assertEqual((status,p["error"]["code"]),(422,"SECRET_IN_TEXT"))
            status,p=await self.api("/api/prompt","PUT",{"text":"valid"},headers=JSON_HEADERS+
                [(b"host",b"127.0.0.1:8768"),(b"origin",b"https://untrusted.invalid")])
            self.assertEqual((status,p["error"]["code"]),(403,"ORIGIN_REJECTED"))
            status,p=await self.api(PATH,"POST",{"dialog_id":ident,"turn_id":"bad","text":"x"})
            self.assertEqual(status,422)
            self.assertEqual(len(self.calls),0)
            self.assertEqual(self.query("SELECT count(*) AS n FROM dialog_turns"),[{"n":0}])
        self.assertNotIn(KEY.encode(),self.cfg.log_path.read_bytes())
        self.assertNotIn(KEY.encode(),self.cfg.db_path.read_bytes())

    @bounded_async
    async def test_pending_restart_keeps_message_and_does_not_retry(self):
        async with self.app.router.lifespan_context(self.app):
            ident=(await self.create())["id"]
            tid=uuid4().hex
            ctx=Operation(operation_id=tid,dialog_id=ident,turn_id=tid)
            self.app.state.dialog_agent.store.begin(ctx,"Оборванная реплика")
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual((d["turns"][0]["state"],d["turns"][0]["error_code"]),("error","TURN_INTERRUPTED"))
            self.assertEqual((await self.turn(ident,"Оборванная реплика",tid))[-1]["code"],"TURN_REPLAY")
            self.assertEqual(self.calls,[])

    @bounded_async
    async def test_v3_migration_preserves_key_usage_and_rows(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("visit",slots(),"На какой день планируете визит?")
            self.result(await self.turn(ident,"Хочу стол"))
        before=self.query("SELECT * FROM usage_events")
        original=self.query("SELECT * FROM settings")
        with closing(sqlite3.connect(self.cfg.db_path)) as c, c:
            c.execute("DROP TABLE booking_proposals")
            c.execute("DROP TABLE dialog_turns")
            c.execute("DROP TABLE dialog_context")
            c.execute("DROP TABLE agent_prompt")
            c.execute("DROP INDEX usage_by_dialog")
            c.execute("DROP TABLE IF EXISTS yandex_settings")
            c.execute("PRAGMA user_version=3")
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":10}])
            self.assertEqual(self.query("SELECT * FROM usage_events"),before)
            self.assertEqual(self.query("SELECT * FROM settings"),original)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.assertEqual((await self.good("/api/dialogs/get","POST",{"dialog_id":ident}))["costs"]["count"],1)
            self.assertEqual(self.query("PRAGMA foreign_key_check"),[])

    @bounded_async
    async def test_schedule_and_oversize_group(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            s=slots(weekday=4,day_offset=1)
            text=("Свободные интервалы: пятница. Стол №1 (вместимость: 2): 12:00–20:00. "
                  "Стол №2 (вместимость: 4): 12:00–13:00, 15:00–24:00. "
                  "Стол №3 (вместимость: 10): 12:00–15:00, 20:00–24:00.")
            self.queue("schedule",s,FACT_MARKER,"get_day_schedule",{"weekday":4})
            self.assertEqual(self.result(await self.turn(ident,"Хочу бронь на завтра. В какое время и на сколько человек есть столики?"))["turns"][-1]["reply_text"],text)
            s=slots(weekday=4,day_offset=1,guests=15)
            self.queue("visit",s,FACT_MARKER)
            d=self.result(await self.turn(ident,"Нас 15"))
            self.assertEqual(d["turns"][-1]["reply_text"],CAPACITY_TEXT)
            self.assertEqual(d["slots"],s)
            self.assertIsNone(d["proposal"])
            self.assertFalse(d["availability_checked"])
            self.assertEqual(len(self.calls),3)
            self.assertEqual(d["costs"]["count"],3)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])

    @bounded_async
    async def test_asgi_partial_before_finish_and_concurrent_turn_blocked(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            other=(await self.create())["id"]
            gate=asyncio.Event()
            self.responses=[Response(tool_frames("get_restaurant_info",{"action":"info","slots":slots()})),
                Response(json_frames({"reply_text":FACT_MARKER+" Чем ещё помочь?","action":"info","slots":slots()}),gate=gate)]
            data={"dialog_id":ident,"turn_id":uuid4().hex,"text":"Какие часы работы?"}
            scope={"type":"http","asgi":{"version":"3.0","spec_version":"2.4"},"http_version":"1.1",
                   "method":"POST","scheme":"http","path":PATH,"raw_path":PATH.encode(),"query_string":b"",
                   "root_path":"","headers":JSON_HEADERS,"client":("127.0.0.1",1),"server":("127.0.0.1",8768),"state":{}}
            sent=False
            complete=asyncio.Event()
            events=[]
            async def receive():
                nonlocal sent
                if not sent:
                    sent=True
                    return {"type":"http.request","body":json.dumps(data,ensure_ascii=False).encode(),"more_body":False}
                await complete.wait()
                return {"type":"http.disconnect"}
            async def send(message):
                if message["type"]=="http.response.body":
                    for line in message.get("body",b"").splitlines():
                        event=json.loads(line)
                        events.append(event)
                        if event["type"]=="text" and not gate.is_set():
                            self.assertNotEqual(event["text"],EXPECTED+" Чем ещё помочь?")
                            self.assertTrue(message["more_body"])
                            self.assertEqual((await self.turn(other,"Параллельная реплика"))[-1]["code"],"TURN_BUSY")
                            gate.set()
                    if not message.get("more_body",False):
                        complete.set()
            await asyncio.wait_for(self.app(scope,receive,send),timeout=25)
            self.assertTrue(gate.is_set() and complete.is_set())
            self.assertEqual(events[-1]["type"],"result")
            self.assertEqual(len(self.calls),2)
            self.assertEqual((await self.good("/api/dialogs/get","POST",{"dialog_id":other}))["turns"],[])

    def test_v3_migration_failure_rolls_back(self):
        db=self.app.state.database
        db.initialize(Operation.new())
        before=self.query("SELECT * FROM reservations ORDER BY id")
        with closing(sqlite3.connect(self.cfg.db_path)) as c,c:
            c.execute("DROP TABLE booking_proposals")
            c.execute("DROP TABLE dialog_turns")
            c.execute("DROP TABLE dialog_context")
            c.execute("DROP TABLE agent_prompt")
            c.execute("DROP INDEX usage_by_dialog")
            c.execute("CREATE TABLE dialog_context (bad TEXT)")
            c.execute("DROP TABLE IF EXISTS yandex_settings")
            c.execute("PRAGMA user_version=3")
        with self.assertRaises(sqlite3.Error):
            db.initialize(Operation.new())
        self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":3}])
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"),before)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name='agent_prompt'"),[])

    async def offer(self,ident,*,start=21,end=22,name="Анна",proposal_id=None):
        s=slots(name=name,weekday=4,day_offset=1,guests=4,start_hour=start,end_hour=end,duration_hours=end-start)
        args={k:s[k] for k in ("weekday","day_offset","guests","start_hour","end_hour")}
        self.queue("visit",s,FACT_MARKER,"check_availability",args)
        d=self.result(await self.turn(ident,f"Забронируйте на имя {name}, завтра на четверых с {start} до {end}.",proposal_id=proposal_id))
        self.assertIsNone(d["reservation"])
        self.assertEqual(d["proposal"]["arguments"],{**args,"name":name,"table_id":"table_4"})
        return d

    def queue_confirmation(self,d,*,args=None,reply=None,user_text="Подтверждаю"):
        intent={"proposal_id":d["proposal"]["id"],"user_text":user_text}
        if args is not None:
            intent["arguments"]=args  # Forbidden attempt to replace saved booking args.
        self.responses.append(Response(tool_frames("create_reservation",intent)))
        if reply is not False:
            self.responses.append(Response(json_frames({"reply_text":FACT_MARKER if reply is None else reply,
                                                       "action":"visit","slots":d["slots"]})))

    @bounded_async
    async def test_rename_and_delete_history_preserve_reservation_and_costs(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            target={"dialog_id":ident}
            other=await self.create()
            rename="/api/dialogs/rename"
            delete="/api/dialogs/delete"
            self.assertEqual((await self.api(rename,"POST",{**target,"title":"  "}))[0],422)
            await self.good(rename,"POST",{**target,"title":"  Пятница  "})
            offer=await self.offer(ident)
            self.assertEqual(offer["title"],"Пятница")
            self.queue_confirmation(offer,user_text="Подтверждаю!")
            booked=self.result(await self.turn(ident,"Подтверждаю!",proposal_id=offer["proposal"]["id"]))
            self.assertIsNotNone(booked["reservation"])
            self.assertEqual((await self.api(delete,"POST",target))[0],422)
            self.assertEqual((await self.api(delete,"POST",{**target,"confirmed":False}))[0],422)
            before=self.query("SELECT * FROM usage_events")
            await self.good(delete,"POST",{**target,"confirmed":True})
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            self.assertEqual([d["id"] for d in await self.good("/api/dialogs")],[other["id"]])
            self.assertEqual((await self.api("/api/dialogs/get","POST",target))[0],404)
            self.assertEqual((await self.api(rename,"POST",{**target,"title":"Снова"}))[0],404)
            self.assertEqual(self.query("SELECT * FROM dialog_turns"),[])
            self.assertEqual(self.query("SELECT * FROM usage_events"),before)
            self.assertEqual(self.query("SELECT status FROM reservations WHERE origin='dialog'"),[{"status":"active"}])
            self.assertEqual(self.query("PRAGMA foreign_key_check"),[])

    @bounded_async
    async def test_booking_confirm_exact_persisted_offer_after_restart(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.offer(ident)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM booking_proposals"),[{"n":1}])
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            restored=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(restored["proposal"],d["proposal"])
            self.queue_confirmation(restored,user_text="Подтверждаю!")
            tid=uuid4().hex
            events=await self.turn(ident,"Подтверждаю!",tid,restored["proposal"]["id"])
            result=self.result(events)
            self.assertEqual(result["reservation"]["reservation_id"],21)
            self.assertEqual(result["reservation"]["status"],"active")
            self.assertEqual(result["reservation"]["table_id"],"table_4")
            self.assertIsNone(result["proposal"])
            self.assertEqual(result["turns"][-1]["reply_text"],"Бронь №21 создана: имя Анна, гостей: 4, пятница, с 21:00 до 22:00, стол №2.")
            self.assertEqual(result["costs"]["count"],4)
            self.assertEqual([x["tool_choice"] for x in self.calls],["required","none","required","none"])
            self.assertIn("create_reservation",[t["function"]["name"] for t in self.calls[2]["tools"]])
            self.assertEqual(json.loads(self.calls[3]["messages"][-1]["content"])["data"]["reservation_id"],21)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM processed_operations"),[{"n":1}])
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM booking_proposals"),[{"n":0}])
            self.assertEqual((await self.turn(ident,"Подтверждаю!",tid,restored["proposal"]["id"]))[-1]["code"],"TURN_REPLAY")
            self.assertEqual((await self.turn(ident,"Подтверждаю",proposal_id=restored["proposal"]["id"]))[-1]["code"],"CONFIRMATION_CHANGED")
            self.assertEqual(len(self.calls),4)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":21}])

    @bounded_async
    async def test_booking_missing_name_and_no_implicit_confirmation(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            s=slots(weekday=4,day_offset=1,guests=4,start_hour=21,end_hour=22,duration_hours=1)
            args={k:s[k] for k in ("weekday","day_offset","guests","start_hour","end_hour")}
            self.queue("visit",s,FACT_MARKER,"check_availability",args)
            d=self.result(await self.turn(ident,"Сразу забронируй на четверых завтра с 21 до 22"))
            offer=d["proposal"]
            self.assertIsNone(offer["arguments"]["name"])
            self.assertIsNone(d["reservation"])
            self.assertIn("укажите имя и подтвердите",d["turns"][-1]["reply_text"])
            self.responses.append(Response(tool_frames("create_reservation",{"proposal_id":offer["id"],"user_text":"Подтверждаю"})))
            self.assertEqual((await self.turn(ident,"Подтверждаю",proposal_id=offer["id"]))[-1]["code"],"CONFIRMATION_NAME_REQUIRED")
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.queue("visit",s,FACT_MARKER,"check_availability",args)
            d=self.result(await self.turn(ident,"На четверых завтра с 21 до 22"))
            offer=d["proposal"]
            sentence="Зовут Константин. Да, бронируй, и я подтверждаю."
            self.responses.append(Response(tool_frames("create_reservation",{
                "proposal_id":offer["id"],"user_text":sentence,"name":"Константин"})))
            self.responses.append(Response(json_frames({
                "reply_text":FACT_MARKER,"action":"visit","slots":{**s,"name":"Константин"}})))
            booked=self.result(await self.turn(ident,sentence,proposal_id=offer["id"]))
            self.assertEqual(booked["reservation"]["name"],"Константин")
            self.assertEqual(booked["reservation"]["start_hour"],21)
            self.assertEqual(booked["reservation"]["table_id"],"table_4")
            self.assertIsNone(booked["proposal"])
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":21}])

    @bounded_async
    async def test_booking_requires_matching_proposal_and_same_dialog(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            a=(await self.create())["id"]
            b=(await self.create())["id"]
            d=await self.offer(a)
            pid=d["proposal"]["id"]
            self.assertEqual((await self.turn(b,"Подтверждаю",proposal_id=pid))[-1]["code"],"CONFIRMATION_CHANGED")
            self.assertEqual((await self.good("/api/dialogs/get","POST",{"dialog_id":a}))["proposal"]["id"],pid)
            self.responses.append(Response(tool_frames("create_reservation",{"proposal_id":pid,"user_text":"Подтверждаю"})))
            self.assertEqual((await self.turn(a,"Подтверждаю"))[-1]["code"],"LLM_TOOL_REJECTED")
            self.assertEqual(len(self.calls),3)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])

    @bounded_async
    async def test_booking_parameter_change_invalidates_prior_offer(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            old=await self.offer(ident)
            new=await self.offer(ident,start=20,end=21,proposal_id=old["proposal"]["id"])
            self.assertNotEqual(old["proposal"]["id"],new["proposal"]["id"])
            self.assertEqual((await self.turn(ident,"Подтверждаю",proposal_id=old["proposal"]["id"]))[-1]["code"],"CONFIRMATION_CHANGED")
            self.assertEqual(len(self.calls),4)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])

    @bounded_async
    async def test_booking_expired_offer_no_model_or_write(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            old=await self.offer(ident)
            self.app.state.dialog_agent.store.now=lambda:NOW+timedelta(minutes=16)
            self.app.state.restaurant_mcp.tools.clock=lambda:NOW+timedelta(minutes=16)
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertIsNone(d["proposal"])
            self.assertEqual((await self.turn(ident,"Да",proposal_id=old["proposal"]["id"]))[-1]["code"],"CONFIRMATION_CHANGED")
            self.assertEqual(len(self.calls),2)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])

    @bounded_async
    async def test_booking_tool_cannot_modify_confirmed_arguments(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.offer(ident)
            self.queue_confirmation(d,args={**d["proposal"]["arguments"],"guests":3},reply=False,user_text="Да")
            events=await self.turn(ident,"Да",proposal_id=d["proposal"]["id"])
            self.assertEqual(events[-1]["code"],"LLM_TOOL_REJECTED")
            self.assertEqual(len(self.calls),3)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM booking_proposals"),[{"n":0}])

    @bounded_async
    async def test_booking_schedule_conflict_rechecked_in_mcp_transaction(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.offer(ident)
            other=(await self.create())["id"]
            # Simulate another trusted dialog reserving the proposed table.
            ctx=Operation.new(dialog_id=other)
            args={**d["proposal"]["arguments"],"name":"Другой учебный гость"}
            grant=WriteGrant.confirmed_create(ctx,args,NOW+timedelta(minutes=5))
            async with self.app.state.restaurant_mcp.connect(ctx,grant) as session:
                taken=await session.call_tool("create_reservation",args)
            self.assertTrue(taken.structuredContent["ok"],taken.structuredContent)
            self.queue_confirmation(d,reply=False,user_text="Да")
            events=await self.turn(ident,"Да",proposal_id=d["proposal"]["id"])
            self.assertEqual(events[-1]["code"],"MCP_AVAILABILITY_CHANGED")
            self.assertEqual(len(self.calls),3)
            after=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertIsNone(after["reservation"])
            self.assertIsNone(after["proposal"])
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":21}])

    @bounded_async
    async def test_booking_final_model_error_keeps_committed_reservation(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.offer(ident)
            self.queue_confirmation(d,reply="Бронь не создана.",user_text="Да")
            events=await self.turn(ident,"Да",proposal_id=d["proposal"]["id"])
            self.assertEqual(events[-1]["code"],"BOOKING_CREATED_REPLY_FAILED")
            self.assertFalse(any(e["type"]=="result" for e in events))
            stored=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(stored["reservation"]["reservation_id"],21)
            self.assertEqual(stored["turns"][-1]["error_code"],"BOOKING_CREATED_REPLY_FAILED")
            self.assertIsNone(stored["proposal"])
            self.assertEqual(stored["costs"]["count"],4)
            self.assertEqual((await self.turn(ident,"Подтверждаю",proposal_id=d["proposal"]["id"]))[-1]["code"],"CONFIRMATION_CHANGED")
            self.assertEqual(len(self.calls),4)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":21}])

    @bounded_async
    async def test_booking_v4_migration_preserves_custom_prompt_and_rows(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("visit",slots(),"На какой день планируете визит?")
            self.result(await self.turn(ident,"Хочу столик"))
            await self.good("/api/prompt","PUT",{"text":"Мой собственный промпт"})
        before={t:self.query("SELECT * FROM "+t) for t in ("dialogs","dialog_turns","dialog_context","reservations","settings","usage_events")}
        with closing(sqlite3.connect(self.cfg.db_path)) as c,c:
            c.execute("DROP TABLE booking_proposals")
            c.execute("DROP TABLE IF EXISTS yandex_settings")
            c.execute("PRAGMA user_version=4")
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":10}])
            self.assertEqual((await self.good("/api/prompt"))["text"],"Мой собственный промпт")
            self.assertEqual({t:self.query("SELECT * FROM "+t) for t in before},before)
            self.assertEqual(self.query("PRAGMA foreign_key_check"),[])
            self.assertIsNone((await self.good("/api/dialogs/get","POST",{"dialog_id":ident}))["proposal"])

    async def book_for_cancel(self,ident):
        offered=await self.offer(ident)
        self.queue_confirmation(offered)
        return self.result(await self.turn(ident,"Подтверждаю",proposal_id=offered["proposal"]["id"]))

    def queue_cancel(self,active,args=None,*,actual=None,reply=None,user_text="Отмени бронь"):
        expected={"reservation_id":active["reservation_id"],"user_text":user_text,
                  "weekday":None,"day_offset":None,"start_hour":None,"end_hour":None,**(args or {})}
        self.responses.append(Response(tool_frames("cancel_reservation",{**expected,**(actual or {})})))
        if reply is not False:
            self.responses.append(Response(json_frames({"reply_text":FACT_MARKER if reply is None else reply,
                                                       "action":"cancel","slots":slots(name=active["name"])})))

    @bounded_async
    async def test_cancel_and_rebook_same_dialog_preserves_history_and_cost(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.book_for_cancel(ident)
            active=d["reservation"]
            self.queue_cancel(active,{"weekday":4,"start_hour":21,"end_hour":22},user_text="Отмени бронь на пятницу с 21 до 22")
            tid=uuid4().hex
            cancelled=self.result(await self.turn(ident,"Отмени бронь на пятницу с 21 до 22",tid))
            self.assertIsNone(cancelled["reservation"])
            self.assertEqual(cancelled["last_cancelled_reservation"],{"reservation_id":21,"status":"cancelled"})
            self.assertEqual(cancelled["slots"],slots(name="Анна"))
            self.assertFalse(cancelled["availability_checked"])
            self.assertIsNone(cancelled["proposal"])
            self.assertEqual(cancelled["costs"]["count"],6)
            self.assertEqual(len(cancelled["turns"]),3)
            self.assertEqual(self.query("SELECT status FROM reservations WHERE id=21"),[{"status":"cancelled"}])
            self.assertEqual(self.query("SELECT count(*) AS n FROM reservations WHERE origin='seed' AND status='active'"),[{"n":20}])
            self.assertEqual([x["tool_choice"] for x in self.calls[-2:]],["required","none"])
            self.assertIn("cancel_reservation",[t["function"]["name"] for t in self.calls[-2]["tools"]])
            self.assertEqual((await self.turn(ident,"Отмени бронь",tid))[-1]["code"],"TURN_REPLAY")
            new=await self.offer(ident)
            self.queue_confirmation(new)
            again=self.result(await self.turn(ident,"Подтверждаю",proposal_id=new["proposal"]["id"]))
            self.assertEqual(again["reservation"]["reservation_id"],22)
            self.assertEqual(again["costs"]["count"],10)
            self.assertEqual(self.query("SELECT status FROM reservations WHERE origin='dialog' ORDER BY id"),[{"status":"cancelled"},{"status":"active"}])
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":3}])

    @bounded_async
    async def test_cancel_mismatched_day_and_time_preserve_active_booking(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.book_for_cancel(ident)
            before=d["reservation"]
            for command,args in (("Отмени бронь на среду",{"weekday":2}),
                                 ("Отмени бронь завтра в 20",{"weekday":4,"start_hour":20}),
                                 ("Отмени бронь на пятницу с 21 до 23",{"weekday":4,"start_hour":21,"end_hour":23})):
                self.queue_cancel(before,args,reply=False,user_text=command)
                events=await self.turn(ident,command)
                self.assertEqual(events[-1]["code"],"MCP_CANCEL_MISMATCH")
                self.assertFalse(any(e["type"]=="text" for e in events))
            actual=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(actual["reservation"],before)
            self.assertEqual(actual["slots"],d["slots"])
            self.assertIsNone(actual["last_cancelled_reservation"])
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":1}])

    @bounded_async
    async def test_cancel_without_own_active_booking_cannot_touch_other_dialog(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            a=(await self.create())["id"];b=(await self.create())["id"]
            booked=await self.book_for_cancel(a)
            self.responses.append(Response(tool_frames(LOCAL_REPLY,{"reply_text":FACT_MARKER,"action":"cancel","slots":slots()})))
            result=self.result(await self.turn(b,"Отмени бронь"))
            self.assertIsNone(result["reservation"])
            self.assertIsNone(result["last_cancelled_reservation"])
            self.assertEqual(self.calls[-1]["tool_choice"],"required")
            self.assertEqual((await self.good("/api/dialogs/get","POST",{"dialog_id":a}))["reservation"],booked["reservation"])
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":1}])

    @bounded_async
    async def test_cancel_model_only_intent_and_unparsed_qualifiers_fail_closed(self):
        # A plain JSON answer (even action=cancel) grants no write. These
        # semantic fixtures represent questions/unclear requests, not a proof
        # that the real model always classifies them correctly.
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.book_for_cancel(ident)
            for user_text in ("Как отменить бронь?","Не отменяй бронь","Отмени бронь на пятницу или субботу"):
                self.queue("cancel",d["slots"],"Уточните, действительно ли нужно отменить текущую бронь.")
                result=self.result(await self.turn(ident,user_text))
                self.assertEqual(result["reservation"],d["reservation"])
                self.assertEqual(self.calls[-1]["tool_choice"],"required")
            self.assertEqual(len(self.calls),7)
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":1}])


    @bounded_async
    async def test_cancel_tool_cannot_substitute_target_or_current_evidence(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.book_for_cancel(ident)
            for actual in ({"reservation_id":999},{"user_text":"Старая реплика"}):
                self.queue_cancel(d["reservation"],actual=actual,reply=False,user_text="Отмени бронь на среду")
                events=await self.turn(ident,"Отмени бронь на среду")
                self.assertEqual(events[-1]["code"],"LLM_TOOL_REJECTED")
                self.assertEqual((await self.good("/api/dialogs/get","POST",{"dialog_id":ident}))["reservation"],d["reservation"])
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":1}])


    @bounded_async
    async def test_cancel_final_error_keeps_atomic_reset_across_restart(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            d=await self.book_for_cancel(ident)
            tid=uuid4().hex
            self.queue_cancel(d["reservation"],reply="Бронь остаётся активной.")
            events=await self.turn(ident,"Отмени бронь",tid)
            self.assertEqual(events[-1]["code"],"BOOKING_CANCELLED_REPLY_FAILED")
            self.assertEqual(self.query("SELECT status FROM reservations WHERE id=21"),[{"status":"cancelled"}])
            row=self.query("SELECT slots_json,day_reference,availability_checked FROM dialog_context")[0]
            self.assertEqual(json.loads(row["slots_json"]),slots(name="Анна"))
            self.assertIsNone(row["day_reference"])
            self.assertEqual(row["availability_checked"],0)
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertIsNone(d["reservation"])
            self.assertEqual(d["last_cancelled_reservation"],{"reservation_id":21,"status":"cancelled"})
            self.assertEqual(d["slots"],slots(name="Анна"))
            self.assertEqual(d["turns"][-1]["error_code"],"BOOKING_CANCELLED_REPLY_FAILED")
            self.assertEqual(d["costs"]["count"],6)
            self.assertEqual((await self.turn(ident,"Отмени бронь",tid))[-1]["code"],"TURN_REPLAY")
            self.assertEqual(len(self.calls),6)

    def test_explicit_cancellation_parameters_and_time_normalization(self):
        empty={"weekday":None,"start_hour":None,"end_hour":None}
        def intent(**kw):
            return CancelIntent(reservation_id=21,user_text="synthetic",**kw)
        self.assertEqual(cancel_parameters(intent(),NOW),empty)
        self.assertEqual(cancel_parameters(intent(day_offset=1,start_hour=21),NOW),
                         {**empty,"weekday":4,"start_hour":21})
        self.assertEqual(cancel_parameters(intent(weekday=4,start_hour=21,end_hour=22),NOW),
                         {"weekday":4,"start_hour":21,"end_hour":22})
        for kw in ({"weekday":2,"day_offset":1},{"start_hour":22,"end_hour":21}):
            with self.assertRaises(LLMError):
                cancel_parameters(intent(**kw),NOW)


    @bounded_async
    async def test_stage7_factory_prompt_update_does_not_replace_custom_text(self):
        async with self.app.router.lifespan_context(self.app):
            self.assertEqual((await self.good("/api/prompt"))["text"],DIALOG_PROMPT)
            await self.good("/api/prompt","PUT",{"text":BOOKING_PROMPT})
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            self.assertEqual((await self.good("/api/prompt"))["text"],DIALOG_PROMPT)
            await self.good("/api/prompt","PUT",{"text":"Мой собственный промпт"})
        self.app=self.new_app()
        async with self.app.router.lifespan_context(self.app):
            self.assertEqual((await self.good("/api/prompt"))["text"],"Мой собственный промпт")
            self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":10}])

    async def set_tts(self, selection="mai", voice="ru-RU-Masha:MAI-Voice-2-Flash"):
        from backend.settings import STT, LLM
        return await self.good("/api/settings/models","PUT",
            {"stt":STT,"llm":LLM,"tts":selection,"voice":voice})

    async def fresh_tts_turn(self, ident):
        self.queue("info",slots(),FACT_MARKER,"get_restaurant_info",{})
        events=await self.turn(ident,"Какие часы работы?")
        self.result(events)
        self.assertIs(events[0]["wait_for_tts"], events[-1].get("tts_ready",False))
        return events[-1]

    async def speech_http(self, d, app=None, headers=None, value=None, query=b""):
        headers=headers if headers is not None else [(b"host",b"127.0.0.1:8768"),*JSON_HEADERS]
        data=value if value is not None else {"dialog_id":d["id"],"turn_id":d["turns"][-1]["turn_id"]}
        return await request(app or self.app,"/api/dialogs/tts","POST",
                             json.dumps(data).encode(),headers,query,timeout=27)

    @bounded_async
    async def test_yandex_empty_availability_after_partial_visit_is_a_clarification(self):
        requests=[]
        @asynccontextmanager
        async def provider(url,credential,**options):
            requests.append(options["json"])
            response=self.responses.pop(0)
            response.frames=[b'data: {"choices":[],"usage":{"prompt_tokens":5558,"completion_tokens":218}}\n\n'
                             if b'"usage"' in frame else frame for frame in response.frames]
            yield response
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            await self.good("/api/settings/yandex","PUT",{
                "api_key":"synthetic-yandex-secret","folder_id":"examplefolder","stt":"yandex/speechkit-general",
                "llm":"yandex/deepseek-v4.1-flash","voice":"alena"})
            partial=slots(guests=2,weekday=2,start_hour=15)
            self.responses.append(Response(tool_frames("check_availability",{"action":"visit","slots":partial})))
            self.responses.append(Response([delta({"content":"\n\n"}),*tool_frames("check_availability",{})]))
            with patch("backend.yandex.request",provider):
                initial=self.result(await self.turn(ident,"Привет мне нужна бронь на среду на 3 часа дня на 2 человек"))
                self.assertIsNone(initial["proposal"])
                result=self.result(await self.turn(ident,"Давай на 1 час Имя константин бронируй"))
            self.assertEqual(len(requests),2)
            self.assertEqual(result["slots"],initial["slots"])
            self.assertIn("15:00",result["turns"][-1]["reply_text"])
            self.assertIsNone(result["reservation"])
            self.assertIsNone(result["proposal"])
            self.assertEqual(result["costs"]["count"],2)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM processed_operations"),[{"n":0}])
            schema=next(t["function"]["parameters"] for t in requests[-1]["tools"] if t["function"]["name"]=="check_availability")
            self.assertEqual(len(schema["properties"]["slots"]["required"]),6)
            full={**partial,"name":"Константин","duration_hours":1}
            self.queue("visit",full,FACT_MARKER,"check_availability")
            with patch("backend.yandex.request",provider):
                proposed=self.result(await self.turn(ident,"На один час, имя Константин"))
            self.assertIsNone(proposed["reservation"])
            self.assertEqual(proposed["proposal"]["arguments"]["end_hour"],16)
            self.assertEqual(proposed["proposal"]["arguments"]["name"],"Константин")

    @bounded_async
    async def test_yandex_cascade_reuses_dialog_tools_and_records_estimated_costs(self):
        from io import BytesIO
        import wave
        import httpx
        from backend import yandex

        key="synthetic-yandex-secret"
        audio=b"ID3"+b"synthetic speech fixture"
        seen=[]

        @asynccontextmanager
        async def yandex_request(url,credential,**options):
            self.assertEqual(credential,key)
            seen.append(url)
            if url.startswith(yandex.STT_URL):
                self.assertEqual(len(options["content"]),32000)
                yield httpx.Response(200,json={"result":"Какие часы работы?"})
            elif url==yandex.LLM_URL:
                self.assertEqual(options["headers"],{"x-session-id":ident})
                self.assertEqual(options["json"]["model"],"gpt://examplefolder/deepseek-v4.1-flash")
                self.assertEqual(options["json"]["stream_options"],{"include_usage":True})
                response=self.responses.pop(0)
                response.frames=[b'data: {"choices":[],"usage":{"prompt_tokens":1000,"completion_tokens":200}}\n\n'
                                 if b'"usage"' in frame else frame for frame in response.frames]
                yield response
            else:
                self.assertEqual(url,yandex.TTS_URL)
                self.assertEqual(options["data"]["voice"],"alena")
                yield httpx.Response(200,content=audio,headers={"content-type":"audio/mpeg"})

        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            settings=await self.good("/api/settings/yandex","PUT",{
                "api_key":key,"folder_id":"examplefolder","stt":"yandex/speechkit-general",
                "llm":"yandex/deepseek-v4.1-flash","voice":"alena"})
            self.assertEqual(settings["active"],"yandex")
            self.assertNotIn(key,str(settings))
            buf=BytesIO()
            with wave.open(buf,"wb") as file:
                file.setparams((1,2,16000,0,"NONE","not compressed"))
                file.writeframes(bytes(32000))
            with patch("backend.yandex.request",yandex_request):
                fragment=uuid4().hex
                status,_,raw=await request(self.app,"/api/dialogs/stt","POST",buf.getvalue(),
                    [(b"host",b"localhost"),(b"content-type",b"audio/wav")],
                    f"dialog_id={ident}&fragment_id={fragment}".encode())
                self.assertEqual(status,200,raw)
                data=json.loads(raw)["data"]
                self.assertEqual(data["cost"]["cost_rub"],"0.1626")
                self.queue("info",slots(),FACT_MARKER,"get_restaurant_info",{})
                result=await self.turn(ident,data["text"])
                self.assertTrue(result[-1].get("tts_ready"),result[-1])
                status,_,raw=await self.speech_http(result[-1]["dialog"])
                self.assertEqual((status,raw),(200,audio))
            self.assertEqual(len(seen),4)
            self.assertEqual(self.query("SELECT cost_rub FROM usage_events WHERE role='llm'"),
                             [{"cost_rub":"0.400"},{"cost_rub":"0.400"}])
            self.assertEqual(self.query("SELECT role,provider,cost_status FROM usage_events ORDER BY rowid"),
                             [{"role":role,"provider":"yandex","cost_status":"estimated"}
                              for role in ("stt","llm","llm","tts")])
            with patch("backend.yandex.request",yandex_request):
                args={"action":"visit","slots":slots(guests=12,weekday=4,day_offset=1),
                      "reply_text":"Подскажите время."}
                frames=tool_frames(LOCAL_REPLY,args)
                self.responses.append(Response([delta({"content":"\n\n"}),*frames]))
                result=self.result(await self.turn(ident,"Привет мне нужен столик на 12 мест на пятницу"))
                self.assertEqual(result["turns"][-1]["reply_text"],CAPACITY_TEXT)
                self.assertIsNone(result["reservation"])
                calls_before_repeat=len(seen)
                ident=result["id"]
                repeated=self.result(await self.turn(ident,"Привет мне нужен столик на 12 мест на пятницу"))
                self.assertEqual(repeated["turns"][-1]["reply_text"],CAPACITY_TEXT)
                self.assertEqual(repeated["slots"]["guests"],12)
                self.assertIsNone(repeated["reservation"])
                self.assertEqual(len(seen),calls_before_repeat)
                self.responses.append(Response([delta({"content":"Лишний текст"}),*frames]))
                error=(await self.turn(ident,"А если всё-таки на 12?"))[-1]
                self.assertEqual(error["code"],"LLM_TOOL_CONTRACT")
            await self.good("/api/settings/providers","PUT",{"provider":"polza"})
            self.assertEqual(self.app.state.settings_service.llm_key(
                Operation.new(),*self.app.state.settings_service.llm_identity(Operation.new())),KEY)

    @bounded_async
    async def test_tts_off_or_unselected_voice_never_authorizes_call(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            for selection,voice in (("off",None),("mai",None)):
                await self.set_tts(selection,voice)
                event=await self.fresh_tts_turn(ident)
                self.assertFalse(event.get("tts_ready",False))
                if selection=="mai":
                    self.assertIn("выберите голос",event["tts_notice"])
                status,_,raw=await self.speech_http(event["dialog"])
                self.assertEqual((status,json.loads(raw)["error"]["code"]),(409,"TTS_NOT_FRESH"))
            self.assertEqual(self.query("SELECT role FROM usage_events WHERE role='tts'"),[])

    @bounded_async
    async def test_tts_fresh_stream_binary_cost_and_one_shot(self):
        import httpx, base64
        from backend.settings import TTS
        audio=b"ID3"+b"unique-synthetic-speech-fixture"
        encoded=base64.b64encode(audio).decode()
        calls=[]
        @asynccontextmanager
        async def speech(key,payload):
            self.assertEqual(key,KEY)
            calls.append(payload)
            body=json.dumps({"audio":encoded,"contentType":"audio/mpeg","model":TTS["mai"],"usage":{"cost_rub":"PRICE"}}).replace('"PRICE"','0.00123456789')
            yield httpx.Response(200,headers={"content-type":"application/json"},content=body.encode())
        self.app.state.tts.io=speech
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            await self.set_tts()
            ident=(await self.create())["id"]
            event=await self.fresh_tts_turn(ident)
            d=event["dialog"]
            self.assertIs(event["tts_ready"],True)
            self.assertEqual(d["turns"][-1]["reply_text"],EXPECTED)
            self.assertEqual(calls,[])
            status,h,raw=await self.speech_http(d)
            self.assertEqual((status,h[b"content-type"],raw),(200,b"audio/mpeg",audio))
            self.assertEqual(h[b"x-dialog-id"].decode(),ident)
            self.assertEqual(h[b"x-turn-id"].decode(),d["turns"][-1]["turn_id"])
            self.assertEqual(h[b"cache-control"],b"no-store")
            self.assertEqual(calls[0]["input"],EXPECTED)
            self.assertEqual(self.query("SELECT cost_rub FROM usage_events WHERE role='tts'"),[{"cost_rub":"0.00123456789"}])
            saved=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(saved["costs"]["total_rub"],"0.00703703592")
            self.assertEqual(saved["turns"],d["turns"])
            status,_,raw=await self.speech_http(d)
            self.assertEqual((status,json.loads(raw)["error"]["code"]),(409,"TTS_NOT_FRESH"))
            self.assertEqual(len(calls),1)
            self.assertEqual(len(self.calls),2)
        log=self.cfg.log_path.read_bytes()
        self.assertNotIn(audio,log);self.assertNotIn(encoded.encode(),log);self.assertNotIn(KEY.encode(),log)
        events=[json.loads(line) for line in log.splitlines()]
        self.assertTrue(any(e.get("operation")=="/api/dialogs/tts" and e.get("step")=="response" and
                            e.get("response",{}).get("body")=={"omitted":"audio_bytes","size_bytes":len(audio),"mime":"audio/mpeg"} for e in events))

    @bounded_async
    async def test_tts_invalid_boundary_changed_assignment_and_restart(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save();await self.set_tts()
            ident=(await self.create())["id"]
            d=(await self.fresh_tts_turn(ident))["dialog"]
            for headers in (JSON_HEADERS,[(b"host",b"evil.invalid"),*JSON_HEADERS],
                            [(b"host",b"localhost"),(b"origin",b"https://evil.invalid"),*JSON_HEADERS]):
                self.assertEqual((await self.speech_http(d,headers=headers))[0],403)
            self.assertEqual((await self.speech_http(d,query=b"x=1"))[0],422)
            self.assertEqual((await self.speech_http(d,value={"dialog_id":ident,"turn_id":d["turns"][-1]["turn_id"],"text":"not allowed"}))[0],422)
            self.assertEqual((await self.speech_http(d,value={"dialog_id":"a"*32,"turn_id":d["turns"][-1]["turn_id"]}))[0],409)
            await self.set_tts("mai","ru-RU-Lev:MAI-Voice-2-Flash")
            status,_,raw=await self.speech_http(d)
            self.assertEqual((status,json.loads(raw)["error"]["code"]),(409,"TTS_ASSIGNMENT_CHANGED"))
            d=(await self.fresh_tts_turn(ident))["dialog"]
        app=self.new_app()
        async with app.router.lifespan_context(app):
            self.assertEqual((await self.speech_http(d,app=app))[0],409)
            self.assertEqual(self.query("SELECT role FROM usage_events WHERE role='tts'"),[])

    @bounded_async
    async def test_tts_error_keeps_completed_text_and_does_not_repeat_llm(self):
        import httpx
        calls=[]
        @asynccontextmanager
        async def speech(key,payload):
            calls.append(payload)
            yield httpx.Response(401,headers={"content-type":"application/json"},content=b'{"usage":{"cost_rub":0.02}}')
        self.app.state.tts.io=speech
        async with self.app.router.lifespan_context(self.app):
            await self.save();await self.set_tts()
            ident=(await self.create())["id"]
            d=(await self.fresh_tts_turn(ident))["dialog"]
            status,_,raw=await self.speech_http(d)
            self.assertEqual((status,json.loads(raw)["error"]["code"]),(502,"TTS_INVALID_KEY"))
            restored=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(restored["turns"],d["turns"])
            self.assertEqual(restored["costs"]["total_rub"],"0.02580246803")
            self.assertEqual((await self.speech_http(d))[0],409)
            self.assertEqual(len(self.calls),2);self.assertEqual(len(calls),1)

    @bounded_async
    async def test_real_wednesday_partial_date_and_server_arithmetic(self):
        monday=datetime(2026,12,14,19,16,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.app.state.dialog_agent.store.now=lambda:monday
        self.app.state.restaurant_mcp.tools.clock=lambda:monday
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            resolved=slots(weekday=2,day_offset=2)
            text="Сколько будет гостей?"
            self.queue("visit",slots(weekday=2),text)
            self.responses[-1]=Response(tool_frames(LOCAL_REPLY,{"action":"visit","slots":slots(weekday=2),"reply_text":text},cost="0.00345678912",now=monday))
            d=self.result(await self.turn(ident,"Хочу забронировать столик на среду"))
            self.assertEqual(d["slots"],resolved)
            self.assertEqual(d["turns"][-1]["reply_text"],text)
            self.assertIsNone(d["proposal"])
            self.assertEqual(len(self.calls),1)
            self.assertEqual(d["costs"]["count"],1)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])
            logs=self.app.state.journal.read_events()
            self.assertTrue(any(x["step"]=="normalize_slots" and x["response"]["slots"]==resolved for x in logs))
            system=self.calls[0]["messages"][0]["content"]
            self.assertIn('"2026-12-16":"среда"',system)
            self.assertNotIn("day_offset",system)
            self.assertNotIn("weekday",system)
            self.assertNotIn("response_format",self.calls[0])

    def test_extraction_schema_and_calendar_business_rules(self):
        monday=datetime(2026,12,14,10,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        def norm(**updates):
            raw=parse_plan(ExtractedPlan,json.dumps({"action":"visit","slots":slots(**updates)}))
            return normalize_plan(raw,monday).slots
        self.assertEqual(norm(weekday=2).day_offset,2)
        self.assertEqual(norm(day_offset=1).weekday,1)
        self.assertEqual(norm(weekday=6).day_offset,6)
        self.assertEqual(norm(day_offset=0).day_offset,0)
        self.assertEqual(norm(day_offset=7).weekday,0)
        self.assertIsNone(norm(weekday=0).weekday)
        self.assertIsNone(norm().day_offset)
        self.assertEqual(norm(weekday=0,day_offset=7).day_offset,7)
        self.assertEqual(norm(start_hour=18,duration_hours=2).end_hour,20)
        self.assertEqual(norm(start_hour=18,end_hour=21).duration_hours,3)
        for kwargs in ({"weekday":2,"day_offset":1},{"start_hour":23,"duration_hours":2}):
            with self.assertRaises(LLMError) as caught:
                norm(**kwargs)
            self.assertEqual(caught.exception.code,"LLM_SLOT_TIME")
        for raw in ('{"action":"visit","slots":{"weekday":true}}',
                    '{"action":"visit","slots":{"weekday":2,"weekday":3}}'):
            with self.assertRaises(LLMError) as caught:
                parse_plan(ExtractedPlan,raw)
            self.assertEqual(caught.exception.code,"LLM_JSON_CONTRACT")


    @bounded_async
    async def test_ambiguous_named_today_requests_clarification_without_proposal(self):
        monday=datetime(2026,12,14,10,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.app.state.dialog_agent.store.now=lambda:monday
        self.app.state.restaurant_mcp.tools.clock=lambda:monday
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            complete=slots(name="Анна",guests=2,start_hour=18,end_hour=20,duration_hours=2)
            self.queue("visit",complete,"На какой день планируете визит?")
            self.responses[0]=Response(tool_frames(LOCAL_REPLY,{"action":"visit","slots":{**complete,"date":None},"reply_text":"На какой день планируете визит?"},cost="0.00345678912",now=monday))
            d=self.result(await self.turn(ident,"Анна, двое с 18 до 20 в понедельник"))
            self.assertEqual(d["slots"],complete)
            self.assertIsNone(d["proposal"])
            self.assertFalse(d["availability_checked"])
            self.assertEqual(len(self.calls),1)
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM reservations"),[{"n":20}])

    @bounded_async
    async def test_clear_journal_preserves_paid_dialog_state(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("visit",slots(),"На какой день планируете визит?")
            d=self.result(await self.turn(ident,"Хочу столик"))
            self.assertEqual(d["costs"]["count"],1)
            before=self.cfg.db_path.read_bytes()
            status,h,raw=await request(self.app,"/api/settings/journal/clear","POST",headers=[
                (b"host",b"127.0.0.1:8768"),(b"origin",b"http://127.0.0.1:8768"),
                (b"x-journal-clear",b"confirm")])
            self.assertEqual(status,200)
            self.assertEqual(json.loads(raw)["data"],{"cleared":True})
            self.assertEqual(self.cfg.db_path.read_bytes(),before)
            self.assertEqual(len(self.app.state.journal.read_events()),1)
            after=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(after,d)
            self.assertEqual(len(self.calls),1)


    @bounded_async
    async def test_natural_confirmation_and_cancellation_use_native_semantics(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            for phrase in ("Бронируй","Согласен"):
                offered=await self.offer(ident)
                self.queue_confirmation(offered,user_text=phrase)
                before=len(self.calls)
                booked=self.result(await self.turn(ident,phrase,proposal_id=offered["proposal"]["id"]))
                self.assertEqual(len(self.calls)-before,2)
                self.assertEqual(booked["reservation"]["status"],"active")
                self.assertIsNone(booked["proposal"])
                cancel="Пожалуйста, аннулируйте мой визит"
                self.queue_cancel(booked["reservation"],user_text=cancel)
                cancelled=self.result(await self.turn(ident,cancel))
                self.assertIsNone(cancelled["reservation"])
                self.assertEqual(cancelled["slots"],slots(name="Анна"))
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":4}])

    @bounded_async
    async def test_topic_redirect_preserves_offer(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            old=await self.offer(ident)
            self.queue("other",slots(guests=9),"[[REDIRECT]]")
            after=self.result(await self.turn(ident,"Какая погода через девять дней?",proposal_id=old["proposal"]["id"]))
            self.assertEqual(after["proposal"],old["proposal"])
            self.assertEqual(after["slots"],old["slots"])
            self.assertIn("бронированием",after["turns"][-1]["reply_text"])
            self.assertIn("предложенному столику",after["turns"][-1]["reply_text"])
            self.assertIn("[[REDIRECT]]",self.calls[-1]["messages"][0]["content"])

    @bounded_async
    async def test_offer_refusal_and_question_do_not_write(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            for phrase in ("Я пока подумаю","Не надо бронировать","А если я соглашусь?"):
                old=await self.offer(ident)
                self.queue("other",old["slots"],"Хорошо, если понадобится, уточним параметры.")
                after=self.result(await self.turn(ident,phrase,proposal_id=old["proposal"]["id"]))
                self.assertIsNone(after["reservation"])
                self.assertIsNone(after["proposal"])
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":0}])

    @bounded_async
    async def test_offer_mixed_change_requires_new_proposal(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            old=await self.offer(ident)
            changed={**old["slots"],"start_hour":22,"end_hour":23,"duration_hours":1}
            self.queue("visit",changed,FACT_MARKER,"check_availability")
            after=self.result(await self.turn(ident,"Да, но на час позже",proposal_id=old["proposal"]["id"]))
            self.assertIsNone(after["reservation"])
            self.assertEqual(after["proposal"]["arguments"]["start_hour"],22)
            self.assertNotEqual(after["proposal"]["id"],old["proposal"]["id"])
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":0}])

    @bounded_async
    async def test_single_call_question_and_oversize_without_day(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            question="Подскажите, на сколько персон подготовить столик?"
            self.queue("visit",slots(),question)
            self.assertEqual(self.result(await self.turn(ident,"Хочу столик"))["turns"][-1]["reply_text"],question)
            # Even a misleading model question cannot override known capacity.
            self.queue("visit",slots(guests=15),"Во сколько хотите прийти?")
            d=self.result(await self.turn(ident,"15"))
            self.assertEqual(d["turns"][-1]["reply_text"],CAPACITY_TEXT)
            self.assertEqual(d["costs"]["count"],2)
            self.assertIsNone(d["slots"]["weekday"])
            self.assertIsNone(d["slots"]["start_hour"])
            self.assertIsNone(d["proposal"])
            self.assertFalse(any(x["component"]=="mcp" and x["operation"]=="tools/call" for x in self.app.state.journal.read_events()))

    @bounded_async
    async def test_incomplete_or_impossible_native_tool_rejected_before_mcp(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            for state in (slots(guests=15),slots(guests=2)):
                self.responses.append(Response(tool_frames("check_availability",{"action":"visit","slots":state})))
                events=await self.turn(ident,"Хочу столик")
                if state["guests"]==15:
                    self.assertEqual(self.result(events)["turns"][-1]["reply_text"],CAPACITY_TEXT)
                else:
                    self.assertEqual(events[-1]["code"],"LLM_TOOL_REJECTED")
            self.queue("info",slots(),"Непроверенные часы работы.")
            self.assertEqual((await self.turn(ident,"Какие часы работы?"))[-1]["code"],"LLM_TOOL_REQUIRED")
            self.assertFalse(any(x["component"]=="mcp" and x["operation"]=="tools/call" for x in self.app.state.journal.read_events()))

    @bounded_async
    async def test_wrong_confirmation_evidence_or_proposal_id_is_rejected(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            for wrong in ("evidence","proposal"):
                d=await self.offer(ident)
                self.responses.append(Response(tool_frames("create_reservation",{
                    "proposal_id":"f"*32 if wrong=="proposal" else d["proposal"]["id"],
                    "user_text":"Предыдущая реплика" if wrong=="evidence" else "Бронируй"})))
                e=await self.turn(ident,"Бронируй",proposal_id=d["proposal"]["id"])
                self.assertEqual(e[-1]["code"],"CONFIRMATION_CHANGED")
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":0}])

    @bounded_async
    async def test_native_semantic_tool_normalizes_date_and_interval_once(self):
        monday=datetime(2026,12,14,10,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.app.state.dialog_agent.store.now=lambda:monday
        self.app.state.restaurant_mcp.tools.clock=lambda:monday
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            semantic=slots(weekday=2,guests=2,start_hour=20,duration_hours=3)
            canonical=slots(weekday=2,day_offset=2,guests=2,start_hour=20,end_hour=23,duration_hours=3)
            self.responses.append(Response(tool_frames("check_availability",{"action":"availability","slots":semantic},now=monday)))
            self.responses.append(Response(json_frames({"reply_text":FACT_MARKER,"action":"availability","slots":canonical},now=monday)))
            d=self.result(await self.turn(ident,"В среду на двоих с восьми вечера на три часа свободно?"))
            self.assertEqual(d["slots"],canonical)
            self.assertTrue(d["availability_checked"])
            self.assertIsNone(d["proposal"])
            self.assertIsNone(d["reservation"])
            self.assertEqual(len(self.calls),2)
            pair=self.calls[1]["messages"][-2:]
            self.assertEqual(json.loads(pair[0]["tool_calls"][0]["function"]["arguments"])["slots"],wire_slots(semantic,monday))
            self.assertEqual(pair[1]["tool_call_id"],pair[0]["tool_calls"][0]["id"])
            actual=json.loads(pair[1]["content"])["data"]
            for key in ("weekday","guests","start_hour","end_hour"):
                self.assertEqual(actual[key],canonical[key])
            self.assertEqual(d["costs"]["count"],2)


    @bounded_async
    async def test_task40_real_oversize_other_single_turn(self):
        tuesday=datetime(2026,12,15,9,54,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.app.state.dialog_agent.store.now=lambda:tuesday
        self.app.state.restaurant_mcp.tools.clock=lambda:tuesday
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("other",slots(guests=15,weekday=3,duration_hours=5),
                FACT_MARKER+" К сожалению, такой компанией я столик организовать не смогу.")
            result=self.result(await self.turn(ident,"привет. хочу забронировать столик на четверг на 15 человек на пять часов вечером"))
            self.assertEqual(result["slots"],slots(guests=15,weekday=3,day_offset=2,duration_hours=5))
            self.assertEqual(result["turns"][-1]["reply_text"],CAPACITY_TEXT)
            self.assertEqual(result["costs"]["count"],1)
            self.assertIsNone(result["proposal"])
            self.assertFalse(result["availability_checked"])
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":0}])
            self.assertFalse(any(x["component"]=="mcp" and x["operation"]=="tools/call" for x in self.app.state.journal.read_events()))

    @bounded_async
    async def test_task40_other_preserves_slots_after_greeting_and_day(self):
        tuesday=datetime(2026,12,15,9,55,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.app.state.dialog_agent.store.now=lambda:tuesday
        self.app.state.restaurant_mcp.tools.clock=lambda:tuesday
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.queue("other",slots(),"Здравствуйте! На какой день?")
            self.result(await self.turn(ident,"привет"))
            self.queue("visit",slots(weekday=3),FACT_MARKER+" Сколько гостей?")
            day=self.result(await self.turn(ident,"четверг"))
            self.assertEqual(day["slots"],slots(weekday=3,day_offset=2))
            self.assertEqual(day["turns"][-1]["reply_text"],"Сколько гостей?")
            self.queue("other",slots(guests=15,weekday=3),FACT_MARKER+" К сожалению, принять группу из 15 человек мы не сможем.")
            after=self.result(await self.turn(ident,"15 человек"))
            self.assertEqual(after["slots"],slots(guests=15,weekday=3,day_offset=2))
            self.assertEqual(after["turns"][-1]["reply_text"],CAPACITY_TEXT)
            self.assertEqual(len(self.calls),3)
            self.assertFalse(any(x["component"]=="mcp" and x["operation"]=="tools/call" for x in self.app.state.journal.read_events()))
            self.assertIsNone(after["proposal"])
            self.assertIsNone(after["reservation"])

    @bounded_async
    async def test_task40_metadata_failure_does_not_fail_paid_reply(self):
        from urllib.error import URLError
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.metadata.failure=URLError("synthetic metadata failure")
            ident=(await self.create())["id"]
            self.queue("visit",slots(),"На какой день?")
            result=self.result(await self.turn(ident,"Хочу столик"))
            self.assertEqual(result["costs"]["count"],1)
            self.assertEqual(result["turns"][-1]["reply_text"],"На какой день?")
            self.assertEqual(len(self.calls),1)
            self.assertEqual(self.metadata.calls,[KEY,KEY])
            snap=self.app.state.settings_service.snapshot(Operation.new())
            self.assertTrue(snap["key_usage_stale"])
            self.assertEqual(snap["key_usage_rub"],"12.345678901")
            self.metadata.failure=None
            self.metadata.usage=__import__("decimal").Decimal("13.01")
            opened=await self.good("/api/settings")
            self.assertFalse(opened["key_usage_stale"])
            self.assertEqual(opened["key_usage_rub"],"13.01")
            self.assertEqual(opened["costs"]["llm"]["count"],1)

    def test_task42_calendar_absolute_date_strict_boundary(self):
        tuesday=datetime(2026,12,15,20,47,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.assertEqual(allowed_dates(tuesday)["2026-12-18"],"пятница")
        self.assertEqual(len(allowed_dates(tuesday)),8)
        value={"action":"visit","slots":{"date":"2026-12-18","guests":8,"start_hour":15,"duration_hours":5}}
        p=normalize_calendar(parse_plan(CalendarPlan,json.dumps(value)),tuesday)
        self.assertEqual(p.slots.model_dump(),slots(weekday=4,day_offset=3,guests=8,start_hour=15,end_hour=20,duration_hours=5))
        for bad in ("2026-12-14","2026-12-23","2026-02-30"):
            with self.assertRaises(LLMError) as caught:
                normalize_calendar(parse_plan(CalendarPlan,json.dumps({"action":"visit","slots":{"date":bad}})),tuesday)
            self.assertEqual(caught.exception.code,"LLM_SLOT_TIME")
        for bad in ({"date":"2026-12-18","weekday":5},{"date":"2026-12-18","day_offset":3},{"date":True}):
            with self.assertRaises(LLMError) as caught:
                parse_plan(CalendarPlan,json.dumps({"action":"visit","slots":bad}))
            self.assertEqual(caught.exception.code,"LLM_JSON_CONTRACT")

    @bounded_async
    async def test_task42_friday_context_and_native_only_protocol(self):
        tuesday=datetime(2026,12,15,20,47,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.app.state.dialog_agent.store.now=lambda:tuesday
        self.app.state.restaurant_mcp.tools.clock=lambda:tuesday
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            self.responses.append(Response(tool_frames(LOCAL_REPLY,{"action":"visit","slots":slots(date="2026-12-18",guests=12,start_hour=15),"reply_text":"Ограничение."},cost="0.00345678912",now=tuesday)))
            d=self.result(await self.turn(ident,"Привет. Мне нужен столик на пятницу на 12 человек на 3 часа дня."))
            self.assertEqual(d["slots"],slots(weekday=4,day_offset=3,guests=12,start_hour=15))
            self.assertEqual(d["turns"][-1]["reply_text"],CAPACITY_TEXT)
            self.responses.append(Response(tool_frames(LOCAL_REPLY,{"action":"visit","slots":slots(date="2026-12-18",guests=8,start_hour=15),"reply_text":"На сколько часов?"},cost="0.00345678912",now=tuesday)))
            self.result(await self.turn(ident,"Хорошо, давай на восемь человек."))
            state=slots(date="2026-12-18",guests=8,start_hour=15,duration_hours=5)
            self.responses.append(Response(tool_frames("check_availability",{"action":"visit","slots":state},now=tuesday)))
            self.responses.append(Response(json_frames({"action":"visit","slots":{**state,"end_hour":20},"reply_text":FACT_MARKER},now=tuesday)))
            d=self.result(await self.turn(ident,"На 5 часов."))
            self.assertEqual(d["slots"],slots(weekday=4,day_offset=3,guests=8,start_hour=15,end_hour=20,duration_hours=5))
            self.assertTrue(d["availability_checked"])
            self.assertIsNone(d["reservation"])
            self.assertEqual(len(self.calls),4)
            system=self.calls[2]["messages"][0]["content"]
            snapshot=json.loads(system.split("Данные сервера: ",1)[1])
            self.assertEqual(snapshot["slots"]["date"],"2026-12-18")
            self.assertNotIn("weekday",snapshot["slots"])
            self.assertNotIn("day_offset",snapshot["slots"])
            self.assertEqual(self.calls[2]["tool_choice"],"required")
            self.assertNotIn("response_format",self.calls[2])
            self.assertEqual(self.calls[3]["tool_choice"],"none")
            self.assertEqual(self.calls[3]["response_format"],{"type":"json_object"})

    @bounded_async
    async def test_task42_ignored_tool_contract_and_length_are_safe(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            # Provider ignored required mode: observed legacy incomplete JSON
            # must never synthesize an MCP call or execute any write.
            self.responses.append(Response(json_frames({"action":"visit","slots":{"date":"2026-12-11","guests":2,"start_hour":13,"end_hour":15}})))
            events=await self.turn(ident,"Два человека с часу до трёх")
            self.assertEqual(events[-1]["code"],"LLM_JSON_CONTRACT")
            self.responses.append(Response([delta({"reasoning_content":"synthetic"}),delta({},"length"),usage("0.02"),b"data: [DONE]\n\n"]))
            events=await self.turn(ident,"Попробуем на пятницу")
            self.assertEqual(events[-1]["code"],"LLM_FINISH")
            self.assertEqual(len(self.calls),2)
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":0}])
            self.assertFalse(any(x["component"]=="mcp" and x["operation"]=="tools/call" for x in self.app.state.journal.read_events()))

    @bounded_async
    async def test_task43_heartbeat_reasoning_not_first_answer(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            waiting=WaitingResponse([b": waiting_provider\n\n",delta({"reasoning_content":"synthetic reasoning"})])
            self.responses=[waiting,Response(tool_frames(LOCAL_REPLY,{"action":"visit","slots":slots(),"reply_text":"Лишний повтор"}))]
            with patch("backend.llm_stream.FIRST_RESPONSE_TIMEOUT",0.5):
                events=await self.turn(ident,"На пятницу на 12 человек")
            self.assertEqual(events[-1]["code"],"LLM_FIRST_RESPONSE_TIMEOUT")
            self.assertTrue(waiting.ready.is_set() and waiting.closed.is_set())
            self.assertEqual(len(self.calls),1)
            self.assertEqual(len(self.responses),1)
            self.assertTrue(any(e.get("message")=="Модель рассуждает…" for e in events))
            self.assertEqual(self.query("SELECT status,cost_status,cost_rub FROM usage_events"),[{"status":"error","cost_status":"unknown","cost_rub":None}])
            stored=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(stored["turns"][-1]["error_code"],"LLM_FIRST_RESPONSE_TIMEOUT")
            self.assertIsNone(stored["reservation"])
            self.assertFalse(self.app.state.dialog_agent.lock.locked())

    @bounded_async
    async def test_task43_shared_turn_deadline_after_first_argument(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            # First useful tool argument arrives, but the reply stalls.
            waiting=WaitingResponse([tool_frames(LOCAL_REPLY,{"action":"visit","slots":slots(),"reply_text":"Уточните день"})[0]])
            self.responses=[waiting]
            with patch("backend.llm_stream.FIRST_RESPONSE_TIMEOUT",10),patch("backend.dialog_agent.TURN_DEADLINE",3):
                events=await self.turn(ident,"Хочу столик")
            self.assertEqual(events[-1]["code"],"TURN_TIMEOUT")
            self.assertTrue(waiting.ready.is_set() and waiting.closed.is_set())
            self.assertTrue(any(e.get("message")=="Получаю ответ модели…" for e in events))
            self.assertEqual(len(self.calls),1)
            self.assertEqual(self.query("SELECT cost_status,cost_rub FROM usage_events"),[{"cost_status":"unknown","cost_rub":None}])
            self.assertEqual((await self.good("/api/dialogs/get","POST",{"dialog_id":ident}))["turns"][-1]["error_code"],"TURN_TIMEOUT")
            self.assertFalse(self.app.state.dialog_agent.lock.locked())

    @bounded_async
    async def test_task43_stop_matches_exact_active_turn_and_releases_lock(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            other=(await self.create())["id"]
            tid=uuid4().hex
            waiting=WaitingResponse([delta({"reasoning_content":"synthetic"})])
            self.responses=[waiting]
            task=asyncio.create_task(self.turn(ident,"Хочу столик",tid))
            try:
                await asyncio.wait_for(waiting.ready.wait(),8)
                stop="/api/dialogs/turn/stop"
                self.assertEqual(await self.good(stop,"POST",{"dialog_id":other,"turn_id":tid}),{"requested":False})
                self.assertEqual(await self.good(stop,"POST",{"dialog_id":ident,"turn_id":"f"*32}),{"requested":False})
                status,_=await self.api(stop,"POST",{"dialog_id":ident,"turn_id":tid},headers=JSON_HEADERS+[(b"host",b"127.0.0.1:8768"),(b"origin",b"https://untrusted.invalid")])
                self.assertEqual(status,403)
                self.assertFalse(task.done())
                self.assertEqual(await self.good(stop,"POST",{"dialog_id":ident,"turn_id":tid}),{"requested":True})
                events=await task
                self.assertEqual(events[-1]["code"],"TURN_STOPPED")
                self.assertTrue(waiting.closed.is_set())
                self.assertEqual(len(self.calls),1)
                self.assertFalse(self.app.state.dialog_agent.lock.locked())
                self.assertEqual(self.query("SELECT cost_status,cost_rub FROM usage_events"),[{"cost_status":"unknown","cost_rub":None}])
                self.assertEqual(await self.good(stop,"POST",{"dialog_id":ident,"turn_id":tid}),{"requested":False})
                self.queue("visit",slots(),"На какой день?")
                self.result(await self.turn(ident,"Новый запрос"))
                self.assertEqual(len(self.calls),2)
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)

    @bounded_async
    async def test_task43_stop_after_verified_create_keeps_booking_and_cost(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            offered=await self.offer(ident)
            self.queue_confirmation(offered,reply=False,user_text="Да")
            waiting=WaitingResponse([usage("0.0042"),delta({"reasoning_content":"synthetic"})])
            self.responses.append(waiting)
            tid=uuid4().hex
            task=asyncio.create_task(self.turn(ident,"Да",tid,proposal_id=offered["proposal"]["id"]))
            try:
                await asyncio.wait_for(waiting.ready.wait(),12)
                self.assertEqual(self.query("SELECT status FROM reservations WHERE id=21"),[{"status":"active"}])
                self.assertEqual(await self.good("/api/dialogs/turn/stop","POST",{"dialog_id":ident,"turn_id":tid}),{"requested":True})
                events=await task
                self.assertEqual(events[-1]["code"],"BOOKING_CREATED_REPLY_FAILED")
                stored=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
                self.assertEqual(stored["reservation"]["reservation_id"],21)
                self.assertEqual(stored["turns"][-1]["error_code"],"BOOKING_CREATED_REPLY_FAILED")
                self.assertEqual(self.query("SELECT cost_status,cost_rub FROM usage_events ORDER BY rowid")[-1],{"cost_status":"actual","cost_rub":"0.0042"})
                self.assertEqual(len(self.calls),4)
                self.assertFalse(self.app.state.dialog_agent.lock.locked())
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)

    def test_strict_slots_and_future_day_contract(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            Slots(guests=True)
        with self.assertRaises(ValidationError):
            Slots(weekday=4)
        with self.assertRaises(ValidationError):
            Slots(start_hour=22,duration_hours=3)
        s=Slots(weekday=3,day_offset=7,guests=2,start_hour=18,duration_hours=2)
        self.assertEqual(s.end_hour,20)
        self.assertEqual(choose_tool(Plan(action="visit",slots=s),NOW)[0],"check_availability")

    def test_run_contract(self):
        old=json.loads((ROOT/".bridge/tasks/task-16/run.json").read_text(encoding="utf-8"))
        new=json.loads((ROOT/".bridge/tasks/task-17/run.json").read_text(encoding="utf-8"))
        self.assertEqual(new,{**old,"task":17,"branch":"bridge/task-17","worktree":"task-17"})
        previous=json.loads((ROOT/".bridge/tasks/task-18/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-19/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":19,"branch":"bridge/task-19","worktree":"task-19"})
        latest=json.loads((ROOT/".bridge/tasks/task-20/run.json").read_text(encoding="utf-8"))
        self.assertEqual(latest,{**current,"task":20,"branch":"bridge/task-20","worktree":"task-20"})
        old38=json.loads((ROOT/".bridge/tasks/task-38/run.json").read_text(encoding="utf-8"))
        new39=json.loads((ROOT/".bridge/tasks/task-39/run.json").read_text(encoding="utf-8"))
        self.assertEqual(new39,{**old38,"task":39,"branch":"bridge/task-39","worktree":"task-39"})
        new40=json.loads((ROOT/".bridge/tasks/task-40/run.json").read_text(encoding="utf-8"))
        self.assertEqual(new40,{**new39,"task":40,"branch":"bridge/task-40","worktree":"task-40"})
        new41=json.loads((ROOT/".bridge/tasks/task-41/run.json").read_text(encoding="utf-8"))
        new42=json.loads((ROOT/".bridge/tasks/task-42/run.json").read_text(encoding="utf-8"))
        self.assertEqual(new42,{**new41,"task":42,"branch":"bridge/task-42","worktree":"task-42"})
        new43=json.loads((ROOT/".bridge/tasks/task-43/run.json").read_text(encoding="utf-8"))
        self.assertEqual(new43,{**new42,"task":43,"branch":"bridge/task-43","worktree":"task-43"})



    def test_task45_exact_v5_and_s1_required_nullable_contract(self):
        self.assertEqual(sha256(FIRST_CONTRACT.encode("utf-8")).hexdigest(),
                         "34538f3c846778525ae9ee1321dd368a6b6e72248180700c3b496fda84f1a3b1")
        expected=json.loads((ROOT/"tests"/"fixtures"/"s1_tools.json").read_text(encoding="utf-8"))
        self.assertEqual(declarations((LOCAL_REPLY,*READ_TOOLS)),expected)
        empty=wire_slots(slots())
        self.assertEqual(set(empty),{"name","guests","date","start_hour","end_hour","duration_hours"})
        for cls,extra in ((CalendarPlan,{}),(CalendarReply,{"reply_text":"Здравствуйте!"})):
            with self.subTest(model=cls.__name__):
                value={"action":"other","slots":empty,**extra}
                self.assertEqual(parse_plan(cls,json.dumps(value),required_slots=True).slots.model_dump(),empty)
                for key in empty:
                    with self.subTest(omitted=key),self.assertRaises(LLMError) as caught:
                        parse_plan(cls,json.dumps({**value,"slots":{k:v for k,v in empty.items() if k!=key}}),required_slots=True)
                    self.assertEqual(caught.exception.code,"LLM_JSON_CONTRACT")
        # S1 applies only at the native tool boundary; retain the final JSON
        # and the canonical write contracts and their existing validators.
        self.assertEqual(parse_plan(CalendarReply,json.dumps({"action":"other","slots":{},"reply_text":"Здравствуйте!"})).slots.model_dump(),empty)
        for decl in declarations(("create_reservation","cancel_reservation")):
            params=decl["function"]["parameters"]
            self.assertNotIn("slots",params["properties"])
            self.assertNotIn("CalendarSlots",params.get("$defs",{}))

    @bounded_async
    async def test_task45_missing_slots_rejected_before_mcp_and_state_preserved(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            prior=slots(guests=8,weekday=4,day_offset=1,start_hour=15)
            self.queue("visit",prior,"До какого часа нужен столик?")
            initial=self.result(await self.turn(ident,"На пятницу на восемь человек в три часа дня."))
            self.assertFalse(initial["availability_checked"])
            before_mcp=sum(x["component"]=="mcp" and x["operation"]=="tools/call" for x in self.app.state.journal.read_events())
            self.assertGreater(before_mcp,0)
            missing=wire_slots(prior)
            del missing["guests"]
            self.responses.append(Response(tool_frames(LOCAL_REPLY,{"action":"visit","slots":missing,"reply_text":"Уточните время."})))
            e=await self.turn(ident,"На два часа.")
            self.assertEqual(e[-1]["code"],"LLM_JSON_CONTRACT")
            missing=wire_slots({**prior,"end_hour":17,"duration_hours":2})
            del missing["name"]
            self.responses.append(Response(tool_frames("check_availability",{"action":"visit","slots":missing})))
            e=await self.turn(ident,"До пяти вечера.")
            self.assertEqual(e[-1]["code"],"LLM_TOOL_REJECTED")
            d=await self.good("/api/dialogs/get","POST",{"dialog_id":ident})
            self.assertEqual(d["slots"],prior)
            self.assertIsNone(d["proposal"])
            self.assertIsNone(d["reservation"])
            self.assertEqual(len(self.calls),3)
            self.assertEqual(self.responses,[])
            self.assertEqual(d["costs"]["count"],3)
            self.assertEqual(sum(x["component"]=="mcp" and x["operation"]=="tools/call" for x in self.app.state.journal.read_events()),before_mcp)
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":0}])

    @bounded_async
    async def test_task45_custom_prompt_applies_to_both_phases_without_v5_final(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            custom="Мой общий промпт. Отвечай кратко."
            await self.good("/api/prompt","PUT",{"text":custom})
            self.queue("info",slots(),FACT_MARKER,"get_restaurant_info",{})
            d=self.result(await self.turn(ident,"Какие часы работы?"))
            self.assertEqual(d["turns"][-1]["reply_text"],EXPECTED)
            self.assertEqual((await self.good("/api/prompt"))["text"],custom)
            self.assertEqual([x["tool_choice"] for x in self.calls],["required","none"])
            first,final=[x["messages"][0]["content"] for x in self.calls]
            self.assertTrue(first.startswith(custom+"\n\nОбязательный контракт приложения:\n"))
            self.assertIn(FIRST_CONTRACT,first)
            self.assertTrue(final.startswith(custom))
            self.assertNotIn(FIRST_CONTRACT,final)
            self.assertNotIn(FIRST_INTEGRATION_CONTRACT,final)
            self.assertEqual(self.calls[1]["response_format"],{"type":"json_object"})


    @bounded_async
    async def test_task46_early_busy_and_release_followup(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            prior=slots(guests=8,weekday=4,day_offset=1,start_hour=15)
            self.queue("visit",{**prior,"guests":12},"Уточните длительность.")
            d=self.result(await self.turn(ident,"На пятницу в 15 на 12 человек"))
            self.assertEqual(d["turns"][-1]["reply_text"],CAPACITY_TEXT)
            self.queue("visit",prior,"До какого часа нужен столик?")
            d=self.result(await self.turn(ident,"Тогда на восемь человек"))
            reply=d["turns"][-1]["reply_text"]
            self.assertIn("20:00",reply)
            self.assertNotIn("До какого часа",reply)
            self.assertEqual(d["slots"],prior)
            self.assertFalse(d["availability_checked"])
            self.assertIsNone(d["proposal"])
            # Replay the actual failing variant: respond despite a full interval.
            full={**prior,"end_hour":18,"duration_hours":3}
            self.queue("availability",full,"Не знаю, назовите другое время.")
            d=self.result(await self.turn(ident,"А во сколько освободится этот столик?"))
            self.assertIn("20:00",d["turns"][-1]["reply_text"])
            self.assertEqual(d["slots"],full)
            self.assertIsNone(d["proposal"])
            self.assertIsNone(d["reservation"])
            self.assertEqual(len(self.calls),3)
            self.assertEqual(self.query("SELECT count(*) AS n FROM processed_operations"),[{"n":0}])

    @bounded_async
    async def test_task46_free_start_then_until_closing(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ident=(await self.create())["id"]
            prior=slots(guests=8,weekday=4,day_offset=1,start_hour=20)
            # Even a native read selected for a partial interval is safe.
            self.responses.append(Response(tool_frames("check_availability",{"action":"visit","slots":prior})))
            d=self.result(await self.turn(ident,"На пятницу на восемь в 20 часов"))
            self.assertIn("До какого часа",d["turns"][-1]["reply_text"])
            self.assertFalse(d["availability_checked"])
            self.assertEqual(d["slots"],prior)
            self.assertIsNone(d["proposal"])
            self.assertEqual(len(self.calls),1)
            full={**prior,"end_hour":24}
            self.queue("visit",full,FACT_MARKER,"check_availability")
            d=self.result(await self.turn(ident,"До закрытия"))
            self.assertEqual(d["slots"],{**full,"duration_hours":4})
            self.assertTrue(d["availability_checked"])
            self.assertIn("24:00",d["turns"][-1]["reply_text"])
            self.assertIsNone(d["reservation"])
            system=self.calls[1]["messages"][0]["content"]
            snapshot=json.loads(system.split("Данные сервера: ",1)[1])
            self.assertEqual(snapshot["close_hour"],24)
            self.assertIn("до закрытия",system)
            self.assertEqual(len(self.calls),3)
            self.assertEqual(self.responses,[])

    def test_task46_next_free_start_respects_contiguous_duration(self):
        from backend.dialog_agent import next_free_start
        tables=[{"busy":[{"start_hour":15,"end_hour":20},{"start_hour":21,"end_hour":23}]}]
        self.assertEqual(next_free_start(tables,15,24,1),20)
        self.assertIsNone(next_free_start(tables,15,24,2))
        tables.append({"busy":[{"start_hour":15,"end_hour":19}]})
        self.assertEqual(next_free_start(tables,15,24,3),19)


if __name__=="__main__":
    unittest.main()
