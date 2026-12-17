"""Synthetic tests of the internal stage-10 adapter; no real speech/network."""
import asyncio
import base64
from contextlib import asynccontextmanager
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx

from backend.config import Config
from backend.contracts import Operation
from backend.dialog_store import EMPTY
from backend.journal import JournalUnavailable
from backend.main import create_app
from backend.settings import LLM, STT, TTS, ModelInput, SettingsError
from backend.tts import PolzaTTS, TTSError, CANDIDATE_VOICES, payload_for, URL
from test_backend import bounded_async
from test_settings import MemorySource, SyntheticKeyMetadata

KEY = "synthetic-voice-fixture"
AUDIO = b"ID3" + b"synthetic-output-not-a-real-recording"
ENCODED = base64.b64encode(AUDIO).decode("ascii")
MASHA = "ru-RU-Masha:MAI-Voice-2-Flash"
LEV = "ru-RU-Lev:MAI-Voice-2-Flash"
REPLY = "Ресторан открыт с 12 до 24 часов."


class TTSTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = Config(log_path=Path(tmp.name)/"events.jsonl", db_path=Path(tmp.name)/"db.sqlite3")
        self.vault = MemorySource()
        self.responses, self.calls = [], []
        self.metadata = SyntheticKeyMetadata()
        self.app = create_app(self.cfg, secret_source=self.vault, provider_transport=self.metadata)

    def adapter(self, app=None):
        app = app or self.app
        return PolzaTTS(app.state.settings_service, app.state.dialog_agent.store,
                        app.state.llm_probe.lock, self.io)

    @asynccontextmanager
    async def io(self, key, payload):
        self.assertEqual(key, KEY)
        self.calls.append(dict(payload))
        if not self.responses:
            raise AssertionError("Unexpected synthetic TTS call")
        value = self.responses.pop(0)
        if isinstance(value, BaseException):
            raise value
        yield value

    def settings(self, selection="mai", save=True, app=None):
        service = (app or self.app).state.settings_service
        ctx = Operation.new()
        if save:
            service.save_key(ctx, KEY)
        service.save_models(ctx, ModelInput(stt=STT, llm=LLM, tts=selection))
        return service

    def completed(self, app=None, dialog_id=None, reply=REPLY, finish=True):
        store = (app or self.app).state.dialog_agent.store
        ident = dialog_id or store.create(Operation.new())["id"]
        ctx = Operation.new(dialog_id=ident, turn_id=uuid4().hex)
        store.begin(ctx, "Когда открыт ресторан?")
        if finish:
            store.finish(ctx, reply, dict(EMPTY), False, store.now().date().isoformat())
        return ctx

    def response(self, selection="mai", amount="0.00123456789", **updates):
        value = {"audio":ENCODED, "contentType":"audio/mpeg", "model":TTS[selection], "duration":2}
        if amount is not None:
            value["usage"]={"characters":31,"cost_rub":amount}
        value.update(updates)
        # Exact JSON numeric spelling rather than a binary float.
        raw=json.dumps(value)
        if amount is not None:
            raw=raw.replace('"cost_rub": '+json.dumps(amount), '"cost_rub": '+amount)
        return httpx.Response(200,headers={"content-type":"application/json"},content=raw.encode())

    def rows(self, app=None):
        db=(app or self.app).state.database
        ctx=Operation.new()
        with db.connection(ctx) as conn:
            return db.execute(conn,ctx,
                "SELECT role,dialog_id,operation_id,cost_status,cost_rub,status,quantity,unit FROM usage_events ORDER BY rowid")

    def turn(self, ctx, app=None):
        return (app or self.app).state.dialog_agent.store.get(ctx, ctx.dialog_id)["turns"][-1]

    def error(self, code, exc):
        self.assertEqual(exc.exception.code,code)

    @bounded_async
    async def test_both_voices_exact_request_and_cost(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            for voice in (MASHA, LEV):
                selection="mai"
                self.settings(selection,save=False)
                ctx=self.completed()
                self.responses.append(self.response(selection))
                result=await self.adapter().run(ctx,voice)
                self.assertEqual(self.calls[-1],{"model":TTS[selection],"voice":voice,"input":REPLY,"response_format":"mp3"})
                self.assertEqual(self.metadata.calls,[KEY]*(1+len(self.calls)))
                self.assertEqual((result.model,result.voice,result.mime,result.audio),(TTS[selection],voice,"audio/mpeg",AUDIO))
                self.assertEqual(result.cost.cost_rub,Decimal("0.00123456789"))
                self.assertEqual(result.dialog_cost["total_rub"],"0.00123456789")
                self.assertEqual(self.turn(ctx)["reply_text"],REPLY)
            rows=self.rows()
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r["role"]=="tts" and r["cost_status"]=="actual" and r["quantity"]=="31" and r["unit"]=="characters" for r in rows))
        log=self.cfg.log_path.read_bytes()
        self.assertNotIn(KEY.encode(),log)
        self.assertNotIn(AUDIO,log)
        self.assertNotIn(ENCODED.encode(),log)
        self.assertFalse(any(p.suffix in {".mp3",".wav",".ogg",".pcm"} for p in self.cfg.db_path.parent.rglob("*")))

    @bounded_async
    async def test_off_without_key_no_usage_or_call(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings("off",save=False)
            ctx=self.completed()
            self.assertIsNone(await self.adapter().run(ctx,None))
            self.assertEqual(self.calls,[])
            self.assertEqual(self.rows(),[])
            self.assertEqual(self.turn(ctx)["reply_text"],REPLY)

    @bounded_async
    async def test_invalid_voice_missing_key_and_pending_turn_no_provider(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings("mai",save=False)
            ctx=self.completed()
            with self.assertRaises(TTSError) as exc:
                await self.adapter().run(ctx,"alloy")
            self.error("TTS_VOICE",exc)
            with self.assertRaises(SettingsError) as exc:
                await self.adapter().run(ctx,MASHA)
            self.error("KEY_MISSING",exc)
            self.settings()
            pending=self.completed(finish=False)
            with self.assertRaises(TTSError) as exc:
                await self.adapter().run(pending,MASHA)
            self.error("TTS_TURN",exc)
            self.assertEqual(self.calls,[])
            self.assertEqual(self.rows(),[])

    @bounded_async
    async def test_binary_audio_has_unknown_cost(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            ctx=self.completed()
            self.responses.append(httpx.Response(200,headers={"content-type":"audio/mpeg"},content=AUDIO))
            result=await self.adapter().run(ctx,MASHA)
            self.assertEqual(result.audio,AUDIO)
            self.assertEqual(result.cost.cost_status,"unknown")
            self.assertIsNone(result.cost.cost_rub)
            self.assertEqual(result.dialog_cost["unknown_count"],1)
            self.assertIsNone(self.rows()[0]["cost_rub"])
            self.assertNotIn(AUDIO,self.cfg.log_path.read_bytes())

    @bounded_async
    async def test_format_model_and_audio_errors_keep_text_and_cost(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            cases=[(self.response(audio="!!"),"TTS_AUDIO"),
                   (self.response(model="google/gemini-3.8-flash-lite-tts"),"TTS_MODEL_MISMATCH"),
                   (self.response(contentType="text/html"),"TTS_AUDIO")]
            for response,code in cases:
                ctx=self.completed()
                self.responses.append(response)
                with self.assertRaises(TTSError) as exc:
                    await self.adapter().run(ctx,MASHA)
                self.error(code,exc)
                self.assertEqual(self.turn(ctx)["state"],"completed")
                self.assertEqual(self.turn(ctx)["reply_text"],REPLY)
            self.assertEqual(len(self.calls),3)
            self.assertTrue(all(r["status"]=="error" and r["cost_rub"]=="0.00123456789" for r in self.rows()))

    @bounded_async
    async def test_http_refusal_not_retried_and_invalid_json_omitted(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            ctx=self.completed()
            self.responses.append(httpx.Response(401,headers={"content-type":"application/json"},
                content=b'{"usage":{"cost_rub":0.02},"error":{"message":"synthetic refusal"}}'))
            with self.assertRaises(TTSError) as exc:
                await self.adapter().run(ctx,MASHA)
            self.error("TTS_INVALID_KEY",exc)
            ctx=self.completed()
            self.responses.append(httpx.Response(200,headers={"content-type":"application/json"},
                                                 content=(ENCODED+" malformed").encode()))
            with self.assertRaises(TTSError) as exc:
                await self.adapter().run(ctx,MASHA)
            self.error("TTS_FORMAT",exc)
            self.assertEqual(len(self.calls),2)
            self.assertEqual([r["cost_rub"] for r in self.rows()],["0.02",None])
            self.assertNotIn(ENCODED.encode(),self.cfg.log_path.read_bytes())

    @bounded_async
    async def test_transport_retry_is_two_durable_attempts(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            ctx=self.completed()
            self.responses=[httpx.ReadTimeout("synthetic transport"),self.response()]
            result=await self.adapter().run(ctx,MASHA)
            self.assertEqual(result.dialog_cost["unknown_count"],1)
            self.assertEqual(len(self.calls),2)
            rows=self.rows()
            self.assertEqual([r["status"] for r in rows],["error","ok"])
            self.assertEqual([r["cost_status"] for r in rows],["unknown","actual"])
            self.assertTrue(all(r["operation_id"]==ctx.turn_id for r in rows))

    @bounded_async
    async def test_replay_after_restart_and_old_turn_do_not_charge(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            ctx=self.completed()
            self.responses.append(self.response())
            await self.adapter().run(ctx,MASHA)
        app=create_app(self.cfg,secret_source=self.vault,provider_transport=self.metadata)
        async with app.router.lifespan_context(app):
            with self.assertRaises(TTSError) as exc:
                await self.adapter(app).run(ctx,MASHA)
            self.error("TTS_REPLAY",exc)
            self.completed(app=app,dialog_id=ctx.dialog_id)
            with self.assertRaises(TTSError) as exc:
                await self.adapter(app).run(ctx,MASHA)
            self.error("TTS_TURN",exc)
            self.assertEqual(len(self.rows(app)),1)
        self.assertEqual(len(self.calls),1)

    @bounded_async
    async def test_journal_failure_and_shared_lock_prevent_call(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            ctx=self.completed()
            async with self.app.state.llm_probe.lock:
                with self.assertRaises(TTSError) as exc:
                    await self.adapter().run(ctx,MASHA)
                self.error("TTS_BUSY",exc)
            journal=self.app.state.journal
            original=journal.write
            def fail(**kw):
                if kw["component"]=="tts" and kw["step"]=="request":
                    raise JournalUnavailable("synthetic failure")
                return original(**kw)
            with patch.object(journal,"write",side_effect=fail):
                with self.assertRaises(JournalUnavailable):
                    await self.adapter().run(ctx,MASHA)
            self.assertEqual(self.calls,[])
            self.assertEqual(self.rows(),[])

    @bounded_async
    async def test_cancellation_response_limit_and_secret_reflection(self):
        async with self.app.router.lifespan_context(self.app):
            self.settings()
            ctx=self.completed()
            self.responses.append(asyncio.CancelledError())
            with self.assertRaises(asyncio.CancelledError):
                await self.adapter().run(ctx,MASHA)
            self.assertEqual(self.rows()[0]["status"],"unknown")
            ctx=self.completed()
            self.responses.append(self.response())
            with patch("backend.tts.MAX_REPLY",8):
                with self.assertRaises(TTSError) as exc:
                    await self.adapter().run(ctx,MASHA)
                self.error("TTS_RESPONSE_LIMIT",exc)
            ctx=self.completed()
            self.responses.append(self.response(audio=base64.b64encode(b"ID3"+KEY.encode()).decode()))
            with self.assertRaises(TTSError) as exc:
                await self.adapter().run(ctx,MASHA)
            self.error("TTS_SECRET_REFLECTION",exc)
            self.assertEqual(len(self.calls),3)
            self.assertEqual(self.turn(ctx)["reply_text"],REPLY)
            self.assertNotIn(KEY.encode(),self.cfg.log_path.read_bytes())

    def test_payload_bounds_and_model_specific_voice(self):
        self.assertEqual(payload_for("mai",CANDIDATE_VOICES["mai"][1],REPLY)["model"],TTS["mai"])
        for selection,voice,text in (("off",None,REPLY),("mai","alloy",REPLY),
                                     ("mai",MASHA,""),("mai",MASHA,"a"*5001)):
            with self.assertRaises(TTSError):
                payload_for(selection,voice,text)
