"""Isolated stage-1 tests (executed only by TESTER)."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
import io
from functools import wraps
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from backend.config import Config, ROOT
from backend.contracts import Cost, Operation
from backend.journal import Journal, JournalUnavailable
from backend.main import create_app


def bounded_async(test):
    """Run each async case with a normal loop, not unittest's debug runner."""
    @wraps(test)
    def run(self):
        async def execute():
            await asyncio.wait_for(test(self), timeout=30)
        asyncio.run(execute(), debug=False)
    return run


async def request(app, path, method="GET", body=b"", headers=(), query=b"", timeout=8):
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
             "http_version": "1.1", "method": method, "scheme": "http",
             "path": path, "raw_path": path.encode("ascii"), "query_string": query,
             "root_path": "", "headers": list(headers), "client": ("127.0.0.1", 1),
             "server": ("127.0.0.1", 8768), "state": {}}
    seen = False
    messages = []
    response_complete = asyncio.Event()

    async def receive():
        nonlocal seen
        if not seen:
            seen = True
            return {"type": "http.request", "body": body, "more_body": False}
        # A connected client waits for the response. Returning disconnect
        # immediately after the request is not a faithful HTTP transport.
        await response_complete.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)
        if message["type"] == "http.response.body" and not message.get("more_body", False):
            response_complete.set()

    try:
        await asyncio.wait_for(app(scope, receive, send), timeout=timeout)
    except TimeoutError as exc:
        phases = [message["type"] for message in messages]
        raise AssertionError(
            f"ASGI request timeout: {method} {path}; request_delivered={seen}; "
            f"response_messages={phases}; response_complete={response_complete.is_set()}"
        ) from exc
    starts = [m for m in messages if m["type"] == "http.response.start"]
    if len(starts) != 1 or not response_complete.is_set():
        raise AssertionError(f"Incomplete ASGI response for {method} {path}")
    return starts[0]["status"], dict(starts[0]["headers"]), b"".join(
        m.get("body", b"") for m in messages if m["type"] == "http.response.body")


class TransportTests(unittest.TestCase):
    @bounded_async
    async def test_disconnect_only_after_complete_response(self):
        async def fixture(scope, receive, send):
            self.assertEqual(await receive(), {"type": "http.request", "body": b"demo",
                                               "more_body": False})
            pending = asyncio.create_task(receive())
            try:
                await asyncio.sleep(0)
                self.assertFalse(pending.done())
                await send({"type": "http.response.start", "status": 200, "headers": []})
                await send({"type": "http.response.body", "body": b"part-", "more_body": True})
                await asyncio.sleep(0)
                self.assertFalse(pending.done())
                await send({"type": "http.response.body", "body": b"end", "more_body": False})
                self.assertEqual(await pending, {"type": "http.disconnect"})
            finally:
                if not pending.done():
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)

        status, _, body = await request(fixture, "/fixture", "POST", b"demo")
        self.assertEqual((status, body), (200, b"part-end"))

    @bounded_async
    async def test_incomplete_response_times_out_with_context(self):
        async def fixture(scope, receive, send):
            await receive()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await asyncio.Event().wait()

        with self.assertRaisesRegex(AssertionError, r"ASGI request timeout: GET /fixture"):
            await request(fixture, "/fixture", timeout=0.1)

