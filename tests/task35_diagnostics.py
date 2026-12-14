"""TESTER-only, local diagnostic checks. Not part of unittest discovery.

Run with the approved interpreter, -B and a fresh authorized short TEMP.
No real keys, external requests, or access to the owner's server.
"""
import base64
import errno
from contextlib import contextmanager
from decimal import Decimal
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

JOURNAL = "/api/settings/journal"
EXPORT = JOURNAL + "/export"
AUDIO = b"\x1a\x45\xdf\xa3" + b"fixture-audio-not-real-media"
FIXTURE_SECRET = "synthetic-only-task35"


def check(name, condition):
    if not condition:
        print("CHECK_FAILED " + name, file=sys.stderr, flush=True)
        raise AssertionError(name)
    print("PASS " + name, flush=True)


def safe_error(exc):
    return {"type": type(exc).__name__, "errno": getattr(exc, "errno", None),
            "winerror": getattr(exc, "winerror", None),
            "frames": [{"file": Path(f.filename).name, "function": f.name,
                        "line": f.lineno} for f in traceback.extract_tb(exc.__traceback__)]}


def assert_isolated(path):
    resolved = path.resolve()
    if resolved == ROOT or resolved.is_relative_to(ROOT):
        raise RuntimeError("Test path is inside worktree")


@contextmanager
def fresh(prefix):
    base = Path(tempfile.gettempdir()).resolve()
    assert_isolated(base)
    with tempfile.TemporaryDirectory(prefix=prefix, dir=base) as name:
        path = Path(name).resolve()
        assert_isolated(path)
        # Reproduce the nested directory creation/open/fsync used by probe tests.
        with tempfile.TemporaryDirectory(prefix="t-", dir=path) as nested:
            file = Path(nested) / "events.jsonl"
            with file.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write('{"fixture":true}\n')
                stream.flush()
                os.fsync(stream.fileno())
            check("filesystem_preflight", file.read_bytes() == b'{"fixture":true}\n')
            print("PATH_LENGTHS base=%d root=%d nested_file=%d" %
                  (len(str(base)), len(str(path)), len(str(file))), flush=True)
        yield path


def env_for(path):
    return {**os.environ, "TEMP": str(path), "TMP": str(path), "TMPDIR": str(path),
            "LESSON08_DB_PATH": str(path / "restaurant.sqlite3"),
            "LESSON08_LOG_PATH": str(path / "events.jsonl"),
            "PYTHONDONTWRITEBYTECODE": "1"}


def probe():
    with fresh("p35-") as root:
        os.environ.update(env_for(root))
        tempfile.tempdir = str(root)
        from backend.journal import Journal
        import run_suite
        original = Journal._fail

        def observed_failure(self, exc):
            # Preserve the exact existing failure behavior; no retry or repair.
            data = safe_error(exc)
            path = self.config.log_path
            data["path_length"] = len(str(path))
            try:
                data["parent_exists"] = path.parent.is_dir()
                data["inside_test_root"] = path.resolve().is_relative_to(root)
            except OSError:
                data["path_check_unavailable"] = True
            print("JOURNAL_FAILURE_CONTEXT " + json.dumps(data), file=sys.stderr, flush=True)
            return original(self, exc)

        sys.argv = ["run_suite.py", "--case", "test_llm_probe", "--timings", "--timeout", "120"]
        with patch.object(Journal, "_fail", observed_failure):
            return run_suite.main()


def free_port():
    for port in range(18768, 18779):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as exc:
                print("PORT_CHECK port=%d type=%s errno=%s winerror=%s" %
                      (port, type(exc).__name__, exc.errno, getattr(exc, "winerror", None)), flush=True)
                continue
            return port
    raise RuntimeError("No authorized free diagnostic port")


def server_diagnostics(log, proc):
    # Do not publish arbitrary child stdout/stderr, paths or environment values.
    raw = log.read_text(encoding="utf-8", errors="replace")
    markers = {x: x in raw for x in ("Started server process", "Waiting for application startup",
                                     "Application startup complete", "Uvicorn running on",
                                     "Application startup failed", "JOURNAL_UNAVAILABLE",
                                     "FileNotFoundError", "PermissionError", "OSError")}
    codes = re.findall(r'"reason_type"\s*:\s*"([A-Za-z][A-Za-z0-9_]{0,80})"', raw)
    frames = [{"file": Path(p.replace("\\", "/")).name, "line": int(line), "function": fn}
              for p, line, fn in re.findall(r'File "([^"\r\n]+)", line (\d+), in ([A-Za-z0-9_<>]+)', raw)
              if Path(p.replace("\\", "/")).suffix == ".py"]
    print("SERVER_CONTEXT " + json.dumps({"exit": proc.poll(), "markers": markers,
                                           "reason_types": codes, "frames": frames[-20:]}), flush=True)


