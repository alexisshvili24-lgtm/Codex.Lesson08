"""Memory-only Polza STT, with durable per-attempt accounting.

No local audio files, provider model fallback, or hidden retries. History
matching follows the previous Lesson07 implementation, but an uncorrelated
unique time-window match is explicitly estimated rather than confirmed.
"""
import asyncio
import base64
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import re
import time
from uuid import uuid4

import httpx

from .contracts import Cost
from .journal import JournalUnavailable, error_location, redact
from .llm_stream import LLMError, strict_json, safe_raw
from .polza import ProviderError, money
from . import yandex
from .settings import SettingsError, STT, YANDEX_STT

URL = "https://polza.ai/api/v1/audio/transcriptions"
HISTORY_URL = "https://polza.ai/api/v1/history/generations"
MAX_AUDIO = 8 * 1024 * 1024
MAX_REPLY = 512 * 1024
MEDIA = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a",
         "audio/wav": "wav"}
HTTP_ERRORS = {401: ("STT_INVALID_KEY", "Polza отклонила API-ключ."),
               402: ("STT_FUNDS", "Недостаточно средств."),
               403: ("STT_FORBIDDEN", "Доступ к модели запрещён."),
               429: ("STT_RATE_LIMIT", "Превышен лимит запросов Polza.")}
# Do not put an unexpected binary/base64 response into the text journal.
ENCODED = re.compile(r"[A-Za-z0-9+/_=-]{96,}")


class STTError(ProviderError):
    def __init__(self, code, message, status=502, retryable=False):
        super().__init__(code, message, status)
        self.retryable = retryable


def validate_audio(media, audio):
    if media not in MEDIA:
        raise STTError("STT_MEDIA", "Формат записи не поддерживается.", 415)
    if not audio or len(audio) > MAX_AUDIO:
        raise STTError("STT_SIZE", "Запись пуста или превышает допустимый размер.", 422)
    # Container signature only; actual codec/contents are validated by Polza.
    valid = (audio.startswith(b"\x1a\x45\xdf\xa3") if media == "audio/webm"
             else audio.startswith(b"OggS") if media == "audio/ogg"
             else audio[4:8] == b"ftyp" if media == "audio/mp4"
             else audio[:4] == b"RIFF" and audio[8:12] == b"WAVE")
    if len(audio) < 16 or not valid:
        raise STTError("STT_AUDIO_INVALID", "Некорректный контейнер записи.", 422)


@asynccontextmanager
async def transport(method, url, key, **kwargs):
    # URL is chosen only by this module; no redirects or implicit retry.
    async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=10),
                                 follow_redirects=False) as client:
        async with client.stream(method, url, headers={"Authorization": "Bearer " + key,
                                                       "Accept": "application/json"}, **kwargs) as response:
            yield response


async def bounded_body(response):
    body = bytearray()
    async for chunk in response.aiter_bytes():
        if len(body) + len(chunk) > MAX_REPLY:
            raise STTError("STT_RESPONSE_LIMIT", "Слишком большой ответ Polza.")
        body.extend(chunk)
    return bytes(body)


def parse_response(raw):
    try:
        return strict_json(raw)
    except LLMError:
        return None


def number_cost(value, source, status="actual"):
    try:
        money(value)
        return Cost(status, Decimal(value), source)
    except (ValueError, TypeError, ArithmeticError):
        return Cost("unknown", None, "polza_stt_cost_missing_or_invalid")


def history_cost(value, source, status):
    # Polza documents history items.cost as a decimal STRING in RUB.
    # The direct usage.cost_rub contract stays numeric-only. Never parse an
    # arbitrary provider string as a number or expose it in the journal.
    if isinstance(value,str):
        if len(value)>82 or re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",value) is None:
            return Cost("unknown",None,"polza_stt_history_cost_invalid")
        value=Decimal(value)
    cost=number_cost(value,source,status)
    if cost.cost_status=="unknown":
        return Cost("unknown",None,"polza_stt_history_cost_invalid")
    return cost


def direct_cost(parsed):
    usage = parsed.get("usage") if isinstance(parsed, dict) else None
    return number_cost(usage.get("cost_rub") if isinstance(usage, dict) else None,
                       "polza_usage.cost_rub")