class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = Config(log_path=Path(self.tmp.name) / "logs" / "events.jsonl")
        self.journal = Journal(self.cfg, ("known-test-value",))

    def event(self, context=None, **kwargs):
        self.journal.write(level="INFO", component="test", operation="test",
                           step="record", context=context or Operation.new(),
                           result="ok", **kwargs)

    def test_append_read_correlation_timezone(self):
        ctx = Operation.new(dialog_id="demo", turn_id="turn", call_id="call", attempt=1)
        self.event(ctx, request={"text": "Привет\nмир"})
        Journal(self.cfg).write(level="DEBUG", component="test", operation="test",
                                step="readback", context=ctx, result="ok")
        rows = self.journal.read_events()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["request"]["text"], "Привет\nмир")
        self.assertEqual(len(self.cfg.log_path.read_text(encoding="utf-8").splitlines()), 2)
        self.assertEqual(rows[0]["operation_id"], rows[1]["operation_id"])
        self.assertEqual(rows[0]["dialog_id"], "demo")
        self.assertEqual(rows[0]["attempt"], 1)
        self.assertTrue(rows[0]["timestamp"].endswith("+05:00"))

    def test_redact_and_binary(self):
        self.event(request={"nested": [{"API-Key": "private-key-example", "Authorization": "Bearer x"}],
                            "note": "known-test-value", "text": "Bearer synthetic-secret",
                            "raw": b"audio-binary", "audio_base64": "encoded-content",
                            "prompt_tokens": 17},
                   error={"symptom": "api_key=synthetic-key"})
        raw = self.cfg.log_path.read_text(encoding="utf-8")
        for s in ("private-key-example", "known-test-value", "synthetic-secret",
                  "audio-binary", "encoded-content", "synthetic-key"):
            self.assertNotIn(s, raw)
        row = self.journal.read_events()[0]
        self.assertEqual(row["request"]["prompt_tokens"], 17)
        self.assertEqual(row["request"]["raw"]["size_bytes"], 12)

    def test_concurrent_append(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda i: self.event(request={"i": i}), range(40)))
        rows = self.journal.read_events()
        self.assertEqual(sorted(r["request"]["i"] for r in rows), list(range(40)))
        self.assertEqual(len({r["operation_id"] for r in rows}), 40)

    def test_write_and_read_failure_visible(self):
        bad = Path(self.tmp.name) / "directory"
        bad.mkdir()
        journal = Journal(replace(self.cfg, log_path=bad))
        output = io.StringIO()
        with redirect_stderr(output):
            with self.assertRaises(JournalUnavailable):
                journal.write(level="ERROR", component="test", operation="write",
                              step="fail", context=Operation.new(), result="error")
            with self.assertRaises(JournalUnavailable):
                journal.read_events()
        self.assertIn("JOURNAL_UNAVAILABLE", output.getvalue())

    def test_cost_contract(self):
        value = Decimal("0.0001234567890123456789")
        c = Cost("actual", value, "provider", Decimal("3"), "tokens")
        self.event(cost=c)
        self.event(cost=Cost("unknown", None, "no_usage"))
        self.event(cost=Cost("actual", Decimal("0"), "confirmed_free"))
        rows = self.journal.read_events()
        self.assertEqual(rows[0]["cost"]["cost_rub"], str(value))
        self.assertEqual(rows[0]["cost"]["currency"], "RUB")
        self.assertIsNone(rows[1]["cost"]["cost_rub"])
        self.assertEqual(rows[2]["cost"]["cost_rub"], "0")
        for status, val in (("unknown", Decimal("0")), ("actual", None),
                            ("actual", 0.01), ("actual", Decimal("-1")),
                            ("estimated", Decimal("NaN"))):
            with self.assertRaises(ValueError):
                Cost(status, val, "test")


