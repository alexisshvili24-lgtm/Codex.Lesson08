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


class Journal:
    def __init__(self, config: Config, known_secrets=()):
        self.config = config
        self.known_secrets = tuple(known_secrets)
        self.lock = threading.RLock()

    def _fail(self, exc):
        # Independent fallback: no recursion and no raw exception message.
        print(json.dumps({"level": "CRITICAL", "code": "JOURNAL_UNAVAILABLE",
                          "reason_type": type(exc).__name__}, ensure_ascii=False), file=sys.stderr, flush=True)
        return JournalUnavailable("Не удалось записать или прочитать диагностический журнал.")

    def write(self, *, level, component, operation, step, context: Operation,
              result, duration_ms=None, next_action=None, request=None,
              response=None, error=None, cost=None):
        try:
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
            line = json.dumps(redact(event, self.known_secrets), ensure_ascii=False,
                              allow_nan=False, separators=(",", ":")) + "\n"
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