def request(port, method, path, *, status=200, headers=None, value=None, body=None, label=None):
    if value is not None:
        body = json.dumps(value).encode("utf-8")
        headers = {"Content-Type": "application/json", **(headers or {})}
    # HTTPConnection addresses only our selected loopback port and uses no proxy.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        data = response.read(16 * 1024 * 1024 + 1)
        h = {k.lower(): v for k, v in response.getheaders()}
        if len(data) > 16 * 1024 * 1024:
            raise RuntimeError("Diagnostic response exceeded bound")
        if response.status != status:
            safe_label = label or (method + " " + path.split("?")[0])
            print("HTTP_STATUS_FAILED %s expected=%d actual=%d" % (safe_label, status, response.status), file=sys.stderr, flush=True)
            raise AssertionError(safe_label)
        check(label or (method + " " + path.split("?")[0]), True)
        return h, data
    finally:
        conn.close()


def payload(port, path, method="GET", **kwargs):
    h, raw = request(port, method, path, **kwargs)
    check("api_no_store", "no-store" in h.get("cache-control", ""))
    value = json.loads(raw)
    check("api_success", value["ok"] is True)
    return value["data"]


def observe_listener_release(port):
    """Distinguish a delayed release from an unverified connection failure.

    The caller has already confirmed its own child's exit. No HTTP request,
    no other process termination and no change to system network settings.
    A timeout or permission error is not proof of release.
    """
    deadline = time.monotonic() + 10
    refused = {errno.ECONNREFUSED, getattr(errno, "WSAECONNREFUSED", 10061)}
    consecutive = 0
    attempts = 0
    started = time.monotonic()
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(min(1.0, max(0.05, deadline - time.monotonic())))
            try:
                code = sock.connect_ex(("127.0.0.1", port))
            except OSError as exc:
                print("RELEASE_SOCKET_ERROR " + json.dumps(safe_error(exc)), flush=True)
                code = None
        attempts += 1
        print("RELEASE_OBSERVATION " + json.dumps({"attempt": attempts,
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                    "connect_ex": code}), flush=True)
        consecutive = consecutive + 1 if code in refused else 0
        if consecutive >= 2:
            check("owned_listener_released", True)
            return
        time.sleep(min(.25, max(0, deadline - time.monotonic())))
    check("owned_listener_released", False)