class APITests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = Config(log_path=Path(self.tmp.name) / "events.jsonl",
                          db_path=Path(self.tmp.name) / "restaurant.sqlite3")
        self.app = create_app(self.cfg, ("known-test-value",))

    @bounded_async
    async def test_framework_telemetry_disabled_without_bypassing_audit(self):
        # A configured global logger provider previously caused every HTTP
        # request to fail before the application middleware. The tripwires
        # must never be reached; the real application and journal still run.
        with patch("opentelemetry._logs.get_logger_provider",
                   side_effect=AssertionError("Unexpected native logger provider lookup")) as provider, \
             patch("opentelemetry._logs.get_logger",
                   side_effect=AssertionError("Unexpected native logger lookup")) as logger:
            app = create_app(self.cfg, ("known-test-value",))
            status, headers, raw = await request(
                app, "/api/health", query=b"api_key=synthetic-secret&tag=demo")
            self.assertEqual(status, 200)
            result = json.loads(raw)
            self.assertTrue(result["ok"])
            self.assertEqual(headers[b"x-operation-id"].decode(), result["operation_id"])
            status, _, raw = await request(app, "/api/not-found")
            self.assertEqual(status, 404)
            self.assertEqual(json.loads(raw)["error"]["code"], "NOT_FOUND")
            status, _, raw = await request(app, "/styles.css")
            self.assertEqual(status, 200)
            self.assertEqual(raw, (ROOT / "styles.css").read_bytes())
            provider.assert_not_called()
            logger.assert_not_called()
        rows = app.state.journal.read_events()
        self.assertEqual([row["step"] for row in rows],
                         ["request", "response", "request", "response"])
        self.assertEqual(rows[0]["operation_id"], result["operation_id"])
        self.assertEqual(rows[1]["operation_id"], result["operation_id"])
        self.assertEqual(rows[3]["response"]["status"], 404)
        self.assertEqual(rows[3]["error"]["code"], "NOT_FOUND")
        self.assertNotIn("synthetic-secret", self.cfg.log_path.read_text(encoding="utf-8"))

    @bounded_async
    async def test_health_and_json_audit(self):
        async with self.app.router.lifespan_context(self.app):
            status, hdr, raw = await request(self.app, "/api/health")
            self.assertEqual(status, 200)
            result = json.loads(raw)
            self.assertEqual(result["data"]["stage"], 10)
            self.assertTrue(result["data"]["tts_api_available"])
            self.assertEqual(hdr[b"x-operation-id"].decode(), result["operation_id"])
            status, _, raw = await request(self.app, "/api/diagnostics/check", "POST",
                                           '{"message":"Привет"}'.encode(), [(b"content-type", b"application/json")])
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["data"]["length"], 6)
        all_rows = self.app.state.journal.read_events()
        self.assertTrue(any(x["component"] == "sql" for x in all_rows))
        rows = [x for x in all_rows if x["component"] != "sql"]
        self.assertEqual([x["step"] for x in rows], ["startup", "request", "response", "request", "response", "shutdown"])
        self.assertEqual(rows[0]["operation_id"], rows[-1]["operation_id"])
        self.assertEqual(rows[1]["operation_id"], rows[2]["operation_id"])
        self.assertEqual(rows[3]["operation_id"], rows[4]["operation_id"])
        self.assertNotEqual(rows[1]["operation_id"], rows[3]["operation_id"])
        self.assertEqual(rows[3]["request"]["body"], {"message": "Привет"})
        self.assertEqual(rows[4]["response"]["body"], json.loads(raw))
        self.assertGreaterEqual(rows[4]["duration_ms"], 0)

    @bounded_async
    async def test_validation_and_error_envelopes(self):
        h = [(b"content-type", b"application/json")]
        cases = [
            ("/api/diagnostics/check", "POST", b"{bad", h, 400, "INVALID_JSON"),
            ("/api/diagnostics/check", "POST", b"x" * 65537, h, 413, "BODY_TOO_LARGE"),
            ("/api/diagnostics/check", "POST", b"abc", [], 415, "UNSUPPORTED_MEDIA"),
            ("/api/diagnostics/check", "POST", b'{"message":7}', h, 422, "INVALID_INPUT"),
            ("/api/diagnostics/check", "POST", b'{"message":"x","api_key":"known-test-value"}', h, 422, "INVALID_INPUT"),
            ("/api/health", "POST", b"", [], 405, "METHOD_NOT_ALLOWED"),
            ("/api/not-found", "GET", b"", [], 404, "NOT_FOUND"),
        ]
        for path, method, body, headers, expected, code in cases:
            with self.subTest(code=code):
                status, hdr, raw = await request(self.app, path, method, body, headers)
                data = json.loads(raw)
                self.assertEqual(status, expected)
                self.assertFalse(data["ok"])
                self.assertEqual(data["error"]["code"], code)
                self.assertEqual(hdr[b"x-operation-id"].decode(), data["operation_id"])
        rows = self.app.state.journal.read_events()
        self.assertEqual(len(rows), 14)
        self.assertEqual(rows[-1]["error"]["code"], "NOT_FOUND")
        self.assertNotIn("known-test-value", self.cfg.log_path.read_text(encoding="utf-8"))

    @bounded_async
    async def test_unexpected_error_is_safe(self):
        @self.app.get("/api/test-fault")
        async def fault():
            raise RuntimeError("known-test-value")
        status, _, raw = await request(self.app, "/api/test-fault")
        self.assertEqual(status, 500)
        self.assertEqual(json.loads(raw)["error"]["code"], "INTERNAL_ERROR")
        rows = self.app.state.journal.read_events()
        self.assertEqual(rows[-1]["error"]["location"]["type"], "RuntimeError")
        self.assertTrue(rows[-1]["error"]["location"]["frames"])
        self.assertNotIn("known-test-value", self.cfg.log_path.read_text(encoding="utf-8"))
        self.assertNotIn(b"known-test-value", raw)

    @bounded_async
    async def test_static_exclusion_and_no_repository_exposure(self):
        for path, name in (("/", "index.html"), ("/styles.css", "styles.css"), ("/app.js", "app.js")):
            status, headers, body = await request(self.app, path)
            self.assertEqual(status, 200)
            self.assertEqual(body, (ROOT / name).read_bytes())
            self.assertIn(b"no-store", headers[b"cache-control"])
        for path in ("/logs/events.jsonl", "/.git/config", "/docs/TZ.md", "/backend/main.py"):
            status, _, _ = await request(self.app, path)
            self.assertEqual(status, 404)
        self.assertEqual(self.app.state.journal.read_events(), [])

    @bounded_async
    async def test_fail_closed_and_startup_failure(self):
        directory = Path(self.tmp.name) / "not-a-file"
        directory.mkdir()
        app = create_app(replace(self.cfg, log_path=directory))
        called = []
        @app.get("/api/test-guard")
        async def guard():
            called.append(True)
            return {}
        with redirect_stderr(io.StringIO()) as stderr:
            status, _, raw = await request(app, "/api/test-guard")
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(raw)["error"]["code"], "JOURNAL_UNAVAILABLE")
            self.assertEqual(called, [])
            with self.assertRaises(JournalUnavailable):
                async with app.router.lifespan_context(app):
                    self.fail("Startup should fail")
        self.assertIn("JOURNAL_UNAVAILABLE", stderr.getvalue())

    @bounded_async
    async def test_response_log_failure_is_not_success(self):
        @self.app.get("/api/test-result-failure")
        async def fault():
            self.cfg.log_path.unlink()
            self.cfg.log_path.mkdir()
            return {"ok": True}
        with redirect_stderr(io.StringIO()) as stderr:
            status, _, raw = await request(self.app, "/api/test-result-failure")
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(raw)["error"]["code"], "JOURNAL_UNAVAILABLE")
        self.assertIn("JOURNAL_UNAVAILABLE", stderr.getvalue())

    @bounded_async
    async def test_credentials_in_query_and_headers(self):
        status, _, _ = await request(self.app, "/api/health",
                                      headers=[(b"authorization", b"Bearer header-secret")],
                                      query=b"api_key=query-secret&tag=demo")
        self.assertEqual(status, 200)
        raw = self.cfg.log_path.read_text(encoding="utf-8")
        self.assertNotIn("header-secret", raw)
        self.assertNotIn("query-secret", raw)
        self.assertIn("demo", raw)