def safe_response(raw, parsed, key, secrets):
    # Preserve original response text when safe, rather than silently
    # replacing it by a parsed object. Explicitly disclose omissions.
    try:
        body = raw.decode("utf-8")
    except UnicodeError:
        return {"omitted": "non_utf8_binary", "size_bytes": len(raw)}
    if any(ord(c) < 32 and c not in "\r\n\t" for c in body) or ENCODED.search(body):
        return {"omitted": "binary_or_encoded_content", "size_bytes": len(raw)}
    # Decimal serialization is not a privacy omission. Compare an equally
    # normalized tree, then keep the original spelling if no redaction occurred.
    normalized = json.loads(json.dumps(parsed, default=str, ensure_ascii=False)) if parsed is not None else None
    if normalized is not None and redact(normalized, (*secrets, key)) != normalized:
        return {"omitted": "credential_or_binary_fields", "size_bytes": len(raw),
                "safe_fields": redact(parsed, (*secrets, key))}
    return {"body": redact(safe_raw(body, key), secrets), "size_bytes": len(raw)}


def history_rows(parsed):
    if not isinstance(parsed, dict) or not isinstance(parsed.get("items"), list):
        raise ValueError("Invalid history")
    rows = parsed["items"]
    meta = parsed.get("meta")
    if (not isinstance(meta, dict) or type(meta.get("total")) is not int
            or not 0 <= meta["total"] == len(rows) <= 100):
        raise ValueError("Incomplete history")
    selected = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid history row")
        ident = row.get("id")
        if not isinstance(ident, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", ident) or ident in seen:
            raise ValueError("Invalid history identity")
        seen.add(ident)
        selected.append({k: row.get(k) for k in ("id", "model", "requestType", "createdAt", "status", "cost")})
    return selected


def match_history(before, after, model, started, finished, response_id, allow_estimate):
    if before is None or after is None:
        return None, False
    old_ids = {row["id"] for row in before}
    candidates = []
    for row in after:
        if row["id"] in old_ids or row["model"] != model or row["requestType"] not in ("stt","audio"):
            continue
        try:
            stamp = datetime.fromisoformat(row["createdAt"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                return None, False
        except (ValueError, TypeError, AttributeError):
            return None, False
        if started - timedelta(seconds=1) <= stamp <= finished + timedelta(seconds=1):
            candidates.append(row)
    if isinstance(response_id, str):
        exact = [r for r in candidates if r["id"] == response_id]
        if len(exact) == 1 and exact[0]["status"] == "completed":
            return exact[0], True
        # A supplied but unmatched provider ID is not a time-only match.
        return None, False
    if allow_estimate and len(candidates) == 1 and candidates[0]["status"] == "completed":
        return candidates[0], False
    return None, False


class PolzaSTT:
    def __init__(self, settings, store, lock, io=None):
        self.settings, self.store, self.lock = settings, store, lock
        self.journal = settings.db.journal
        self.io = transport if io is None else io

    def event(self, ctx, step, result, **kwargs):
        self.journal.write(level="ERROR" if result == "error" else "INFO",
                           component="stt", operation="polza.audio.transcriptions",
                           step=step, context=ctx, result=result, **kwargs)

    async def history(self, ctx, key, since, phase):
        start = time.monotonic()
        query = {"dateFrom": since.isoformat(), "limit": 100,
                 "sortBy": "createdAt", "sortOrder": "desc"}
        self.event(ctx, "history_request", "started",
                   request={"method": "GET", "url": HISTORY_URL, "params": query,
                            "phase": phase}, next_action="read_metadata")
        status = None
        try:
            async with asyncio.timeout(15):
                async with self.io("GET", HISTORY_URL, key, params=query) as response:
                    status = response.status_code
                    raw = await bounded_body(response)
            if status != 200:
                raise ValueError("History HTTP error")
            rows = history_rows(parse_response(raw))
            # The history may include unrelated generations: log only the
            # metadata needed for matching, not other prompts or audio.
            self.event(ctx, "history_response", "ok", duration_ms=round((time.monotonic()-start)*1000,3),
                       response={"phase": phase, "status": status, "count": len(rows),
                                 "omitted": "unrelated provider history content"},
                       next_action="match")
            return rows
        except JournalUnavailable:
            raise
        except (httpx.TransportError, TimeoutError, ValueError, STTError) as exc:
            self.event(ctx, "history_response", "error", duration_ms=round((time.monotonic()-start)*1000,3),
                       response={"phase": phase, "status": status},
                       error={"code": "STT_HISTORY_UNAVAILABLE", "source": "polza",
                              "last_step": "history", "location": error_location(exc)},
                       next_action="cost_unknown_if_needed")
            return None

    def exists(self, ctx, sql, args):
        with self.settings.db.connection(ctx) as conn:
            return bool(self.settings.db.execute(conn, ctx, sql, args))

    async def run(self, http_ctx, dialog_id, fragment_id, media, audio):
        validate_audio(media, audio)
        # Never retain an echoed copy of even a short audio fragment in a response.
        audio_text = base64.b64encode(audio).decode("ascii")
        forbidden = (*self.journal.known_secrets, audio_text, audio_text.rstrip("="))
        ctx = replace(http_ctx, operation_id=fragment_id, dialog_id=dialog_id)
        if self.lock.locked():
            raise STTError("STT_BUSY", "Дождитесь окончания другой модельной операции.", 409)
        async with self.lock:
            if not self.exists(ctx, "SELECT id FROM visible_dialogs WHERE id=?", (dialog_id,)):
                raise STTError("DIALOG_NOT_FOUND", "Диалог не найден.", 404)
            # Durable pending usage rows prevent a repeated HTTP fragment
            # from initiating another paid call, including after restart.
            if self.exists(ctx, "SELECT call_id FROM usage_events WHERE operation_id=? LIMIT 1", (fragment_id,)):
                raise STTError("STT_DUPLICATE", "Фрагмент уже обрабатывался. Не повторяйте его автоматически.", 409)
            identity, model = self.settings.stt_identity(ctx)
            if model == YANDEX_STT:
                if media != "audio/wav":
                    raise STTError("STT_MEDIA","Для Яндекса требуется запись WAV. Начните новый фрагмент.",415)
                try:
                    pcm=yandex.pcm_from_wav(audio)
                except ValueError:
                    raise STTError("STT_AUDIO_INVALID","Нужна одноканальная запись WAV до 30 секунд.",422) from None
                return await self.recognize_yandex(ctx,identity,model,pcm,forbidden)
            if model != STT:
                raise STTError("STT_MODEL", "Модель распознавания не поддерживается.", 422)
            self.event(ctx, "accepted", "ok",
                       request={"http_operation_id": http_ctx.operation_id, "model": model,
                                "mime": media, "size_bytes": len(audio), "omitted": "audio_bytes"},
                       next_action="transcribe")
            for attempt in (1, 2):
                call = replace(ctx, call_id=uuid4().hex, attempt=attempt)
                key = self.settings.stt_key(call, identity, model)
                since = datetime.now(timezone.utc) - timedelta(minutes=2)
                before = await self.history(call, key, since, "before")
                # Revalidate identity after metadata I/O before paid call.
                key = self.settings.stt_key(call, identity, model)
                self.event(call, "request", "started",
                           request={"method": "POST", "url": URL, "model": model,
                                    "response_format": "json", "mime": media,
                                    "size_bytes": len(audio), "omitted": "audio_bytes"},
                           next_action="send")
                self.settings.record_usage(call, key_id=identity, role="stt", model=model,
                                           cost=Cost("unknown", None, "attempt_started"), status="unknown")
                started = datetime.now(timezone.utc)
                clock = time.monotonic()
                status = None
                parsed = None
                problem = None
                transcript = None
                cost = Cost("unknown", None, "polza_stt_cost_missing_or_invalid")
                try:
                    async with asyncio.timeout(90):
                        async with self.io("POST", URL, key,
                                           files={"file": ("fragment." + MEDIA[media], audio, media)},
                                           data={"model": model, "response_format": "json"}) as response:
                            status = response.status_code
                            raw = await bounded_body(response)
                    parsed = parse_response(raw)
                    self.event(call, "raw_response", "ok",
                               response={"http_status": status, **safe_response(raw, parsed, key, forbidden)},
                               next_action="validate")
                    cost = direct_cost(parsed)
                    if status != 200:
                        code, message = HTTP_ERRORS.get(status, ("STT_HTTP_ERROR", "Polza вернула ошибку HTTP."))
                        raise STTError(code, message)
                    transcript = parsed.get("text") if isinstance(parsed, dict) else None
                    if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 4000:
                        raise STTError("STT_FORMAT", "Polza не вернула допустимый текст распознавания.")
                    if redact(safe_raw(transcript, key), forbidden) != transcript or ENCODED.search(transcript):
                        raise STTError("STT_SECRET_REFLECTION", "Получен недопустимый ответ распознавания.")
                    if cost.cost_status == "unknown" and before is not None:
                        finished = datetime.now(timezone.utc)
                        # No time-only attribution after a transport failure:
                        # a late first attempt could otherwise be counted twice.
                        after = await self.history(call, key, since, "after")
                        match, exact = match_history(before, after, model, started, finished,
                                                     parsed.get("id"), attempt == 1)
                        if match is not None:
                            source = "polza_history:" + hashlib.sha256(match["id"].encode()).hexdigest()
                            used = self.exists(call, "SELECT call_id FROM usage_events WHERE source=? LIMIT 1", (source,))
                            if not used:
                                cost = history_cost(match["cost"], source, "actual" if exact else "estimated")
                            self.event(call, "history_match", "ok",
                                       response={"generation_id": safe_raw(match["id"], key),
                                                 "exact_id": exact, "already_used": used,
                                                 "cost_field_kind": ("string" if isinstance(match["cost"],str) else
                                                                     "number" if type(match["cost"]) in (int,Decimal) else
                                                                     "missing_or_invalid"),
                                                 "cost_status": cost.cost_status},
                                       cost=cost, next_action="settle")
                except (httpx.TransportError, TimeoutError):
                    if status is not None and status != 200:
                        code, message = HTTP_ERRORS.get(status, ("STT_HTTP_ERROR", "Polza вернула ошибку HTTP."))
                        problem = STTError(code, message)
                    else:
                        problem = STTError("STT_TRANSPORT", "Транспортный сбой распознавания.", retryable=True)
                except STTError as exc:
                    problem = exc
                except JournalUnavailable:
                    # Durable pending row remains unknown; do not retry.
                    raise
                except asyncio.CancelledError:
                    self.settings.finish_attempt(call, cost, "unknown")
                    self.event(call, "response", "error", cost=cost,
                               error={"code": "STT_INTERRUPTED", "source": "transport", "last_step": "request"},
                               next_action="stop")
                    raise
                except Exception as exc:
                    problem = STTError("STT_INTERNAL", "Внутренняя ошибка распознавания.")
                    self.event(call, "diagnostic", "error",
                               error={"code": problem.code, "source": "stt", "location": error_location(exc)},
                               next_action="stop")
                self.settings.finish_attempt(call, cost, "error" if problem else "ok")
                self.event(call, "response", "error" if problem else "ok",
                           duration_ms=round((time.monotonic()-clock)*1000,3), cost=cost,
                           response={"http_status": status, "model": model,
                                     "provider_id": redact(safe_raw(parsed.get("id"), key), forbidden) if isinstance(parsed, dict) and isinstance(parsed.get("id"), str) and not ENCODED.search(parsed["id"]) else None,
                                     "text": transcript if not problem else None},
                           error={"code": problem.code, "source": "stt", "last_step": "validate"} if problem else None,
                           next_action="retry" if problem and problem.retryable and attempt == 1 else "stop" if problem else "complete")
                await asyncio.to_thread(self.settings.refresh_usage,call,identity)
                if problem:
                    if problem.retryable and attempt == 1:
                        continue
                    raise problem
                return {"dialog_id": dialog_id, "fragment_id": fragment_id, "text": transcript.strip(),
                        "cost": cost.to_json(), "dialog_cost": self.store.costs(ctx, dialog_id),
                        "totals": self.settings.totals(ctx, identity, "stt", model)}
        raise STTError("STT_INTERNAL", "Распознавание не завершено.")

    async def recognize_yandex(self,ctx,identity,model,pcm,forbidden):
        call=replace(ctx,call_id=uuid4().hex,attempt=1)
        key=self.settings.stt_key(call,identity,model)
        self.event(call,"request","started",request={"url":yandex.STT_URL,"size_bytes":len(pcm)})
        self.settings.record_usage(call,key_id=identity,role="stt",model=model,provider="yandex",
                                   cost=Cost("unknown",None,"attempt_started"),status="unknown")
        cost=Cost("unknown",None,"yandex_stt_unconfirmed")
        try:
            async with asyncio.timeout(90):
                async with yandex.request(yandex.speech_url(),key,content=pcm) as response:
                    if response.status_code!=200:
                        raise STTError("STT_YANDEX_HTTP",f"Яндекс отклонил распознавание (HTTP {response.status_code}).")
                    cost=yandex.stt_cost(pcm)
                    parsed=parse_response(await bounded_body(response))
            transcript=parsed.get("result") if isinstance(parsed,dict) else None
            if (not isinstance(transcript,str) or not transcript.strip() or len(transcript)>4000
                    or redact(transcript,(*forbidden,key))!=transcript or ENCODED.search(transcript)):
                raise STTError("STT_FORMAT","Яндекс не вернул допустимый текст распознавания.")
        except (httpx.TransportError,TimeoutError,STTError) as exc:
            self.settings.finish_attempt(call,cost,"error")
            self.event(call,"response","error",cost=cost,error={"code":getattr(exc,"code","STT_TRANSPORT")})
            if isinstance(exc,STTError):
                raise
            raise STTError("STT_TRANSPORT","Не удалось получить ответ от Яндекса.") from None
        self.settings.finish_attempt(call,cost,"ok")
        self.event(call,"response","ok",cost=cost)
        return {"dialog_id":ctx.dialog_id,"fragment_id":ctx.operation_id,"text":transcript.strip(),
                "cost":cost.to_json(),"dialog_cost":self.store.costs(ctx,ctx.dialog_id),
                "totals":self.settings.totals(ctx,identity,"stt",model)}