@contextmanager
def server(root, *, release_probe=True):
    port = free_port()
    log = root / "server-output.txt"
    print("SERVER_PORT=%d" % port, flush=True)
    with log.open("wb") as stream:
        proc = subprocess.Popen([sys.executable, "-B", "-m", "backend", "--port", str(port)],
                                cwd=ROOT, env=env_for(root), stdin=subprocess.DEVNULL,
                                stdout=stream, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 45
            marker = "Uvicorn running on http://127.0.0.1:%d" % port
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError("Own server exited before readiness")
                if marker in log.read_text(encoding="utf-8", errors="replace"):
                    break
                time.sleep(.2)
            else:
                raise TimeoutError("Own server startup marker not received")
            check("own_server_started", proc.poll() is None)
            h, body = request(port, "GET", "/api/health", label="own_server_health")
            d = json.loads(body)["data"]
            check("health_stage10", d["status"] == "ready" and d["stage"] == 10 and
                  d["external_calls"] is False and d["stt_api_available"] is True and d["tts_api_available"] is True)
            check("health_no_store", "no-store" in h.get("cache-control", ""))
            check("own_startup_audit", any(x.get("component") == "lifecycle" and x.get("step") == "startup"
                  for x in read_records((root / "events.jsonl").read_bytes())))
            yield port
        except Exception:
            server_diagnostics(log, proc)
            raise
        finally:
            # Only the Popen object created by this harness, never a process found by port/name.
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            check("owned_process_stopped", proc.poll() is not None)
            if release_probe:
                observe_listener_release(port)
            else:
                print("IMMEDIATE_RELEASE_NOT_RETESTED: historical task-36 FAIL remains open", flush=True)


def read_records(raw):
    return [json.loads(line) for line in raw.splitlines()]


def append_fixture(path, i):
    with path.open("ab") as stream:
        stream.write((json.dumps({"i": i, "text": "fixture Ж", "api_key": FIXTURE_SECRET},
                                 ensure_ascii=False) + "\n").encode("utf-8"))
        stream.flush()
        os.fsync(stream.fileno())


def journal_page(port, page=1, snapshot=None):
    query = "?page=%d" % page
    if snapshot is not None:
        query += "&snapshot=%d" % snapshot
    return payload(port, JOURNAL + query)


def journal_checks(port, path):
    before = path.read_bytes()
    first = journal_page(port)
    check("first_page_counts", first["page"] == 1 and first["total_events"] == len(read_records(before)) and
          first["total_pages"] >= 3 and first["snapshot"] == len(before))
    snap, pages = first["snapshot"], first["total_pages"]
    events = first["events"][:]
    for page in range(2, pages + 1):
        d = journal_page(port, page, snap)
        check("stable_numbered_page", d["page"] == page and d["snapshot"] == snap and
              d["total_pages"] == pages and d["total_events"] == first["total_events"] and
              0 < len(d["events"]) <= 20)
        events.extend(d["events"])
    check("all_pages_newest_first", len(events) == first["total_events"] and
          [x["i"] for x in events if "i" in x] == list(range(44, -1, -1)))
    check("direct_first_page", journal_page(port, 1, snap) == first)
    for query in ("?page=0", "?page=%d" % (pages + 1), "?snapshot=1", "?page=1&page=2"):
        request(port, "GET", JOURNAL + query, status=422, label="invalid_page")
    for route in (JOURNAL, EXPORT):
        request(port, "GET", route, status=403, headers={"Host": "evil.invalid"}, label="foreign_host")
        request(port, "GET", route, status=403, headers={"Origin": "https://evil.invalid"}, label="foreign_origin")
        request(port, "POST", route, status=405, label="read_only_method")
    request(port, "GET", EXPORT + "?path=private", status=422, label="export_rejects_query")
    check("navigation_no_recursive_audit", path.read_bytes() == before)
    # No other requests are outstanding. This file is exclusively synthetic.
    append_fixture(path, 45)
    after = path.read_bytes()
    check("old_snapshot_stable", journal_page(port, 1, snap) == first)
    new = journal_page(port)
    check("refresh_new_event", new["events"][0]["i"] == 45 and new["total_events"] == first["total_events"] + 1)
    h, raw = request(port, "GET", EXPORT, label="full_export")
    check("export_headers", h.get("content-disposition") == 'attachment; filename="events.jsonl"' and
          h.get("content-type", "").startswith("application/x-ndjson") and h.get("cache-control") == "no-store" and
          int(h["content-length"]) == len(raw))
    result = read_records(raw)
    check("export_full_chronology", result[:-1] == list(reversed(events)) and
          result[-1]["i"] == 45 and len(result) == new["total_events"])
    check("export_utf8_and_redaction", FIXTURE_SECRET.encode() not in raw and
          all(x["text"] == "fixture Ж" and x["api_key"] == "[REDACTED]" for x in result if "i" in x))
    check("export_no_mutation", path.read_bytes() == after)


def application_checks(port, root):
    d = payload(port, "/api/settings")
    check("defaults_absent_off", d["key_state"] == "absent" and d["models"]["tts"] == "off" and
          d["models"]["voice"] is None and all(x["voices_verified"] is False for x in d["catalog"]["tts"]))
    for name in ("index.html", "app.js", "styles.css"):
        h, raw = request(port, "GET", "/" + name, label="static_" + name)
        check("asset_exact_no_store", raw == (ROOT / name).read_bytes() and "no-store" in h.get("cache-control", ""))
    ident = payload(port, "/api/dialogs", "POST", value={})["id"]
    turn = {"dialog_id": ident, "turn_id": uuid4().hex}
    tts = "/api/dialogs/tts"
    _, raw = request(port, "POST", tts, value=turn, status=409)
    check("tts_no_fresh_grant", json.loads(raw)["error"]["code"] == "TTS_NOT_FRESH")
    request(port, "POST", tts, value={**turn, "text": "fixture"}, status=422)
    request(port, "POST", tts + "?extra=1", value=turn, status=422)
    for headers in ({"Host": "evil.invalid"}, {"Origin": "https://evil.invalid"}):
        request(port, "POST", tts, value=turn, status=403, headers=headers)
    stt = "/api/dialogs/stt?dialog_id=" + ident + "&fragment_id=" + uuid4().hex
    h = {"Content-Type": "audio/webm"}
    _, raw = request(port, "POST", stt, headers=h, body=AUDIO, status=409)
    check("stt_no_key", json.loads(raw)["error"]["code"] == "KEY_MISSING")
    request(port, "POST", stt, headers=h, body=b"", status=422)
    request(port, "POST", stt, headers=h, body=b"invalid audio", status=422)
    request(port, "POST", stt, headers={"Content-Type": "application/json"}, body=AUDIO, status=415)
    request(port, "POST", stt + "&extra=1", headers=h, body=AUDIO, status=422)
    for headers in ({"Host": "evil.invalid"}, {"Origin": "https://evil.invalid"}):
        request(port, "POST", stt, headers={**h, **headers}, body=AUDIO, status=403)
    d = payload(port, "/api/dialogs/get", "POST", value={"dialog_id": ident})
    check("no_paid_turns", d["turns"] == [] and Decimal(d["costs"]["total_rub"]) == 0 and d["costs"]["count"] == 0)
    for path in ("/logs/events.jsonl", "/data/restaurant.sqlite3", "/backend/main.py", "/.git/config",
                 "/.bridge/project_memory.md", "/docs/TZ.md", "/requirements.txt", "/openapi.json"):
        request(port, "GET", path, status=404, label="private_path")
    log = (root / "events.jsonl").read_bytes()
    records = read_records(log)
    matching = [e["request"]["body"] for e in records if e.get("component") == "http" and
                e.get("operation") == "/api/dialogs/stt" and e.get("step") == "request"]
    check("stt_metadata_only", matching and all(set(x) == {"omitted", "size_bytes", "mime"} and
          x["omitted"] == "audio_bytes" for x in matching) and
          any(x["size_bytes"] == len(AUDIO) and x["mime"] == "audio/webm" for x in matching))
    check("no_raw_audio_or_base64", AUDIO not in log and base64.b64encode(AUDIO) not in log and
          b"fixture-audio-not-real-media" not in log)
    check("no_audio_files", not any(p.suffix.lower() in {".mp3", ".wav", ".webm", ".ogg", ".mp4"}
                                    for p in root.rglob("*") if p.is_file()))
    check("no_model_requests", not any(e.get("component") in {"llm", "stt", "tts"} and e.get("step") == "request"
                                       for e in records))


def live():
    with fresh("h35-") as root:
        path = root / "events.jsonl"
        for i in range(45):
            append_fixture(path, i)
        with server(root) as port:
            journal_checks(port, path)
            application_checks(port, root)
    corrupt()
    print("LIVE_HTTP_ALL_PASS", flush=True)
    return 0


def corrupt():
    """Run the previously blocked case independently of the successful HTTP block."""
    with fresh("c36-") as root:
        with server(root) as port:
            path = root / "events.jsonl"
            with path.open("ab") as stream:
                stream.write(b"broken-json\n")
                stream.flush()
                os.fsync(stream.fileno())
            before = path.read_bytes()
            h, raw = request(port, "GET", EXPORT, status=503, label="corrupt_export_rejected")
            check("no_partial_attachment", "content-disposition" not in h and b"broken-json" not in raw and
                  json.loads(raw)["error"]["code"] == "JOURNAL_UNAVAILABLE")
            check("corrupt_source_preserved", path.read_bytes() == before)
            check("corrupt_export_no_store", h.get("cache-control") == "no-store")
    print("CORRUPT_HTTP_AND_RELEASE_PASS", flush=True)
    return 0


def clear_http():
    """Only the new task-37 HTTP route, using an owned isolated server."""
    with fresh("c38-") as root:
        path = root / "events.jsonl"
        db = root / "restaurant.sqlite3"
        # This is not a retry of the historical socket-connect release check.
        # The owned process must exit; TESTER separately records LISTENING state.
        with server(root, release_probe=False) as port:
            dialog = payload(port, "/api/dialogs", "POST", value={})
            check("created_isolated_dialog", bool(dialog.get("id")))
            for i in range(25):
                append_fixture(path, i)
            first = journal_page(port)
            before = path.read_bytes()
            db_before = db.read_bytes()
            origin = "http://127.0.0.1:%d" % port
            valid = {"Origin": origin, "X-Journal-Clear": "confirm"}
            clear = JOURNAL + "/clear"
            cases = (
                ("missing_origin", "POST", clear, {"X-Journal-Clear": "confirm"}, None, 403, "ORIGIN_REJECTED"),
                ("wrong_origin", "POST", clear, {**valid, "Origin": "https://invalid.example"}, None, 403, "ORIGIN_REJECTED"),
                ("wrong_host", "POST", clear, {**valid, "Host": "invalid.example"}, None, 403, "HOST_REJECTED"),
                ("missing_confirmation", "POST", clear, {"Origin": origin}, None, 422, "INVALID_INPUT"),
                ("wrong_method", "GET", clear, valid, None, 405, "METHOD_NOT_ALLOWED"),
                ("unexpected_query", "POST", clear + "?path=private", valid, None, 422, "INVALID_INPUT"),
                ("unexpected_body", "POST", clear, valid, b"{}", 422, "INVALID_INPUT"),
            )
            for label, method, route, headers, body, status, code in cases:
                h, raw = request(port, method, route, headers=headers, body=body,
                                 status=status, label="clear_reject_" + label)
                err = json.loads(raw)
                check("clear_reject_contract_" + label, h.get("cache-control") == "no-store"
                      and err["ok"] is False and err["error"]["code"] == code)
                check("clear_reject_preserves_files_" + label,
                      path.read_bytes() == before and db.read_bytes() == db_before)
            h, raw = request(port, "POST", clear, headers=valid, label="confirmed_clear_http")
            result = json.loads(raw)
            check("clear_response", h.get("cache-control") == "no-store" and
                  result["ok"] is True and result["data"] == {"cleared": True})
            records = read_records(path.read_bytes())
            check("clear_only_new_audit", len(records) == 1 and
                  records[0]["component"] == "journal" and records[0]["operation"] == "clear" and
                  records[0]["step"] == "cleared" and records[0]["response"]["previous_bytes"] == len(before))
            check("clear_preserves_db_bytes", db.read_bytes() == db_before)
            current = journal_page(port)
            check("fresh_snapshot", current["total_events"] == 1 and
                  current["snapshot"] > first["snapshot"] and current["events"][0]["step"] == "cleared")
            append_fixture(path, 99)
            after_append = path.read_bytes()
            h, raw = request(port, "GET", JOURNAL + "?page=1&snapshot=%d" % first["snapshot"],
                             status=422, label="old_snapshot_invalid_after_clear")
            check("old_snapshot_error", json.loads(raw)["error"]["code"] == "INVALID_CURSOR")
            h, raw = request(port, "GET", EXPORT, label="new_journal_export")
            exported = read_records(raw)
            check("new_export_headers", h.get("cache-control") == "no-store" and
                  h.get("content-disposition") == 'attachment; filename="events.jsonl"' and
                  int(h["content-length"]) == len(raw))
            check("new_export_exact_records", len(exported) == 2 and
                  exported[0]["step"] == "cleared" and exported[1]["i"] == 99 and
                  exported[1]["api_key"] == "[REDACTED]" and FIXTURE_SECRET.encode() not in raw)
            check("read_export_preserves_files", path.read_bytes() == after_append and db.read_bytes() == db_before)
            dialogs = payload(port, "/api/dialogs")
            check("dialog_survived_clear", any(d["id"] == dialog["id"] for d in dialogs))
            # Inspect only event types, never publish real journal lines.
            check("no_paid_requests", not any(e.get("component") in {"llm", "stt", "tts"} and
                  e.get("step") == "request" for e in read_records(before) + read_records(path.read_bytes())))
            print("CLEAR_HTTP_SCENARIOS_PASS", flush=True)
    print("CLEAR_HTTP_AND_OWN_PROCESS_STOP_PASS", flush=True)
    return 0


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2 or sys.argv[1] not in ("probe", "http", "corrupt", "clear"):
            raise ValueError("Choose probe, http, corrupt or clear")
        check("approved_python_version", sys.version_info[:3] == (3, 14, 10) and sys.prefix != sys.base_prefix and
              sys.dont_write_bytecode)
        check("required_isolation", all(os.environ.get(k) for k in ("LESSON08_DB_PATH", "LESSON08_LOG_PATH", "TEMP")))
        assert_isolated(Path(os.environ["LESSON08_DB_PATH"]))
        assert_isolated(Path(os.environ["LESSON08_LOG_PATH"]))
        raise SystemExit({"probe": probe, "http": live, "corrupt": corrupt, "clear": clear_http}[sys.argv[1]]())
    except Exception as exc:
        # Fixed test labels are safe; do not dump arbitrary exception messages.
        print("DIAGNOSTIC_FAILURE " + json.dumps(safe_error(exc)), file=sys.stderr, flush=True)
        if isinstance(exc, AssertionError) and str(exc).split(":")[0] in {
                "filesystem_preflight", "first_page_counts", "export_headers", "own_startup_audit"}:
            print("CHECK_FAILED " + str(exc).split(":")[0], file=sys.stderr, flush=True)
        raise SystemExit(1)
