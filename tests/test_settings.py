"""Stage 4 tests: synthetic credentials only, isolated DB, no real provider IO."""
from contextlib import closing, contextmanager
from decimal import Decimal
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from cryptography.fernet import Fernet

from backend.config import Config, ROOT
from backend.contracts import Cost, Operation
from backend.database import Database
from backend.journal import Journal
from backend.main import create_app
from backend.polza import KEY_URL, MAX_RESPONSE, NoRedirect, key_transport
from backend.secret_store import SecretUnavailable
from backend.settings import LLM, STT, TTS, ModelInput
from test_backend import bounded_async, request

# Synthetic values, never real provider credentials.
KEY_A = "synthetic-lesson08-provider-A"
KEY_B = "synthetic-lesson08-provider-B"
JSON_HEADERS = [(b"content-type", b"application/json")]


@contextmanager
def fixture_connection(path):
    """Own both the connection lifetime and the fixture transaction.

    sqlite3.Connection's context manager commits/rolls back but does not
    close the connection. Explicit closing is required before Windows can
    remove the temporary DB, including on an exception.
    """
    with closing(sqlite3.connect(path)) as conn, conn:
        yield conn


class MemorySource:
    """Trusted injected test dependency. Never touches OS credential storage."""
    def __init__(self):
        self.keys={}
        self.unavailable=False

    def get(self,instance_id,*,create=False):
        if self.unavailable:
            raise SecretUnavailable("synthetic unavailable")
        if instance_id not in self.keys:
            if not create:
                raise SecretUnavailable("synthetic missing")
            self.keys[instance_id]=Fernet.generate_key()
        return self.keys[instance_id]


class SyntheticKeyMetadata:
    """Injected metadata transport: never makes a real network request."""
    def __init__(self):
        self.calls=[]
        self.usage=Decimal("12.345678901")
        self.failure=None

    def __call__(self,key):
        self.calls.append(key)
        if self.failure is not None:
            raise self.failure
        return {"usage":self.usage}


class SettingsTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg=Config(db_path=Path(tmp.name)/"data.sqlite3",log_path=Path(tmp.name)/"events.jsonl")
        self.vault=MemorySource()
        self.calls=[]
        self.provider_result={"usage":Decimal("12.345678901"),"limit":None,"limit_remaining":None,
                              "label":KEY_A,"creator_user_id":"private-account","echo":KEY_B}
        self.app=self.create()

    def transport(self,key):
        self.calls.append(key)
        if isinstance(self.provider_result,Exception):
            raise self.provider_result
        return self.provider_result

    def create(self):
        return create_app(self.cfg,secret_source=self.vault,provider_transport=self.transport)

    async def api(self,path="/api/settings",method="GET",data=None,headers=None,app=None,query=b""):
        body=b"" if data is None else json.dumps(data).encode()
        status,h,raw=await request(app or self.app,path,method,body,
                                   headers if headers is not None else JSON_HEADERS if data is not None else [],
                                   query=query)
        self.assertEqual(h[b"cache-control"],b"no-store")
        self.assertNotIn(KEY_A.encode(),raw)
        self.assertNotIn(KEY_B.encode(),raw)
        return status,json.loads(raw)

    def good(self,result):
        status,body=result
        self.assertEqual(status,200,body)
        self.assertTrue(body["ok"])
        self.assertNotIn("key_id",body["data"])
        self.assertNotIn("key_cipher",body["data"])
        return body["data"]

    def bad(self,result,status,code):
        actual,body=result
        self.assertEqual(actual,status,body)
        self.assertFalse(body["ok"])
        self.assertEqual(body["error"]["code"],code)

    async def save(self,key=KEY_A):
        return self.good(await self.api("/api/settings/key","PUT",{"api_key":key}))

    def query(self,sql,params=()):
        with fixture_connection(self.cfg.db_path) as c:
            c.row_factory=sqlite3.Row
            return [dict(r) for r in c.execute(sql,params)]

    def assert_no_secrets(self):
        log=self.cfg.log_path.read_bytes()
        db=self.cfg.db_path.read_bytes()
        for value in (KEY_A.encode(),KEY_B.encode(),*self.vault.keys.values()):
            self.assertNotIn(value,log)
            self.assertNotIn(value,db)
        self.assertNotIn(b"private-account",log)

    @bounded_async
    async def test_v7_upgrade_preserves_provider_keys_and_voices(self):
        from backend.schema import SCHEMA_V7
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.good(await self.api("/api/settings/yandex","PUT",{"api_key":KEY_B,"folder_id":"folder"}))
        with closing(sqlite3.connect(self.cfg.db_path)) as conn:
            conn.execute("ALTER TABLE yandex_settings RENAME TO new_config")
            conn.execute(SCHEMA_V7[0])
            conn.execute("INSERT INTO yandex_settings SELECT id,1,folder_id,key_id,key_cipher,'alena' FROM new_config")
            conn.execute("DROP TABLE new_config")
            conn.execute("PRAGMA user_version=7")
            conn.commit()
        app=self.create()
        async with app.router.lifespan_context(app):
            service=app.state.settings_service
            ctx=Operation.new()
            self.assertEqual(service.provider_configuration(ctx)["routes"],dict.fromkeys(("stt","llm","tts"),"yandex"))
            self.assertEqual(service.live_credentials(ctx)[1:],(KEY_B,"folder","alena"))
            self.assertEqual(service.tts_assignment(ctx)[1:],("yandex","alena"))
            service.set_active_provider(ctx,"polza")
            self.assertEqual(service.llm_key(ctx,*service.llm_identity(ctx)),KEY_A)
            self.assertEqual(service.live_credentials(ctx)[1],KEY_B)

    @bounded_async
    async def test_independent_pipeline_credentials_and_restart(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            ctx=Operation.new()
            service=self.app.state.settings_service
            config=self.good(await self.api("/api/settings/yandex","PUT",{"api_key":KEY_B,"folder_id":"folder"}))
            self.assertEqual(config["active"],"polza")
            live={"provider":"yandex","model":"speech-realtime-deepseek-v4-flash","voice":"filipp"}
            self.good(await self.api("/api/settings/providers","PUT",live))
            models={"stt":STT,"llm":LLM,"tts":"off","voice":None,"stt_provider":"polza",
                    "llm_provider":"polza","tts_provider":"yandex","yandex_voice":"alena"}
            self.good(await self.api("/api/settings/models","PUT",models))
            self.assertEqual(service.stt_key(ctx,*service.stt_identity(ctx)),KEY_A)
            self.assertEqual(service.llm_key(ctx,*service.llm_identity(ctx)),KEY_A)
            self.assertEqual(service.tts_assignment(ctx)[1:],("yandex","alena"))
            self.assertEqual(service.tts_key(ctx,*service.tts_assignment(ctx)),KEY_B)
            self.assertEqual(service.live_credentials(ctx)[1:],(KEY_B,"folder","filipp"))
        app=self.create()
        async with app.router.lifespan_context(app):
            service=app.state.settings_service
            self.assertEqual(service.provider_configuration(ctx)["realtime"],live)
            service.save_models(ctx,ModelInput(**{**models,"stt_provider":"yandex","tts_provider":"polza"}))
            self.assertEqual(service.stt_key(ctx,*service.stt_identity(ctx)),KEY_B)
            self.assertEqual(service.tts_assignment(ctx)[1],"off")
            self.assertEqual(service.live_credentials(ctx)[1:],(KEY_B,"folder","filipp"))
        self.assert_no_secrets()

    @bounded_async
    async def test_defaults_catalog_and_no_external_calls(self):
        async with self.app.router.lifespan_context(self.app):
            data=self.good(await self.api())
            self.assertEqual(data["key_state"],"absent")
            self.assertIsNone(data["key_usage_rub"])
            self.assertEqual(data["models"],{"stt":STT,"llm":LLM,"tts":"off","voice":None})
            self.assertEqual({m["id"] for m in data["catalog"]["tts"]},set(TTS))
            from backend.schema import TTS_VOICES
            self.assertEqual({m["id"]:m["voices"] for m in data["catalog"]["tts"]},{k:list(v) for k,v in TTS_VOICES.items()})
            self.assertEqual({m["id"]:m["voices_verified"] for m in data["catalog"]["tts"]},{"off":False,"mai":True})
            self.assertEqual(data["costs"]["tts"]["total_rub"],"0")
            self.assertIsNone(data["costs"]["llm"]["total_rub"])
            self.assertTrue(data["model_calls_enabled"])
            self.bad(await self.api("/api/settings/check","POST",{}),409,"KEY_MISSING")
        self.assertEqual(self.calls,[])
        self.assertEqual(self.vault.keys,{})
        self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":10}])

    @bounded_async
    async def test_encrypted_save_restart_and_no_secret_echo(self):
        async with self.app.router.lifespan_context(self.app):
            data=await self.save()
            self.assertEqual(data["key_state"],"configured")
            self.assertEqual(data["key_mask"],"••••••••")
            row=self.query("SELECT instance_id,key_cipher,key_id FROM settings")[0]
            self.assertIsInstance(row["key_cipher"],bytes)
            self.assertEqual(Fernet(self.vault.keys[row["instance_id"]]).decrypt(row["key_cipher"]),KEY_A.encode())
            self.assertNotEqual(row["key_cipher"],KEY_A.encode())
            self.assertEqual(len(row["key_id"]),64)
        app=self.create()
        async with app.router.lifespan_context(app):
            self.assertEqual(self.good(await self.api(app=app))["key_state"],"configured")
            result=self.good(await self.api("/api/settings/check","POST",{},app=app))
            self.assertEqual(result["key_usage_rub"],"12.345678901")
        self.assertEqual(self.calls,[KEY_A,KEY_A,KEY_A])
        self.assert_no_secrets()

    @bounded_async
    async def test_key_replace_delete_readd_stable_identity(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            first=self.query("SELECT key_id,key_cipher FROM settings")[0]
            await self.save()
            second=self.query("SELECT key_id,key_cipher FROM settings")[0]
            self.assertEqual(first["key_id"],second["key_id"])
            self.assertNotEqual(first["key_cipher"],second["key_cipher"])
            await self.save(KEY_B)
            self.assertNotEqual(self.query("SELECT key_id FROM settings")[0]["key_id"],first["key_id"])
            data=self.good(await self.api("/api/settings/key","DELETE"))
            self.assertEqual(data["key_state"],"absent")
            self.assertEqual(self.query("SELECT key_id,key_cipher FROM settings"),[{"key_id":None,"key_cipher":None}])
            self.bad(await self.api("/api/settings/check","POST",{}),409,"KEY_MISSING")
            await self.save()
            self.assertEqual(self.query("SELECT key_id FROM settings")[0]["key_id"],first["key_id"])
        self.assertEqual(self.calls,[KEY_A,KEY_A,KEY_B,KEY_A])
        self.assert_no_secrets()

    @bounded_async
    async def test_storage_failure_is_not_overwrite_or_plaintext_fallback(self):
        async with self.app.router.lifespan_context(self.app):
            self.vault.unavailable=True
            self.bad(await self.api("/api/settings/key","PUT",{"api_key":KEY_A}),503,"SECRET_UNAVAILABLE")
            self.assertEqual(self.query("SELECT key_cipher FROM settings"),[{"key_cipher":None}])
            self.vault.unavailable=False
            await self.save()
            first=self.query("SELECT key_id,key_cipher FROM settings")
            self.vault.unavailable=True
            self.assertEqual(self.good(await self.api())["key_state"],"unavailable")
            self.bad(await self.api("/api/settings/key","PUT",{"api_key":KEY_B}),503,"SECRET_UNAVAILABLE")
            self.bad(await self.api("/api/settings/check","POST",{}),503,"SECRET_UNAVAILABLE")
            self.assertEqual(self.query("SELECT key_id,key_cipher FROM settings"),first)
            # Explicit removal still possible even if decryption is unavailable.
            self.assertEqual(self.good(await self.api("/api/settings/key","DELETE"))["key_state"],"absent")
        self.assertEqual(self.calls,[KEY_A])
        self.assert_no_secrets()

    @bounded_async
    async def test_wrong_encryption_key_does_not_replace_record(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            row=self.query("SELECT instance_id,key_cipher FROM settings")[0]
            original=self.vault.keys[row["instance_id"]]
            self.vault.keys[row["instance_id"]]=Fernet.generate_key()
            self.assertEqual(self.good(await self.api())["key_state"],"unavailable")
            self.bad(await self.api("/api/settings/key","PUT",{"api_key":KEY_B}),503,"SECRET_UNAVAILABLE")
            self.assertEqual(self.query("SELECT key_cipher FROM settings")[0]["key_cipher"],row["key_cipher"])
            self.vault.keys[row["instance_id"]]=original
            self.assertEqual(self.good(await self.api())["key_state"],"configured")
        self.assertEqual(self.calls,[KEY_A,KEY_A])
        self.assert_no_secrets()

    @bounded_async
    async def test_malformed_key_and_unknown_fields_are_omitted_from_audit(self):
        async with self.app.router.lifespan_context(self.app):
            for value in ({"api_key":KEY_A,"extra":KEY_B},{"api_key":True},
                          {"api_key":"short"},{"api_key":KEY_A+"\n"},{"other":KEY_A}):
                self.bad(await self.api("/api/settings/key","PUT",value,query=b"secret=synthetic-lesson08-provider-B"),
                         422,"INVALID_INPUT")
            status,_,raw=await request(self.app,"/api/settings/key","PUT",
                                      b'{"api_key":"'+KEY_A.encode(),JSON_HEADERS)
            self.assertEqual(status,400)
            self.assertNotIn(KEY_A.encode(),raw)
            self.assertIsNone(self.query("SELECT key_cipher FROM settings")[0]["key_cipher"])
        self.assertEqual(self.calls,[])
        self.assert_no_secrets()

    @bounded_async
    async def test_foreign_origin_and_no_write_without_json(self):
        async with self.app.router.lifespan_context(self.app):
            headers=JSON_HEADERS+[(b"origin",b"https://untrusted.invalid"),(b"host",b"127.0.0.1:8768")]
            self.bad(await self.api("/api/settings/key","PUT",{"api_key":KEY_A},headers=headers),403,"ORIGIN_REJECTED")
            same=JSON_HEADERS+[(b"origin",b"http://127.0.0.1:8768"),(b"host",b"127.0.0.1:8768")]
            self.good(await self.api("/api/settings/key","PUT",{"api_key":KEY_A},headers=same))
            rebound=[(b"host",b"untrusted.invalid"),(b"origin",b"http://untrusted.invalid")]
            self.bad(await self.api("/api/settings",headers=rebound),403,"HOST_REJECTED")
            self.bad(await self.api("/api/settings/key","DELETE",headers=rebound),403,"HOST_REJECTED")
            self.bad(await self.api("/api/settings/check","POST"),422,"INVALID_INPUT")
            self.bad(await self.api("/api/settings/key","DELETE",headers=headers),403,"ORIGIN_REJECTED")
            self.assertEqual(self.good(await self.api())["key_state"],"configured")
        self.assertEqual(self.calls,[KEY_A,KEY_A])

    @bounded_async
    async def test_model_selection_persisted_and_strict_allowlist(self):
        async with self.app.router.lifespan_context(self.app):
            with fixture_connection(self.cfg.db_path) as conn:
                conn.execute("UPDATE settings SET tts='lite',voice='alloy' WHERE id=1")
            saved=self.good(await self.api())
            self.assertEqual((saved["models"]["tts"],saved["models"]["voice"]),("off",None))
            self.assertEqual([item["id"] for item in saved["catalog"]["tts"]],["off","mai"])
            for choice in ("mai","off","mai"):
                data=self.good(await self.api("/api/settings/models","PUT",
                    {"stt":STT,"llm":LLM,"tts":choice,"voice":None}))
                self.assertEqual(data["models"]["tts"],choice)
            for invalid in ({"stt":"custom","llm":LLM,"tts":"off"},
                            {"stt":STT,"llm":LLM,"tts":"arbitrary"},
                            {"stt":STT,"llm":LLM,"tts":"flash","voice":"unverified"},
                            {"stt":STT,"llm":LLM,"tts":"off","url":"https://untrusted.invalid"}):
                self.bad(await self.api("/api/settings/models","PUT",invalid),422,"INVALID_INPUT")
        app=self.create()
        async with app.router.lifespan_context(app):
            self.assertEqual(self.good(await self.api(app=app))["models"]["tts"],"mai")
        self.assertEqual(self.calls,[])

    @bounded_async
    async def test_voice_migration_and_model_specific_selection(self):
        from backend.schema import SCHEMA_V3, TTS_VOICES
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            before=self.query("SELECT instance_id,key_id,key_cipher FROM settings")[0]
            self.good(await self.api("/api/settings/models","PUT",
                {"stt":STT,"llm":LLM,"tts":"mai","voice":None}))
        # Genuine v5 settings table on synthetic test data.
        with closing(sqlite3.connect(self.cfg.db_path)) as conn:
            conn.execute("ALTER TABLE settings RENAME TO settings_new")
            conn.execute(SCHEMA_V3[0])
            conn.execute("INSERT INTO settings SELECT * FROM settings_new")
            conn.execute("DROP TABLE settings_new")
            conn.execute("DROP TABLE IF EXISTS yandex_settings")
            conn.execute("PRAGMA user_version=5")
            conn.commit()
        app=self.create()
        async with app.router.lifespan_context(app):
            data=self.good(await self.api(app=app))
            self.assertEqual(data["models"]["tts"],"mai")
            self.assertIsNone(data["models"]["voice"])
            self.assertEqual(self.query("SELECT instance_id,key_id,key_cipher FROM settings")[0],before)
            self.assertEqual(data["key_state"],"configured")
            for selection,voice in (("mai",TTS_VOICES["mai"][1]),("off",None)):
                value={"stt":STT,"llm":LLM,"tts":selection,"voice":voice}
                self.assertEqual(self.good(await self.api("/api/settings/models","PUT",value,app=app))["models"],value)
            for selection,voice in (("off","alloy"),("mai","alloy"),("flash","alloy"),("lite","alloy")):
                self.bad(await self.api("/api/settings/models","PUT",
                    {"stt":STT,"llm":LLM,"tts":selection,"voice":voice},app=app),422,"INVALID_INPUT")
            self.good(await self.api("/api/settings/models","PUT",
                {"stt":STT,"llm":LLM,"tts":"mai","voice":TTS_VOICES["mai"][1]},app=app))
        app=self.create()
        async with app.router.lifespan_context(app):
            self.assertEqual(self.good(await self.api(app=app))["models"]["voice"],TTS_VOICES["mai"][1])
            self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":10}])
            self.assertEqual(self.query("PRAGMA foreign_key_check"),[])
            self.assertEqual(self.query("PRAGMA quick_check"),[{"quick_check":"ok"}])
        self.assertEqual(self.calls,[KEY_A,KEY_A,KEY_A])

    @bounded_async
    async def test_key_check_exact_usage_and_redacted_provider_metadata(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            result=self.good(await self.api("/api/settings/check","POST",{}))
            self.assertEqual(result["key_usage_rub"],"12.345678901")
            self.assertTrue(result["checked_at"])
            self.assertEqual(self.query("SELECT key_usage_rub FROM settings"),[{"key_usage_rub":"12.345678901"}])
            self.assertEqual(self.query("SELECT count(*) AS n FROM usage_events"),[{"n":0}])
            self.assertEqual(self.good(await self.api())["key_usage_rub"],"12.345678901")
        self.assertEqual(self.calls,[KEY_A,KEY_A,KEY_A])
        events=[e for e in self.app.state.journal.read_events() if e["component"]=="provider"]
        self.assertEqual([e["step"] for e in events],["request","response"]*3)
        self.assertEqual(events[0]["operation_id"],events[1]["operation_id"])
        self.assertEqual(events[1]["response"]["metadata"]["usage_rub"],"12.345678901")
        self.assertEqual(events[1]["cost"]["cost_status"],"unknown")
        self.assert_no_secrets()

    @bounded_async
    async def test_provider_errors_not_retried_and_no_stale_success(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            self.good(await self.api("/api/settings/check","POST",{}))
            failures=[
                (HTTPError(KEY_URL,401,KEY_A,{},io.BytesIO(KEY_B.encode())),"INVALID_KEY"),
                (HTTPError(KEY_URL,403,KEY_A,{},io.BytesIO(KEY_B.encode())),"KEY_FORBIDDEN"),
                (HTTPError(KEY_URL,402,KEY_A,{},io.BytesIO(KEY_B.encode())),"INSUFFICIENT_FUNDS"),
                (HTTPError(KEY_URL,429,KEY_A,{},io.BytesIO(KEY_B.encode())),"RATE_LIMIT"),
                (URLError(KEY_A),"PROVIDER_NETWORK"),
                ({"usage":"invalid","echo":KEY_B},"PROVIDER_RESPONSE_INVALID"),
                ({"usage":Decimal("-1")},"PROVIDER_RESPONSE_INVALID"),
                ({"usage":Decimal("NaN")},"PROVIDER_RESPONSE_INVALID"),
            ]
            for payload,code in failures:
                self.provider_result=payload
                n=len(self.calls)
                self.bad(await self.api("/api/settings/check","POST",{}),502,code)
                self.assertEqual(len(self.calls),n+1)
                stale=self.good(await self.api())
                self.assertEqual(stale["key_usage_rub"],"12.345678901")
                self.assertTrue(stale["key_usage_stale"])
                self.assertTrue(stale["checked_at"])
                self.assertEqual(len(self.calls),n+2)
        self.assert_no_secrets()

    @bounded_async
    async def test_automatic_metadata_refresh_and_key_replacement(self):
        async with self.app.router.lifespan_context(self.app):
            saved=await self.save()
            self.assertEqual(saved["key_usage_rub"],"12.345678901")
            self.assertFalse(saved["key_usage_stale"])
            self.provider_result={"usage":Decimal("12.655678901")}
            opened=self.good(await self.api())
            self.assertEqual(opened["key_usage_rub"],"12.655678901")
            self.assertFalse(opened["key_usage_stale"])
            self.provider_result=URLError("synthetic outage")
            stale=self.good(await self.api())
            self.assertEqual(stale["key_usage_rub"],opened["key_usage_rub"])
            self.assertEqual(stale["checked_at"],opened["checked_at"])
            self.assertTrue(stale["key_usage_stale"])
            old_id=self.query("SELECT key_id FROM settings")[0]["key_id"]
            changed=await self.save(KEY_B)
            self.assertIsNone(changed["key_usage_rub"])
            self.assertIsNone(changed["checked_at"])
            self.assertTrue(changed["key_usage_stale"])
            service=self.app.state.settings_service
            n=len(self.calls)
            self.assertIsNone(service.refresh_usage(Operation.new(),old_id))
            self.assertEqual(len(self.calls),n)
            self.provider_result={"usage":Decimal("0.31")}
            restored=self.good(await self.api())
            self.assertEqual(restored["key_usage_rub"],"0.31")
            self.assertFalse(restored["key_usage_stale"])
            self.assertEqual(self.query("SELECT count(*) AS n FROM usage_events"),[{"n":0}])
        self.assertEqual(self.calls,[KEY_A,KEY_A,KEY_A,KEY_B,KEY_B])
        self.assert_no_secrets()

    @bounded_async
    async def test_exact_costs_unknown_reconcile_and_historical_key(self):
        async with self.app.router.lifespan_context(self.app):
            await self.save()
            service=self.app.state.settings_service
            identity=self.query("SELECT key_id FROM settings")[0]["key_id"]
            a,b,c=[Operation.new(call_id=x) for x in ("a","b","c")]
            actual=Cost("actual",Decimal("0.00123456789"),"provider")
            estimate=Cost("estimated",Decimal("0.002"),"tariff")
            unknown=Cost("unknown",None,"missing")
            def record(ctx,cost,status="ok"):
                return service.record_usage(ctx,key_id=identity,role="llm",model=LLM,cost=cost,status=status)
            self.assertTrue(record(a,actual))
            self.assertFalse(record(a,actual))
            self.assertTrue(record(b,estimate))
            self.assertTrue(record(c,unknown,"error"))
            with self.assertRaises(ValueError):
                record(a,estimate)
            costs=self.good(await self.api())["costs"]["llm"]
            self.assertEqual(costs["total_rub"],"0.00323456789")
            self.assertEqual(costs["unknown_count"],1)
            final=Cost("actual",Decimal("0.0045"),"provider")
            self.assertTrue(service.reconcile_usage(Operation.new(),"c",final))
            self.assertFalse(service.reconcile_usage(Operation.new(),"c",final))
            with self.assertRaises(ValueError):
                service.reconcile_usage(Operation.new(),"a",final)
            costs=self.good(await self.api())["costs"]["llm"]
            self.assertEqual(costs["total_rub"],"0.00773456789")
            self.assertEqual(costs["unknown_count"],0)
            self.assertEqual(costs["count"],3)
            await self.save(KEY_B)
            self.assertEqual(self.good(await self.api())["costs"]["llm"]["total_rub"],"0")
            self.good(await self.api("/api/settings/key","DELETE"))
            self.assertEqual(self.query("SELECT count(*) AS n FROM usage_events"),[{"n":3}])
            await self.save()
            self.assertEqual(self.good(await self.api())["costs"]["llm"]["total_rub"],"0.00773456789")
        app=self.create()
        async with app.router.lifespan_context(app):
            self.assertEqual(self.good(await self.api(app=app))["costs"]["llm"]["total_rub"],"0.00773456789")
        self.assertEqual(self.calls,[KEY_A,KEY_A,KEY_A,KEY_B,KEY_B,KEY_A,KEY_A,KEY_A])
        self.assert_no_secrets()

    @bounded_async
    async def test_no_new_model_or_public_mcp_routes(self):
        async with self.app.router.lifespan_context(self.app):
            for path in ("/api/chat","/api/stt","/api/tts","/mcp","/api/mcp","/api/usage"):
                status,_,_=await request(self.app,path)
                self.assertEqual(status,404)
        self.assertEqual(self.calls,[])


class MigrationTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg=Config(db_path=Path(tmp.name)/"data.sqlite3",log_path=Path(tmp.name)/"events.jsonl")
        self.db=Database(self.cfg,Journal(self.cfg))
        self.ctx=Operation.new()
        self.db.initialize(self.ctx)
        # Reconstruct a real v2 fixture, leaving original tables and data.
        with fixture_connection(self.cfg.db_path) as c:
            c.execute("DROP TABLE booking_proposals")
            c.execute("DROP TABLE dialog_turns")
            c.execute("DROP TABLE dialog_context")
            c.execute("DROP TABLE agent_prompt")
            c.execute("DROP TABLE usage_events")
            c.execute("DROP TABLE settings")
            c.execute("DROP TABLE IF EXISTS yandex_settings")
            c.execute("PRAGMA user_version=2")
            c.execute("INSERT INTO dialogs(id,title,created_at,updated_at) VALUES('d','demo','t','t')")
            c.execute("""INSERT INTO reservations(table_id,weekday,start_hour,end_hour,name,guests,status,origin,dialog_id,created_at,updated_at)
                      VALUES('table_4',0,18,20,'Учебный гость',2,'active','dialog','d','t','t')""")
        self.before=self.query("SELECT * FROM reservations ORDER BY id")

    def query(self,sql):
        with fixture_connection(self.cfg.db_path) as c:
            c.row_factory=sqlite3.Row
            return [dict(r) for r in c.execute(sql)]

    def test_v2_migration_preserves_existing_bookings_and_stable_instance(self):
        self.db.initialize(Operation.new())
        self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":10}])
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"),self.before)
        self.assertEqual(len(self.before),21)
        instance=self.query("SELECT instance_id FROM settings")
        self.db.initialize(Operation.new())
        self.assertEqual(self.query("SELECT instance_id FROM settings"),instance)
        self.assertEqual(self.query("PRAGMA integrity_check"),[{"integrity_check":"ok"}])
        self.assertEqual(self.query("PRAGMA foreign_key_check"),[])

    def test_failed_migration_rolls_back_without_reset(self):
        with fixture_connection(self.cfg.db_path) as c:
            c.execute("CREATE TABLE usage_events (bad TEXT)")
        with self.assertRaises(sqlite3.Error):
            self.db.initialize(Operation.new())
        self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":2}])
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"),self.before)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name='settings'"),[])


class TransportAndContractTests(unittest.TestCase):
    def test_fixture_connection_closes_on_success_and_exception(self):
        # Exercise the actual helper, keeping strong references so GC cannot
        # mask an accidentally unclosed SQLite handle. Test commit/rollback,
        # explicit closure on both paths and deletion of the owned file.
        with TemporaryDirectory() as root:
            path=Path(root)/"connection-lifetime.sqlite3"
            with fixture_connection(path) as first:
                first.execute("CREATE TABLE sample (n INTEGER NOT NULL)")
                first.execute("INSERT INTO sample VALUES (1)")
            with self.assertRaises(sqlite3.ProgrammingError):
                first.execute("SELECT 1")

            with self.assertRaisesRegex(RuntimeError,"fixture rollback"):
                with fixture_connection(path) as second:
                    second.execute("INSERT INTO sample VALUES (2)")
                    raise RuntimeError("fixture rollback")
            with self.assertRaises(sqlite3.ProgrammingError):
                second.execute("SELECT 1")

            with fixture_connection(path) as third:
                self.assertEqual(third.execute("SELECT n FROM sample").fetchall(),[(1,)])
            with self.assertRaises(sqlite3.ProgrammingError):
                third.execute("SELECT 1")
            path.unlink()
            self.assertFalse(path.exists())

    def test_transport_fixed_url_no_redirect_and_decimal_json(self):
        class Fixture:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,n):
                self.n=n
                return b'{"usage":0.00123456789}'
        fixture=Fixture()
        with patch("backend.polza.build_opener") as build:
            build.return_value.open.return_value=fixture
            data=key_transport(KEY_A)
            self.assertEqual(data["usage"],Decimal("0.00123456789"))
            self.assertIsInstance(build.call_args.args[0],NoRedirect)
            req=build.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,KEY_URL)
            self.assertEqual(req.get_method(),"GET")
            self.assertEqual(req.get_header("Authorization"),"Bearer "+KEY_A)
            self.assertEqual(build.return_value.open.call_args.kwargs["timeout"],8)
            self.assertEqual(fixture.n,MAX_RESPONSE+1)
            self.assertIsNone(NoRedirect().redirect_request(None,None,302,"redirect",{},"https://untrusted.invalid"))

    def test_run_contract_and_ui_control_ids(self):
        previous=json.loads((ROOT/".bridge/tasks/task-11/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-12/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":12,"branch":"bridge/task-12","worktree":"task-12"})
        correction=json.loads((ROOT/".bridge/tasks/task-13/run.json").read_text(encoding="utf-8"))
        self.assertEqual(correction,{**current,"task":13,"branch":"bridge/task-13","worktree":"task-13"})
        html=(ROOT/"index.html").read_text(encoding="utf-8")
        for value in ("save-key","delete-key","check-key","save-models","key-state","settings-status","key-usage"):
            self.assertIn('id="'+value+'"',html)


if __name__=="__main__":
    unittest.main()
