"""Internal memory-only speech adapter for Polza."""
import asyncio
import base64
import binascii
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
import time
from uuid import uuid4
from urllib.parse import urlencode

import httpx

from .contracts import Cost
from .journal import JournalUnavailable, error_location, redact
from .llm_stream import LLMError, strict_json, safe_raw
from .polza import ProviderError, money
from . import yandex
from .settings import TTS, YANDEX_TTS, YANDEX_VOICES
from .schema import TTS_VOICES

URL = "https://polza.ai/api/v1/audio/speech"
MAX_AUDIO = 8 * 1024 * 1024
MAX_REPLY = 12 * 1024 * 1024
MAX_TEXT = 5000
DEADLINE = 90

CANDIDATE_VOICES = {**{k:v for k,v in TTS_VOICES.items() if k != "off"}, "yandex":YANDEX_VOICES}
MEDIA = frozenset({"audio/mpeg", "audio/wav"})
HTTP_ERRORS = {
    400: ("TTS_BAD_REQUEST", "Polza отклонила параметры синтеза."),
    401: ("TTS_INVALID_KEY", "Polza отклонила API-ключ."),
    402: ("TTS_FUNDS", "Недостаточно средств."),
    403: ("TTS_FORBIDDEN", "Доступ к модели запрещён."),
    404: ("TTS_MODEL_UNAVAILABLE", "Модель синтеза недоступна."),
    429: ("TTS_RATE_LIMIT", "Превышен лимит запросов Polza."),
}


class TTSError(ProviderError):
    def __init__(self, code, message, status=502, retryable=False):
        super().__init__(code, message, status)
        self.retryable = retryable


@dataclass(frozen=True)
class SpeechResult:
    model: str
    voice: str
    mime: str
    audio: bytes = field(repr=False)
    cost: Cost
    dialog_cost: dict


def payload_for(selection, voice, text):
    if selection not in CANDIDATE_VOICES or voice not in CANDIDATE_VOICES[selection]:
        raise TTSError("TTS_VOICE", "Голос не входит в список кандидатов выбранной модели.", 422)
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise TTSError("TTS_TEXT", "Текст для озвучивания пуст или слишком длинный.", 422)
    # No extra speed/instructions/SSML fields borrowed from another model.
    return {"model": YANDEX_TTS if selection=="yandex" else TTS[selection], "voice": voice, "input": text, "response_format": "mp3"}


@asynccontextmanager
async def transport(key, payload):
    async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=10),
                                 follow_redirects=False) as client:
        async with client.stream("POST", URL, json=payload,
                                 headers={"Authorization": "Bearer " + key,
                                          "Accept": "application/json, audio/mpeg, audio/wav"}) as response:
            yield response


async def bounded_body(response):
    body = bytearray()
    async for chunk in response.aiter_bytes():
        if len(body) + len(chunk) > MAX_REPLY:
            raise TTSError("TTS_RESPONSE_LIMIT", "Ответ синтеза превышает допустимый размер.")
        body.extend(chunk)
    return bytes(body)


def parse_json(raw):
    try:
        value = strict_json(raw)
        return value if isinstance(value, dict) else None
    except LLMError:
        return None


def cost_from_usage(parsed):
    usage = parsed.get("usage") if isinstance(parsed, dict) else None
    if not isinstance(usage, dict):
        return Cost("unknown", None, "polza_tts_usage_missing")
    quantity = unit = None
    for name in ("characters", "total_tokens"):
        number = usage.get(name)
        if type(number) is int and 0 <= number <= 10**12:
            quantity = Decimal(number)
            unit = "characters" if name == "characters" else "tokens"
            break
    try:
        amount = usage.get("cost_rub")
        money(amount)
        return Cost("actual", Decimal(amount), "polza_usage.cost_rub", quantity, unit)
    except (ValueError, TypeError, ArithmeticError):
        return Cost("unknown", None, "polza_tts_usage_invalid_or_missing", quantity, unit)


def checked_audio(data, mime):
    if mime not in MEDIA or not 16 <= len(data) <= MAX_AUDIO:
        raise TTSError("TTS_AUDIO", "Неподдерживаемый формат или размер аудио.")
    if mime == "audio/wav":
        valid = data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    else:
        valid = data.startswith(b"ID3") or (data[0] == 255 and data[1] & 224 == 224)
    if not valid:
        raise TTSError("TTS_AUDIO", "Некорректная сигнатура аудио.")
    # This is a bounded container check, not a playback/codec test.
    return data


