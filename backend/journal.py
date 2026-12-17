"""Single-process append-only JSONL journal.

All callers supply JSON-compatible safe context. Known credentials are removed
before serialization. Binary data is represented by metadata only.
"""
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import traceback

from .config import APP_VERSION, Config
from .contracts import Operation

REDACTED = "[REDACTED]"
SECRET_KEYS = {"apikey", "xapikey", "authorization", "proxyauthorization", "cookie",
               "setcookie", "password", "passwd", "secret", "token", "accesstoken",
               "refreshtoken", "idtoken", "encryptionkey", "privatekey", "clientsecret",
               "credential", "credentials", "secretkey"}
BINARY_KEYS = {"audio", "audiobase64", "audiodata", "base64", "binary", "audiobytes"}
LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
CREDENTIAL_TEXT = re.compile(
    r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/\-=]+"
    r"|\b(?:api[_ -]?key|password|token|secret|encryption[_ -]?key)\s*[:=]\s*[^\s,;\"']+"
    r"|\bsk-[A-Za-z0-9_-]{8,}"
    r"|\bpza_[A-Za-z0-9._~+/\-=]{8,}"
    r"|-----BEGIN [^-]+PRIVATE KEY-----[\s\S]*?-----END [^-]+PRIVATE KEY-----"
)


def clean_key(key):
    return re.sub(r"[^a-z0-9]", "", key.lower())


def redact(value, known_secrets=()):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            safe_key = redact(str(key), known_secrets)
            name = clean_key(str(key))
            if name in SECRET_KEYS or name.endswith(("apikey", "password", "secret", "accesstoken", "refreshtoken", "encryptionkey", "privatekey")):
                result[safe_key] = REDACTED
            elif name in BINARY_KEYS:
                result[safe_key] = {"omitted": "binary_or_encoded_audio", "length": len(item) if isinstance(item, (str, bytes, bytearray)) else None}
            else:
                result[safe_key] = redact(item, known_secrets)
        return result
    if isinstance(value, (list, tuple)):
        return [redact(item, known_secrets) for item in value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"omitted": "binary", "size_bytes": len(value)}
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite Decimal")
        return format(value, "f")
    if isinstance(value, str):
        for secret in sorted((s for s in known_secrets if s), key=len, reverse=True):
            value = value.replace(secret, REDACTED)
        return CREDENTIAL_TEXT.sub(REDACTED, value)
    return value


def error_location(exc):
    # Do not log exception repr, source lines, local variables or absolute paths:
    # these can contain credentials. Retain class and safe stack coordinates.
    return {
        "type": type(exc).__name__,
        "frames": [{"file": Path(f.filename).name, "function": f.name, "line": f.lineno}
                   for f in traceback.extract_tb(exc.__traceback__)],
    }


class JournalUnavailable(RuntimeError):
    pass


class JournalCursorInvalid(ValueError):
    pass


class JournalBusy(RuntimeError):
    pass


