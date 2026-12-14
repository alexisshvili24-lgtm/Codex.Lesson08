"""Read-only, bounded journal viewer contract. TESTER only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from backend.config import Config
from backend.main import create_app
from backend.contracts import Operation
from test_backend import request, bounded_async


class JournalViewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = Config(log_path=Path(tmp.name)/"events.jsonl", db_path=Path(tmp.name)/"db.sqlite3")
        self.app = create_app(self.cfg, ("known-fixture-value",))
        self.headers = [(b"host", b"127.0.0.1:8768")]

    async def read(self, query=b"", headers=None, method="GET", export=False):
        return await request(self.app, "/api/settings/journal/export" if export else "/api/settings/journal", method,
                             headers=self.headers if headers is None else headers, query=query)

    def append(self, value):
        self.app.state.journal.write(level="INFO", component="fixture", operation="readback",
                                     step="event", context=Operation.new(), result="ok", request=value)

    @bounded_async
    async def test_empty_and_read_only_no_recursive_audit(self):
        status, headers, raw = await self.read()
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        self.assertEqual(json.loads(raw)["data"], {"events": [], "page": 1, "total_pages": 0, "total_events": 0, "snapshot": 0})
        self.assertFalse(self.cfg.log_path.exists())
        self.append({"text": "Привет\nмир", "api_key": "synthetic-only"})
        before = self.cfg.log_path.read_bytes()
        for _ in range(2):
            status, _, raw = await self.read()
            self.assertEqual(status, 200)
            event = json.loads(raw)["data"]["events"][0]
            self.assertEqual(event["request"]["text"], "Привет\nмир")
            self.assertEqual(event["request"]["api_key"], "[REDACTED]")
            self.assertNotIn(b"synthetic-only", raw)
        self.assertEqual(self.cfg.log_path.read_bytes(), before)

    @bounded_async
    async def test_pagination_utf8_and_invalid_cursor(self):
        for i in range(41):
            self.append({"i": i, "text": "Столик"})
        before = self.cfg.log_path.read_bytes()
        status, _, raw = await self.read()
        self.assertEqual(status, 200)
        first = json.loads(raw)["data"]
        self.assertEqual((first["page"], first["total_pages"], first["total_events"]), (1, 3, 41))
        self.assertEqual([e["request"]["i"] for e in first["events"]], list(range(40, 20, -1)))
        for number, expected in ((2, list(range(20, 0, -1))), (3, [0]), (1, list(range(40, 20, -1)))):
            status, _, raw = await self.read(f"page={number}&snapshot={first['snapshot']}".encode())
            self.assertEqual(status, 200)
            data = json.loads(raw)["data"]
            self.assertEqual([e["request"]["i"] for e in data["events"]], expected)
        for query in (b"page=0", b"page=-1", b"page=4", b"snapshot=1", b"snapshot=99999999",
                      b"path=private", b"page=1&page=1", b"snapshot=0&snapshot=0", b"offset=0"):
            status, _, raw = await self.read(query)
            self.assertEqual(status, 422)
            self.assertFalse(json.loads(raw)["ok"])
        self.assertEqual(self.cfg.log_path.read_bytes(), before)

    @bounded_async
    async def test_local_boundary_and_read_only(self):
        self.append({"text": "private fixture"})
        before = self.cfg.log_path.read_bytes()
        for headers in ([], [(b"host", b"evil.example")],
                        self.headers + [(b"origin", b"https://evil.example")]):
            status, h, raw = await self.read(headers=headers)
            self.assertEqual(status, 403)
            self.assertEqual(h[b"cache-control"], b"no-store")
            self.assertNotIn(b"private fixture", raw)
        for export in (False, True):
            for headers in ([], [(b"host", b"evil.example")],
                            self.headers + [(b"origin", b"https://evil.example")]):
                status, h, raw = await self.read(headers=headers, export=export)
                self.assertEqual(status, 403)
                self.assertEqual(h[b"cache-control"], b"no-store")
                self.assertNotIn(b"private fixture", raw)
            status, _, _ = await self.read(method="POST", export=export)
            self.assertEqual(status, 405)
        self.assertEqual((await self.read(query=b"path=private", export=True))[0], 422)
        self.assertEqual(self.cfg.log_path.read_bytes(), before)
        status, _, raw = await request(self.app, "/logs/events.jsonl")
        self.assertEqual(status, 404)
        self.assertNotIn(b"private fixture", raw)

    @bounded_async
    async def test_corruption_and_defensive_redaction(self):
        self.cfg.log_path.write_text('{"request":{"password":"synthetic-fixture","text":"known-fixture-value"}}\n', encoding="utf-8")
        status, _, raw = await self.read()
        self.assertEqual(status, 200)
        self.assertNotIn(b"synthetic-fixture", raw)
        self.assertNotIn(b"known-fixture-value", raw)
        with self.cfg.log_path.open("ab") as stream:
            stream.write(b"broken-json\n")
        before = self.cfg.log_path.read_bytes()
        status, headers, raw = await self.read()
        self.assertEqual(status, 503)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        self.assertEqual(json.loads(raw)["error"]["code"], "JOURNAL_UNAVAILABLE")
        self.assertNotIn(b"broken-json", raw)
        self.assertEqual(self.cfg.log_path.read_bytes(), before)

    @bounded_async
    async def test_snapshot_stays_stable_and_refresh_includes_appends(self):
        for i in range(21):
            self.append({"i": i})
        first = json.loads((await self.read())[2])["data"]
        self.append({"i": 21})
        second = json.loads((await self.read(f"page=2&snapshot={first['snapshot']}".encode()))[2])["data"]
        self.assertEqual(second["total_events"], 21)
        self.assertEqual([e["request"]["i"] for e in second["events"]], [0])
        fresh = json.loads((await self.read())[2])["data"]
        self.assertEqual(fresh["total_events"], 22)
        self.assertEqual(fresh["events"][0]["request"]["i"], 21)
        self.assertGreater(fresh["snapshot"], first["snapshot"])

    @bounded_async
    async def test_export_all_redacted_and_read_only(self):
        status, h, raw = await self.read(export=True)
        self.assertEqual((status, raw), (200, b""))
        self.assertEqual(h[b"content-length"], b"0")
        self.assertFalse(self.cfg.log_path.exists())
        records = [{"i": i, "text": "Привет\nмир", "api_key": "synthetic-only",
                    "echo": "known-fixture-value", "audio": "unsafe-audio"} for i in range(41)]
        self.cfg.log_path.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in records), encoding="utf-8")
        before = self.cfg.log_path.read_bytes()
        status, h, raw = await self.read(export=True)
        self.assertEqual(status, 200)
        self.assertEqual(h[b"cache-control"], b"no-store")
        self.assertTrue(h[b"content-type"].startswith(b"application/x-ndjson"))
        self.assertEqual(h[b"content-disposition"], b'attachment; filename="events.jsonl"')
        self.assertEqual(int(h[b"content-length"]), len(raw))
        result = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual([r["i"] for r in result], list(range(41)))
        self.assertEqual(result[-1]["text"], "Привет\nмир")
        self.assertEqual(result[0]["api_key"], "[REDACTED]")
        for secret in (b"synthetic-only", b"known-fixture-value", b"unsafe-audio"):
            self.assertNotIn(secret, raw)
        self.assertEqual(self.cfg.log_path.read_bytes(), before)
        with self.cfg.log_path.open("ab") as stream:
            stream.write(b"broken-json\n")
        status, h, raw = await self.read(export=True)
        self.assertEqual(status, 503)
        self.assertNotIn(b"content-disposition", h)
        self.assertNotIn(b"broken-json", raw)

    @bounded_async
    async def test_byte_bounded_pages_and_export_larger_than_one_page(self):
        records = [{"i": i, "text": "x"*900000+"Ж"} for i in range(5)]
        self.cfg.log_path.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in records), encoding="utf-8")
        before = self.cfg.log_path.read_bytes()
        first = json.loads((await self.read())[2])["data"]
        self.assertEqual((first["total_pages"], first["total_events"]), (2, 5))
        self.assertEqual([r["i"] for r in first["events"]], [4, 3, 2, 1])
        last = json.loads((await self.read(f"page=2&snapshot={first['snapshot']}".encode()))[2])["data"]
        self.assertEqual([r["i"] for r in last["events"]], [0])
        status, h, raw = await self.read(export=True)
        self.assertEqual(status, 200)
        self.assertGreater(len(raw), 4*1024*1024)
        self.assertEqual(int(h[b"content-length"]), len(raw))
        self.assertEqual([json.loads(line)["i"] for line in raw.splitlines()], list(range(5)))
        self.assertEqual(self.cfg.log_path.read_bytes(), before)


    @bounded_async
    async def test_confirmed_clear_restarts_journal_and_invalidates_old_snapshot(self):
        for i in range(25):
            self.append({"i":i})
        first=json.loads((await self.read())[2])["data"]
        before=self.cfg.log_path.read_bytes()
        path="/api/settings/journal/clear"
        valid=self.headers+[(b"origin",b"http://127.0.0.1:8768"),(b"x-journal-clear",b"confirm")]
        for headers,method,query,body,expected in (
                (self.headers,"POST",b"",b"",403),
                (valid[:-1],"POST",b"",b"",422),
                (self.headers+[(b"origin",b"https://evil.example"),(b"x-journal-clear",b"confirm")],"POST",b"",b"",403),
                (valid,"GET",b"",b"",405),
                (valid,"POST",b"path=private",b"",422),
                (valid,"POST",b"",b"{}",422)):
            status,h,_=await request(self.app,path,method,body,headers,query)
            self.assertEqual(status,expected)
            self.assertEqual(h[b"cache-control"],b"no-store")
            self.assertEqual(self.cfg.log_path.read_bytes(),before)
        status,h,raw=await request(self.app,path,"POST",headers=valid)
        self.assertEqual(status,200)
        self.assertEqual(h[b"cache-control"],b"no-store")
        self.assertEqual(json.loads(raw)["data"],{"cleared":True})
        data=json.loads((await self.read())[2])["data"]
        self.assertEqual(data["total_events"],1)
        self.assertEqual(data["events"][0]["step"],"cleared")
        self.assertEqual(data["events"][0]["response"]["previous_bytes"],len(before))
        self.assertGreater(data["snapshot"],first["snapshot"])
        for i in range(30):
            self.append({"new":i})
        self.assertEqual((await self.read(f"page=1&snapshot={first['snapshot']}".encode()))[0],422)
        _,_,raw=await self.read(export=True)
        records=[json.loads(line) for line in raw.splitlines()]
        self.assertEqual(len(records),31)
        self.assertEqual(records[0]["step"],"cleared")
        self.assertFalse(any("i" in (e.get("request") or {}) for e in records))

    @bounded_async
    async def test_clear_busy_and_failed_replace_preserve_original(self):
        from unittest.mock import patch
        self.append({"i":1})
        before=self.cfg.log_path.read_bytes()
        path="/api/settings/journal/clear"
        headers=self.headers+[(b"origin",b"http://127.0.0.1:8768"),(b"x-journal-clear",b"confirm")]
        journal=self.app.state.journal
        _,_,close=journal.prepare_export()
        try:
            self.assertEqual((await request(self.app,path,"POST",headers=headers))[0],409)
        finally:
            close()
        async with self.app.state.llm_probe.lock:
            self.assertEqual((await request(self.app,path,"POST",headers=headers))[0],409)
        with patch("backend.journal.os.replace",side_effect=PermissionError()):
            self.assertEqual((await request(self.app,path,"POST",headers=headers))[0],503)
        self.assertEqual(self.cfg.log_path.read_bytes(),before)
        self.assertFalse(list(self.cfg.log_path.parent.glob(".journal-clear-*")))
        with self.cfg.log_path.open("ab") as stream:
            stream.write(b"broken-json\n")
        self.assertEqual((await self.read(export=True))[0],503)
        self.assertEqual((await request(self.app,path,"POST",headers=headers))[0],200)
        self.assertEqual((await self.read(export=True))[0],200)
        self.assertEqual(journal.read_events()[0]["step"],"cleared")