def decode_speech(raw, media, parsed, model):
    if media in MEDIA:
        # Catalog examples also describe binary downloads. No usage can be
        # inferred from an audio-only response; actual model is not echoed.
        return checked_audio(raw, media), media
    if media != "application/json" or not isinstance(parsed, dict):
        raise TTSError("TTS_FORMAT", "Polza не вернула допустимый ответ синтеза.")
    if parsed.get("model") != model:
        raise TTSError("TTS_MODEL_MISMATCH", "Ответ относится к другой или неподтверждённой модели.")
    encoded = parsed.get("audio")
    mime = parsed.get("contentType")
    if (not isinstance(encoded, str) or not encoded
            or len(encoded) > ((MAX_AUDIO + 2) // 3) * 4
            or not isinstance(mime, str) or mime not in MEDIA):
        raise TTSError("TTS_AUDIO", "Некорректное аудио в ответе синтеза.")
    try:
        audio = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise TTSError("TTS_AUDIO", "Некорректная кодировка аудио.") from None
    return checked_audio(audio, mime), mime


def response_metadata(raw, media, parsed, model):
    # Never write an arbitrary body, even on failure: it may be audio under
    # an unexpected key, truncated JSON, or reflected credentials. Keep
    # only type-checked metadata and disclose the omission explicitly.
    result = {"size_bytes": len(raw), "media_type": media if media in MEDIA or media == "application/json" else "unsupported",
              "omitted": "body_may_contain_audio_or_credentials"}
    if isinstance(parsed, dict):
        result["model_matches"] = parsed.get("model") == model
        if isinstance(parsed.get("audio"), str):
            result["encoded_length"] = len(parsed["audio"])
        mime = parsed.get("contentType")
        if isinstance(mime, str) and mime in MEDIA:
            result["audio_type"] = mime
        duration = parsed.get("duration")
        try:
            money(duration)
            result["duration_seconds"] = Decimal(duration)
        except (ValueError, TypeError, ArithmeticError):
            pass
    return result


class PolzaTTS:
    def __init__(self, settings, store, lock, io=None):
        self.settings, self.store, self.lock = settings, store, lock
        self.journal = settings.db.journal
        self.io = transport if io is None else io

    def event(self, ctx, step, result, **kwargs):
        self.journal.write(level="ERROR" if result == "error" else "INFO",
                           component="tts", operation="polza.audio.speech",
                           step=step, context=ctx, result=result, **kwargs)

    def already_attempted(self, ctx):
        with self.settings.db.connection(ctx) as conn:
            return bool(self.settings.db.execute(conn, ctx,
                "SELECT call_id FROM usage_events WHERE operation_id=? AND role='tts' LIMIT 1",
                (ctx.operation_id,)))

    async def run(self, ctx, voice, expected=None):
        """For the fresh completed turn only; not a history playback API.

        The trusted orchestrator will call this once after committing and
        before the client displays reply_text. Use turn_id as stable TTS operation identity;
        other roles have separate rows. A retry is internal to this call.
        """
        if self.lock.locked():
            raise TTSError("TTS_BUSY", "Дождитесь окончания другой модельной операции.", 409)
        async with self.lock:
            identity, selection, configured_voice = self.settings.tts_assignment(ctx)
            if expected is not None and (identity, selection, configured_voice) != expected:
                raise TTSError("TTS_ASSIGNMENT_CHANGED", "Настройки озвучивания изменились.", 409)
            if selection == "off":
                self.event(ctx, "disabled", "ok", next_action="skip")
                return None
            if not ctx.dialog_id or not ctx.turn_id:
                raise TTSError("TTS_TURN", "Не определена завершённая реплика.", 422)
            ctx = replace(ctx, operation_id=ctx.turn_id)
            dialog = self.store.get(ctx, ctx.dialog_id)
            turns = dialog["turns"]
            if not turns or turns[-1]["turn_id"] != ctx.turn_id or turns[-1]["state"] != "completed":
                raise TTSError("TTS_TURN", "Синтез доступен только для текущей завершённой реплики.", 409)
            if self.already_attempted(ctx):
                raise TTSError("TTS_REPLAY", "Озвучивание этой реплики уже выполнялось; автоматического повтора нет.", 409)
            payload = payload_for(selection, voice, turns[-1]["reply_text"])
            model = payload["model"]
            is_yandex=selection=="yandex"
            endpoint=yandex.TTS_URL if is_yandex else URL
            form={"text":payload["input"],"lang":"ru-RU","voice":voice,"format":"mp3"}
            if is_yandex and len(urlencode(form))>15000:
                raise TTSError("TTS_TEXT","Ответ превышает лимит синтеза Яндекса.",422)
            for attempt in ((1,) if is_yandex else (1,2)):
                call = replace(ctx, call_id=uuid4().hex, attempt=attempt)
                key = self.settings.tts_key(call, identity, selection, voice if expected is not None else None)
                if redact(safe_raw(payload["input"], key), self.journal.known_secrets) != payload["input"]:
                    raise TTSError("TTS_SECRET_IN_TEXT", "Ответ содержит недопустимые секретные данные.", 422)
                self.event(call, "request", "started",
                           request={"method": "POST", "url": endpoint, "payload": payload,
                                    "authorization": "[REDACTED]"}, next_action="send")
                self.settings.record_usage(call, key_id=identity, role="tts", model=model,
                                           cost=Cost("unknown", None, "attempt_started"), status="unknown",
                                           provider="yandex" if is_yandex else "polza")
                cost = Cost("unknown", None, "polza_tts_usage_missing")
                status = None
                problem = None
                audio = None
                mime = None
                started = time.monotonic()
                try:
                    async with asyncio.timeout(DEADLINE):
                        stream=(yandex.request(endpoint,key,data=form) if is_yandex else self.io(key,payload))
                        async with stream as response:
                            status = response.status_code
                            media = response.headers.get("content-type", "").split(";",1)[0].strip().lower()
                            self.event(call, "http_headers", "ok",
                                       response={"status": status, "media_type": media if media in MEDIA or media == "application/json" else "unsupported"},
                                       next_action="read")
                            raw = await bounded_body(response)
                    parsed = parse_json(raw) if media == "application/json" else None
                    if is_yandex:
                        if status != 200:
                            raise TTSError("TTS_YANDEX_HTTP",f"Яндекс отклонил синтез (HTTP {status}).")
                        cost=yandex.tts_cost(payload["input"])
                        # SpeechKit sends binary audio. Validate the requested MP3 format.
                        media="audio/mpeg"
                    else:
                        cost = cost_from_usage(parsed)
                    self.event(call, "raw_response", "ok",
                               response={"http_status": status, **response_metadata(raw, media, parsed, model)},
                               cost=cost, next_action="validate")
                    if status != 200:
                        code, message = HTTP_ERRORS.get(status, ("TTS_HTTP_ERROR", "Polza вернула ошибку синтеза."))
                        raise TTSError(code, message)
                    audio, mime = decode_speech(raw, media, parsed, model)
                    if any(s.encode("utf-8") in audio for s in (key, *self.journal.known_secrets) if s):
                        raise TTSError("TTS_SECRET_REFLECTION", "Получен недопустимый ответ синтеза.")
                except (httpx.TransportError, TimeoutError):
                    if status is not None and status != 200:
                        code, message = HTTP_ERRORS.get(status, ("TTS_HTTP_ERROR", "Polza вернула ошибку синтеза."))
                        problem = TTSError(code, message)
                    else:
                        problem = TTSError("TTS_TRANSPORT", "Транспортный сбой синтеза.", retryable=True)
                except TTSError as exc:
                    problem = exc
                except JournalUnavailable:
                    # Do not retry if mandatory auditing failed. The pending
                    # durable row remains unknown if settlement did not occur.
                    raise
                except asyncio.CancelledError:
                    self.settings.finish_attempt(call, cost, "unknown")
                    self.event(call, "response", "error", cost=cost,
                               error={"code":"TTS_INTERRUPTED","source":"transport","last_step":"request"},
                               next_action="stop")
                    raise
                except Exception as exc:
                    problem = TTSError("TTS_INTERNAL", "Внутренняя ошибка синтеза.")
                    self.event(call, "diagnostic", "error",
                               error={"code":problem.code,"source":"tts","location":error_location(exc)},
                               next_action="stop")
                self.settings.finish_attempt(call, cost, "error" if problem else "ok")
                self.event(call, "response", "error" if problem else "ok",
                           duration_ms=round((time.monotonic()-started)*1000,3), cost=cost,
                           response={"http_status":status,"requested_model":model,
                                     "audio_size":len(audio) if audio is not None and not problem else None,
                                     "audio_type":mime if not problem else None,
                                     "omitted":"audio_bytes"},
                           error={"code":problem.code,"source":"tts","last_step":"request_or_validate"} if problem else None,
                           next_action="retry" if problem and problem.retryable and attempt==1 else "stop" if problem else "complete")
                if not is_yandex:
                    await asyncio.to_thread(self.settings.refresh_usage,call,identity)
                if problem:
                    if problem.retryable and attempt==1 and not is_yandex:
                        continue
                    raise problem
                return SpeechResult(model, voice, mime, audio, cost, self.store.costs(ctx, ctx.dialog_id))
        raise TTSError("TTS_INTERNAL", "Синтез не завершён.")