class Journal:
    def __init__(self, config: Config, known_secrets=()):
        self.config = config
        self.known_secrets = tuple(known_secrets)
        self.lock = threading.RLock()
        self._snapshot_base = 0
        self._active_exports = 0

    def _fail(self, exc):
        # Independent fallback: no recursion and no raw exception message.
        print(json.dumps({"level": "CRITICAL", "code": "JOURNAL_UNAVAILABLE",
                          "reason_type": type(exc).__name__}, ensure_ascii=False), file=sys.stderr, flush=True)
        return JournalUnavailable("Не удалось записать или прочитать диагностический журнал.")

    def _encode(self, *, level, component, operation, step, context, result,
                duration_ms=None, next_action=None, request=None, response=None,
                error=None, cost=None):
        if level not in LEVELS:
            raise ValueError("Invalid journal level")
        event = {
            "schema_version": 1,
            "timestamp": datetime.now(self.config.zone).isoformat(timespec="milliseconds"),
            "version": APP_VERSION,
            "level": level, "component": component, "operation": operation,
            "step": step, **asdict(context), "duration_ms": duration_ms,
            "result": result, "next_action": next_action,
            "request": request, "response": response, "error": error,
            "cost": None if cost is None else cost.to_json(),
        }
        return json.dumps(redact(event, self.known_secrets), ensure_ascii=False,
                          allow_nan=False, separators=(",", ":")) + "\n"

    def clear(self, context):
        """Replace only the configured JSONL atomically, retaining one audit event."""
        temporary = None
        try:
            with self.lock:
                if self._active_exports:
                    raise JournalBusy("Выгрузка журнала ещё выполняется.")
                path = self.config.log_path
                db = self.config.db_path
                if path.is_symlink() or path.resolve() == db.resolve() or (
                        path.exists() and db.exists() and path.samefile(db)):
                    raise ValueError("Unsafe journal path")
                old_size = path.stat().st_size if path.exists() else 0
                next_base = self._snapshot_base + old_size + 1
                line = self._encode(level="INFO", component="journal", operation="clear",
                                    step="cleared", context=context, result="ok",
                                    response={"previous_bytes": old_size}, next_action="append")
                data = line.encode("utf-8")
                if next_base + len(data) > 2**53-1:
                    raise ValueError("Journal snapshot range exhausted")
                path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(mode="wb", prefix=".journal-clear-",
                                                 dir=path.parent, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)
                temporary = None
                self._snapshot_base = next_base
                return {"cleared": True}
        except JournalBusy:
            raise
        except Exception as exc:
            raise self._fail(exc) from None
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    self._fail(OSError("Temporary journal cleanup failed"))

    def write(self, *, level, component, operation, step, context: Operation,
              result, duration_ms=None, next_action=None, request=None,
              response=None, error=None, cost=None):
        try:
            line = self._encode(level=level, component=component, operation=operation, step=step,
                                context=context, result=result, duration_ms=duration_ms, next_action=next_action,
                                request=request, response=response, error=error, cost=cost)
            with self.lock:
                self.config.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.config.log_path.open("a", encoding="utf-8", newline="\n") as stream:
                    stream.write(line)
                    stream.flush()
                    os.fsync(stream.fileno())
        except Exception as exc:
            raise self._fail(exc) from None

    def read_events(self):
        # Internal diagnostic reader, not an exposed HTTP endpoint at stage 1.
        try:
            with self.lock:
                if not self.config.log_path.exists():
                    return []
                with self.config.log_path.open("r", encoding="utf-8") as stream:
                    return [json.loads(line) for line in stream if line.strip()]
        except Exception as exc:
            raise self._fail(exc) from None

    MAX_RECORD_BYTES = 4 * 1024 * 1024
    MAX_PAGE_BYTES = 4 * 1024 * 1024
    PAGE_EVENTS = 20

    def _decode_record(self, line, secrets):
        if len(line) > self.MAX_RECORD_BYTES or not line.endswith(b"\n"):
            raise ValueError("Incomplete or oversized journal record")
        item = json.loads(line.decode("utf-8"), parse_constant=lambda value: (
            _ for _ in ()).throw(ValueError("Nonfinite journal number")))
        if not isinstance(item, dict):
            raise ValueError("Invalid journal record")
        return redact(item, secrets)

    def _reverse_records(self, stream, end):
        """Read complete records backwards in bounded chunks, not the entire file."""
        if end == 0:
            return
        position, pending, trailing = end, b"", True
        while position:
            size = min(65536, position)
            position -= size
            stream.seek(position)
            chunk = stream.read(size)
            if len(chunk) != size:
                raise ValueError("Journal changed during read")
            parts = (chunk + pending).split(b"\n")
            pending = parts[0]
            for part in reversed(parts[1:]):
                if trailing:
                    if part:
                        raise ValueError("Incomplete journal record")
                    trailing = False
                    continue
                line = part + b"\n"
                if len(line) > self.MAX_RECORD_BYTES:
                    raise ValueError("Oversized journal record")
                yield line
            if len(pending) >= self.MAX_RECORD_BYTES:
                raise ValueError("Oversized journal record")
        if trailing:
            raise ValueError("Incomplete journal record")
        yield pending + b"\n"

    def read_page(self, page=1, snapshot=None):
        """Numbered newest-first pages on one append-only byte snapshot.

        Each page has at most 20 records and a bounded source byte budget.
        Count actual pages using the same grouping as the selected page.
        Memory is bounded independently of the size of the full journal.
        """
        try:
            with self.lock:
                try:
                    stream = self.config.log_path.open("rb")
                except FileNotFoundError:
                    if page != 1 or snapshot not in (None, self._snapshot_base):
                        raise JournalCursorInvalid("Invalid journal page or snapshot")
                    return {"events": [], "page": 1, "total_pages": 0,
                            "total_events": 0, "snapshot": self._snapshot_base}
                with stream:
                    size = os.fstat(stream.fileno()).st_size
                    end = size if snapshot is None else snapshot - self._snapshot_base
                    if page < 1 or end < 0 or end > size:
                        raise JournalCursorInvalid("Invalid journal page or snapshot")
                    if end:
                        stream.seek(end - 1)
                        if stream.read(1) != b"\n":
                            if snapshot is not None:
                                raise JournalCursorInvalid("Invalid journal snapshot")
                            raise ValueError("Incomplete journal record")
                    events = []
                    total, number, used, count = 0, 0, 0, 0
                    secrets = tuple(self.known_secrets)
                    for line in self._reverse_records(stream, end):
                        if not number or count == self.PAGE_EVENTS or used + len(line) > self.MAX_PAGE_BYTES:
                            number += 1
                            used, count = 0, 0
                        count += 1
                        used += len(line)
                        total += 1
                        if number == page:
                            events.append(self._decode_record(line, secrets))
                    if page > max(1, number):
                        raise JournalCursorInvalid("Invalid journal page")
                    return {"events": events, "page": page, "total_pages": number,
                            "total_events": total, "snapshot": self._snapshot_base + end}
        except JournalCursorInvalid:
            raise
        except Exception as exc:
            raise self._fail(exc) from None

    def _export_lines(self, stream, end, secrets):
        while stream.tell() < end:
            line = stream.readline(min(self.MAX_RECORD_BYTES + 1, end - stream.tell()))
            item = self._decode_record(line, secrets)
            yield (json.dumps(item, ensure_ascii=False, allow_nan=False,
                              separators=(",", ":")) + "\n").encode("utf-8")

    def prepare_export(self):
        """Validate a full chronological snapshot before starting an attachment.

        The original file is not sent verbatim: apply the same defensive
        redaction as the viewer. No new journal or temporary export file.
        The writer lock is not held while the client receives the download.
        The known Content-Length prevents an interrupted export looking complete.
        """
        stream = None
        try:
            with self.lock:
                try:
                    stream = self.config.log_path.open("rb")
                except FileNotFoundError:
                    return iter(()), 0, lambda: None
                end = os.fstat(stream.fileno()).st_size
                secrets = tuple(self.known_secrets)
                length = sum(len(line) for line in self._export_lines(stream, end, secrets))
                stream.seek(0)
                self._active_exports += 1

            def close():
                with self.lock:
                    if not stream.closed:
                        try:
                            stream.close()
                        finally:
                            self._active_exports -= 1

            def body():
                try:
                    yield from self._export_lines(stream, end, secrets)
                except Exception as exc:
                    raise self._fail(exc) from None
                finally:
                    close()
            return body(), length, close
        except Exception as exc:
            if stream is not None:
                stream.close()
            raise self._fail(exc) from None
