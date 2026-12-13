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

    async def read(self, query=b"", headers=None, method="GET"):
        return await request(self.app, "/api/settings/journal", method,
                             headers=self.headers if headers is None else headers, query=query)

    def append(self, value):
        self.app.state.journal.write(level="INFO", component="fixture", operation="readback",
                                     step="event", context=Operation.new(), result="ok", request=value)

    @bounded_async
    async def test_empty_and_read_only_no_recursive_audit(self):
        status, headers, raw = await self.read()
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        self.assertEqual(json.loads(raw)["data"], {"events": [], "offset": 0, "next_offset": None})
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
        for i in range(21):
            self.append({"i": i, "text": "Столик"})
        before = self.cfg.log_path.read_bytes()
        status, _, raw = await self.read()
        self.assertEqual(status, 200)
        first = json.loads(raw)["data"]
        self.assertEqual([e["request"]["i"] for e in first["events"]], list(range(20)))
        status, _, raw = await self.read(f"offset={first['next_offset']}".encode())
        self.assertEqual(status, 200)
        second = json.loads(raw)["data"]
        self.assertEqual([e["request"]["i"] for e in second["events"]], [20])
        self.assertIsNone(second["next_offset"])
        for query in (b"offset=1", b"offset=-1", b"offset=99999999", b"path=private", b"offset=0&offset=0"):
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
        status, _, _ = await self.read(method="POST")
        self.assertEqual(status, 405)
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