class Task6Contract(unittest.TestCase):
    def test_run(self):
        data = json.loads((ROOT / ".bridge/tasks/task-6/run.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"schema_version":1,"task":6,"branch":"bridge/task-6","worktree":"task-6",
            "launch":{"type":"server","executable":"python","arguments":["-B","-m","backend"],
                      "working_directory":".","browser_url":"http://127.0.0.1:8768/",
                      "readiness_url":"http://127.0.0.1:8768/api/health"},
            "stop":{"method":"manual","reason":"Остановить собственный сервер Ctrl+C в его терминале."}})
        self.assertTrue((ROOT / "backend/__main__.py").is_file())


class Task7Contract(unittest.TestCase):
    def test_inherits_launch_and_stop(self):
        tasks = ROOT / ".bridge/tasks"
        previous = json.loads((tasks / "task-6/run.json").read_text(encoding="utf-8"))
        current = json.loads((tasks / "task-7/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current, {**previous, "task": 7, "branch": "bridge/task-7",
                                  "worktree": "task-7"})
        self.assertTrue((ROOT / "backend/__main__.py").is_file())


class Task8Contract(unittest.TestCase):
    def test_inherits_launch_and_stop(self):
        tasks = ROOT / ".bridge/tasks"
        previous = json.loads((tasks / "task-7/run.json").read_text(encoding="utf-8"))
        current = json.loads((tasks / "task-8/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current, {**previous, "task": 8, "branch": "bridge/task-8",
                                  "worktree": "task-8"})
        self.assertTrue((ROOT / "backend/__main__.py").is_file())


if __name__ == "__main__":
    unittest.main()
