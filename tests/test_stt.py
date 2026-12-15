"""Stage-9 adapter/HTTP tests. No real provider or microphone."""
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

import httpx

from backend.config import Config
from backend.contracts import Operation
from backend.main import create_app
from backend.stt import URL, HISTORY_URL, MAX_AUDIO, history_cost
from test_backend import request, bounded_async
from test_settings import MemorySource, SyntheticKeyMetadata

KEY = "synthetic-stt-fixture"
AUDIO = b"\x1a\x45\xdf\xa3" + b"fixture-audio-not-real-media"
JSON_HEADERS = [(b"content-type", b"application/json")]
AUDIO_HEADERS = [(b"host", b"127.0.0.1:8768"), (b"content-type", b"audio/webm;codecs=opus")]


class STTTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = Config(log_path=Path(tmp.name)/"events.jsonl", db_path=Path(tmp.name)/"db.sqlite3")
        self.vault = MemorySource()
        self.responses, self.histories, self.calls = [], [], []
        self.metadata = SyntheticKeyMetadata()
        self.app = self.new_app()

    def new_app(self):
        return create_app(self.cfg, secret_source=self.vault, stt_transport=self.io, provider_transport=self.metadata)

    @asynccontextmanager
    async def io(self, method, url, key, **kwargs):
        self.assertEqual(key, KEY)
        self.calls.append((method, url))
        if method == "GET":
            self.assertEqual(url, HISTORY_URL)
            items = self.histories.pop(0) if self.histories else []
            # Stamp synthetic completed generations at the observed history
            # read, rather than before the HTTP request and its SQLite audit.
            items = [{**item, "createdAt":datetime.now(timezone.utc).isoformat()} for item in items]
            yield httpx.Response(200, json={"items":items, "meta":{"total":len(items)}})
            return
        self.assertEqual((method, url), ("POST", URL))
        self.assertEqual(kwargs["data"], {"model":"ai-sage/gigaam-v3","response_format":"json"})
        self.assertEqual(kwargs["files"], {"file":("fragment.webm",AUDIO,"audio/webm")})
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        yield value

    async def api(self,path,method="GET",data=None,app=None):
        status, _, raw = await request(app or self.app,path,method,
            json.dumps(data).encode() if data is not None else b"",JSON_HEADERS,timeout=27)
        self.assertNotIn(KEY.encode(),raw)
        self.assertEqual(status,200)
        return json.loads(raw)["data"]

    async def setup_dialog(self, save=True):
        if save:
            await self.api("/api/settings/key","PUT",{"api_key":KEY})
        return (await self.api("/api/dialogs","POST",{}))["id"]

    async def stt(self, ident, fragment=None, audio=AUDIO, headers=AUDIO_HEADERS, app=None, extra=b""):
        fragment = fragment or uuid4().hex
        query=f"dialog_id={ident}&fragment_id={fragment}".encode()+extra
        status,h,raw=await request(app or self.app,"/api/dialogs/stt","POST",audio,headers,query,timeout=27)
        self.assertEqual(h[b"cache-control"],b"no-store")
        self.assertNotIn(KEY.encode(),raw)
        self.assertNotIn(AUDIO,raw)
        return status,json.loads(raw)

    def rows(self):
        db=self.app.state.database
        ctx=Operation.new()
        with db.connection(ctx) as conn:
            return db.execute(conn,ctx,"SELECT role,dialog_id,operation_id,cost_status,cost_rub,status,source FROM usage_events ORDER BY rowid")

    def posts(self):
        return sum(m=="POST" for m,_ in self.calls)

    def candidate(self, ident="generation-1", cost=0.125):
        return {"id":ident,"model":"ai-sage/gigaam-v3","requestType":"stt",
                "createdAt":datetime.now(timezone.utc).isoformat(),"status":"completed","cost":cost}

    @bounded_async
    async def test_success_exact_cost_and_restart_duplicate(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            fragment=uuid4().hex
            self.responses.append(httpx.Response(200,content=b'{"text":"hello","usage":{"cost_rub":0.00123456789}}'))
            status,payload=await self.stt(ident,fragment)
            self.assertEqual(status,200)
            data=payload["data"]
            self.assertEqual((data["text"],data["fragment_id"]),("hello",fragment))
            self.assertEqual(data["cost"]["cost_rub"],"0.00123456789")
            self.assertEqual(data["dialog_cost"]["total_rub"],"0.00123456789")
            self.assertEqual(self.metadata.calls,[KEY,KEY])
            self.assertEqual((await self.api("/api/dialogs/get","POST",{"dialog_id":ident}))["turns"],[])
        app=self.new_app()
        async with app.router.lifespan_context(app):
            status,payload=await self.stt(ident,fragment,app=app)
            self.assertEqual((status,payload["error"]["code"]),(409,"STT_DUPLICATE"))
            self.assertEqual((await self.api("/api/dialogs/get","POST",{"dialog_id":ident},app))["costs"]["total_rub"],"0.00123456789")
        self.assertEqual(self.posts(),1)
        self.assertEqual(len(self.rows()),1)
        raw=self.cfg.log_path.read_bytes()
        self.assertNotIn(AUDIO,raw)
        self.assertNotIn(KEY.encode(),raw)
        import base64
        self.assertNotIn(base64.b64encode(AUDIO),raw)
        self.assertFalse(any(p.suffix in {".webm",".wav",".ogg",".m4a"} for p in self.cfg.db_path.parent.rglob("*")))

    @bounded_async
    async def test_history_unique_estimated(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            self.responses.append(httpx.Response(200,json={"text":"recognized"}))
            # Public API documents history cost as a decimal string.
            self.histories=[[],[{**self.candidate(cost="0.125"),"requestType":"audio"}]]
            status,payload=await self.stt(ident)
            self.assertEqual(status,200)
            self.assertEqual(payload["data"]["cost"]["cost_status"],"estimated")
            self.assertEqual(payload["data"]["cost"]["cost_rub"],"0.125")
            self.assertEqual(payload["data"]["dialog_cost"]["estimated_rub"],"0.125")
            self.assertEqual(len(self.rows()),1)

    @bounded_async
    async def test_history_exact_id_actual_and_duplicate_attribution(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            item=self.candidate(cost="0.125")
            self.responses=[httpx.Response(200,json={"text":"one","id":item["id"]}),
                            httpx.Response(200,json={"text":"two","id":item["id"]})]
            self.histories=[[],[item],[],[item]]
            status,payload=await self.stt(ident)
            self.assertEqual(status,200)
            self.assertEqual(payload["data"]["cost"]["cost_status"],"actual")
            status,payload=await self.stt(ident)
            self.assertEqual(status,200)
            self.assertEqual(payload["data"]["cost"]["cost_status"],"unknown")
            self.assertEqual(payload["data"]["dialog_cost"]["total_rub"],"0.125")

    def test_task42_history_money_validated_without_float_or_guesses(self):
        from decimal import Decimal
        for val in ("0.001234567890123456789",Decimal("0.001234567890123456789")):
            result=history_cost(val,"fixture","actual")
            self.assertEqual(result.cost_status,"actual")
            self.assertEqual(result.to_json()["cost_rub"],"0.001234567890123456789")
        for val in (None,True,"NaN","-0.1","1e9999"," 0.1","1,5","1"*90,0.125):
            self.assertEqual(history_cost(val,"fixture","estimated").cost_status,"unknown")

    @bounded_async
    async def test_ambiguous_history_unknown(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            self.responses.append(httpx.Response(200,json={"text":"recognized"}))
            self.histories=[[],[self.candidate("a"),self.candidate("b")]]
            status,payload=await self.stt(ident)
            self.assertEqual(status,200)
            self.assertIsNone(payload["data"]["cost"]["cost_rub"])
            self.assertEqual(payload["data"]["dialog_cost"]["unknown_count"],1)

    @bounded_async
    async def test_transport_retry_separate_costs(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            self.responses=[httpx.ReadTimeout("synthetic transport"),httpx.Response(200,content=b'{"text":"ok","usage":{"cost_rub":0.02}}')]
            status,payload=await self.stt(ident)
            self.assertEqual(status,200)
            self.assertEqual(self.posts(),2)
            rows=self.rows()
            self.assertEqual(len(rows),2)
            self.assertEqual([r["cost_status"] for r in rows],["unknown","actual"])
            self.assertEqual([r["status"] for r in rows],["error","ok"])
            self.assertEqual(rows[0]["operation_id"],rows[1]["operation_id"])
            self.assertEqual(payload["data"]["dialog_cost"]["unknown_count"],1)

    @bounded_async
    async def test_explicit_error_and_invalid_json_never_retry(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            self.responses=[httpx.Response(401,content=b'{"usage":{"cost_rub":0.01}}'),
                            httpx.Response(200,content=b"not json")]
            status,payload=await self.stt(ident)
            self.assertEqual((status,payload["error"]["code"]),(502,"STT_INVALID_KEY"))
            self.assertEqual(self.posts(),1)
            status,payload=await self.stt(ident)
            self.assertEqual((status,payload["error"]["code"]),(502,"STT_FORMAT"))
            self.assertEqual(self.posts(),2)
            self.assertEqual([r["cost_rub"] for r in self.rows()],["0.01",None])

    @bounded_async
    async def test_missing_key_and_invalid_input_no_provider(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog(save=False)
            status,payload=await self.stt(ident)
            self.assertEqual((status,payload["error"]["code"]),(409,"KEY_MISSING"))
            await self.api("/api/settings/key","PUT",{"api_key":KEY})
            for args,expected in [({"audio":b""},422),({"audio":b"invalid audio"},422),
                                  ({"headers":[(b"host",b"localhost"),(b"content-type",b"application/json")]},415),
                                  ({"extra":b"&url=other"},422),({"extra":b"&fragment_id=duplicate"},422),
                                  ({"audio":b"x"*(MAX_AUDIO+1)},413)]:
                status,_=await self.stt(ident,**args)
                self.assertEqual(status,expected)
            status,_=await self.stt("a"*32)
            self.assertEqual(status,404)
            self.assertEqual(self.calls,[])
            self.assertEqual(self.rows(),[])

    @bounded_async
    async def test_local_boundary_and_shared_lock(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            for headers in ([AUDIO_HEADERS[1]],[(b"host",b"evil.example"),AUDIO_HEADERS[1]],
                            AUDIO_HEADERS+[(b"origin",b"https://evil.example")]):
                status,_=await self.stt(ident,headers=headers)
                self.assertEqual(status,403)
            async with self.app.state.llm_probe.lock:
                status,payload=await self.stt(ident)
                self.assertEqual((status,payload["error"]["code"]),(409,"STT_BUSY"))
            self.assertEqual(self.calls,[])
            self.assertEqual(self.rows(),[])

    @bounded_async
    async def test_secret_reflection_and_journal_failure(self):
        async with self.app.router.lifespan_context(self.app):
            ident=await self.setup_dialog()
            self.responses=[httpx.Response(200,json={"text":KEY,"usage":{"cost_rub":0.03}})]
            status,payload=await self.stt(ident)
            self.assertEqual((status,payload["error"]["code"]),(502,"STT_SECRET_REFLECTION"))
            self.assertNotIn(KEY.encode(),self.cfg.log_path.read_bytes())
            self.assertEqual(self.rows()[0]["cost_rub"],"0.03")
            from unittest.mock import patch
            from backend.journal import JournalUnavailable
            journal=self.app.state.journal
            original=journal.write
            def fail(**kw):
                if kw["component"]=="stt" and kw["step"]=="request":
                    raise JournalUnavailable("synthetic failure")
                return original(**kw)
            with patch.object(journal,"write",side_effect=fail):
                status,payload=await self.stt(ident)
                self.assertEqual((status,payload["error"]["code"]),(503,"JOURNAL_UNAVAILABLE"))
            self.assertEqual(self.posts(),1)
            self.assertEqual(len(self.rows()),1)
