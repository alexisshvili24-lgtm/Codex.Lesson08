"""Stage 4: private MCP, provider settings and audited HTTP."""
from contextlib import asynccontextmanager, aclosing
import json
import re
import sqlite3
import time
from urllib.parse import parse_qs
from typing import Literal

from fastapi import FastAPI, Query, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException
from starlette.background import BackgroundTask

from .config import APP_VERSION, Config
from .contracts import Operation
from .database import Database, DatabaseError
from .schedule import ScheduleInputError
from .restaurant_mcp import RestaurantMCP
from .journal import Journal, JournalUnavailable, JournalCursorInvalid, JournalBusy, error_location
from .settings import SettingsService, SettingsError, KeyInput, ModelInput, EmptyInput, ActiveProviderInput, YandexInput, LiveInput
from .secret_store import SecretUnavailable
from .polza import ProviderError
from .llm_probe import CompatibilityProbe, ProbeInput
from .dialog_agent import (
    DialogAgent, DialogInput, TurnInput, PromptInput, FIRST_INTEGRATION_CONTRACT,
    sequential_instructions, final_system_prompt,
)
from .realtime_restaurant import REALTIME_PROMPT, REALTIME_RULES, RealtimeRestaurant
from .realtime_session import speech_instructions
from .stt import PolzaSTT, STTError, MAX_AUDIO, MEDIA
from .tts import PolzaTTS, TTSError, CANDIDATE_VOICES, MEDIA as TTS_MEDIA
from . import yandex_live
from dataclasses import replace

ROUTES = {"/api/health", "/api/diagnostics/check", "/api/schedule", "/api/settings", "/api/settings/key", "/api/settings/models", "/api/settings/providers", "/api/settings/yandex", "/api/settings/check", "/api/settings/llm-probe", "/api/dialogs", "/api/dialogs/get", "/api/dialogs/rename", "/api/dialogs/delete", "/api/dialogs/turn", "/api/dialogs/turn/stop", "/api/dialogs/stt", "/api/dialogs/tts", "/api/prompt", "/api/prompt/editor"}


def failure(context, code, message, source="backend"):
    return {"ok": False, "operation_id": context.operation_id,
            "error": {"code": code, "message": message, "source": source}}


def success(context, data):
    return {"ok": True, "operation_id": context.operation_id, "data": data}


def duration(start):
    return round((time.monotonic() - start) * 1000, 3)


def json_body(body):
    if not body:
        return None
    try:
        # Keep JSON objects, not raw credentials or unsupported encodings.
        return json.loads(body, parse_constant=lambda value: (_ for _ in ()).throw(ValueError("nonfinite")))
    except (ValueError, UnicodeError, RecursionError):
        return {"omitted": "invalid_json", "size_bytes": len(body)}


class AuditAPI:
    """Bounded JSON and explicitly allowed, audited NDJSON stream."""
    def __init__(self, app, journal, config):
        self.app, self.journal, self.config = app, journal, config

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not (path == "/api" or path.startswith("/api/")):
            await self.app(scope, receive, send)
            return
        ctx = Operation.new()
        scope.setdefault("state", {})["operation"] = ctx
        # The journal's own read operation is deliberately excluded from
        # audit writes (TZ section 11). Do not log its response into itself.
        # Apply its separate local-only boundary even when the journal fails.
        if path in ("/api/settings/journal", "/api/settings/journal/export", "/api/settings/journal/clear"):
            clearing = path == "/api/settings/journal/clear"
            headers = dict(scope.get("headers", []))
            host = headers.get(b"host", b"")
            origin = headers.get(b"origin")
            expected = scope.get("scheme", "http").encode("ascii") + b"://" + host
            client = scope.get("client")
            async def no_store(msg):
                if msg["type"] == "http.response.start":
                    msg = {**msg, "headers": [*msg.get("headers", []),
                           (b"cache-control", b"no-store"),
                           (b"x-operation-id", ctx.operation_id.encode("ascii"))]}
                await send(msg)
            if (not re.fullmatch(rb"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host.lower())
                    or not client or client[0] not in ("127.0.0.1", "::1")):
                await JSONResponse(failure(ctx, "HOST_REJECTED", "Журнал доступен только локально."),
                                   status_code=403)(scope, receive, no_store)
            elif (clearing or origin is not None) and origin != expected:
                await JSONResponse(failure(ctx, "ORIGIN_REJECTED", "Запрос из другого источника отклонён."),
                                   status_code=403)(scope, receive, no_store)
            elif scope.get("method") != ("POST" if clearing else "GET"):
                await JSONResponse(failure(ctx, "METHOD_NOT_ALLOWED", "Метод операции журнала не поддерживается."),
                                   status_code=405)(scope, receive, no_store)
            else:
                await self.app(scope, receive, no_store)
            return
        start = time.monotonic()
        method = scope.get("method", "")
        # Only known routes are logged verbatim: unknown paths may contain secrets.
        route = path if path in ROUTES else "/api/<unrecognized>"
        headers = dict(scope.get("headers", []))
        media_type = headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower()
        audio_request = path == "/api/dialogs/stt" and method == "POST"
        body, size, problem = bytearray(), 0, None
        disconnected = False
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                disconnected = True
                break
            chunk = msg.get("body", b"")
            size += len(chunk)
            if size > (MAX_AUDIO if audio_request else self.config.max_json_bytes):
                problem = (413, "BODY_TOO_LARGE", "Слишком большой запрос.")
                break
            body.extend(chunk)
            if not msg.get("more_body", False):
                break
        if audio_request:
            if not problem and media_type.decode("ascii", "replace") not in MEDIA:
                problem = (415, "UNSUPPORTED_MEDIA", "Неподдерживаемый аудиоформат.")
        elif not problem and body and media_type != b"application/json":
            problem = (415, "UNSUPPORTED_MEDIA", "Ожидается JSON-запрос.")
        decoded = None if problem or audio_request else json_body(bytes(body))
        if not problem and body and not audio_request:
            try:
                json.loads(body, parse_constant=lambda value: (_ for _ in ()).throw(ValueError("nonfinite")))
            except (ValueError, UnicodeError, RecursionError):
                problem = (400, "INVALID_JSON", "Не удалось разобрать JSON-запрос.")
        logged_request = {
            "method": method, "path": route,
            "query": parse_qs(scope.get("query_string", b"").decode("utf-8", "replace"), keep_blank_values=True),
            "content_type": "application/json" if media_type == b"application/json" else "other_or_absent",
            "body": {"omitted": problem[1], "size_bytes": size} if problem else decoded,
        }
        # Even invalid or extra fields at the credential boundary may
        # contain secrets. Never log their values, including query strings.
        if path.startswith(("/api/settings","/api/dialogs","/api/prompt")):
            logged_request["query"] = {"omitted": "settings_query" if path.startswith("/api/settings") else "protected_query"}
            if body:
                logged_request["body"] = {"omitted": "sensitive_settings_input" if path.startswith("/api/settings") else "unvalidated_dialog_input", "size_bytes": size}
            origin = headers.get(b"origin")
            host = headers.get(b"host")
            # Until the explicitly planned VPS deployment this endpoint
            # is local only. Reject DNS-rebinding Host values as well.
            if audio_request:
                client = scope.get("client")
                logged_request["body"] = {"omitted": "audio_bytes", "size_bytes": size,
                                          "mime": media_type.decode("ascii", "replace") if media_type.decode("ascii", "replace") in MEDIA else "unsupported"}
                if not host or not client or client[0] not in ("127.0.0.1", "::1"):
                    problem = (403, "HOST_REJECTED", "Распознавание доступно только локально.")
            if path == "/api/dialogs/tts":
                client = scope.get("client")
                if not host or not client or client[0] not in ("127.0.0.1", "::1"):
                    problem = (403, "HOST_REJECTED", "Озвучивание доступно только локально.")
            if host is not None and not re.fullmatch(rb"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host.lower()):
                problem = (403, "HOST_REJECTED", "Настройки доступны только на локальном экземпляре.")
            if method not in ("GET", "HEAD") and origin is not None:
                expected = scope.get("scheme", "http").encode("ascii") + b"://" + (host or b"")
                if origin != expected:
                    problem = (403, "ORIGIN_REJECTED", "Запрос из другого источника отклонён.")
        try:
            self.journal.write(level="INFO", component="http", operation=route, step="request",
                               context=ctx, result="received", request=logged_request, next_action="validate")
        except JournalUnavailable:
            if not disconnected:
                await self.unavailable(ctx, scope, receive, send)
            return
        if disconnected:
            try:
                self.journal.write(level="WARNING", component="http", operation=route, step="response",
                                   context=ctx, duration_ms=duration(start), result="disconnected",
                                   error={"code": "CLIENT_DISCONNECTED", "source": "transport",
                                          "symptom": "Client disconnected before complete request",
                                          "last_step": "request"}, next_action="stop")
            except JournalUnavailable:
                pass  # stderr fallback already emitted; client is gone.
            return

        messages = []
        sent_body = False
        async def replay():
            nonlocal sent_body
            if not sent_body:
                sent_body = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        # Only the explicitly declared integration probe may stream. The
        # ordinary JSON API retains its fail-closed buffered response design.
        stream_started = False
        stream_terminal = None
        stream_final_sent = False
        stream_failed = False
        async def collect(msg):
            nonlocal stream_started, stream_terminal, stream_failed, stream_final_sent
            if msg["type"]=="http.response.start" and path in ("/api/settings/llm-probe","/api/dialogs/turn"):
                content_type=dict(msg.get("headers",[])).get(b"content-type",b"")
                if content_type.startswith(b"application/x-ndjson"):
                    self.journal.write(level="INFO",component="http",operation=route,step="stream_start",
                        context=ctx,result="started",response={"status":msg["status"]},next_action="stream")
                    stream_started=True
                    await send({**msg,"headers":[*msg.get("headers",[]),
                        (b"x-operation-id",ctx.operation_id.encode("ascii")),(b"cache-control",b"no-store"),
                        (b"x-accel-buffering",b"no")]})
                    return
            if stream_started:
                if msg["type"]!="http.response.body":
                    raise RuntimeError("Unexpected streaming response message")
                chunk=msg.get("body",b"")
                if chunk:
                    event=json_body(chunk)
                    if not isinstance(event,dict) or stream_terminal:
                        raise RuntimeError("Invalid probe stream event")
                    terminal=event.get("type") in ("result","error")
                    self.journal.write(level="WARNING" if event.get("type")=="error" else "INFO",
                        component="http",operation=route,step="stream_event",context=ctx,
                        result="error" if event.get("type")=="error" else "prepared",response=event,
                        next_action="forward")
                    if terminal:
                        # Commit terminal success only after final audit.
                        stream_terminal=chunk
                        stream_failed=event.get("type")=="error"
                        if msg.get("more_body",False):
                            return
                if not msg.get("more_body",False):
                    if not stream_terminal:
                        raise RuntimeError("Stream did not finish")
                    self.journal.write(level="WARNING" if stream_failed else "INFO",component="http",
                        operation=route,step="response",context=ctx,
                        result="error" if stream_failed else "ok",duration_ms=duration(start),
                        response={"status":200,"stream":True},next_action="complete")
                    msg={**msg,"body":stream_terminal}
                    stream_final_sent=True
                await send(msg)
                return
            messages.append(msg)

        async def stream_error(code,message):
            # Headers are already committed. Never emit a second HTTP start.
            if not stream_final_sent:
                raw=(json.dumps({"type":"error","code":code,"message":message},
                               ensure_ascii=False)+"\n").encode("utf-8")
                try:
                    await send({"type":"http.response.body","body":raw,"more_body":False})
                except OSError:
                    pass

        diagnostic = None
        try:
            if problem:
                status, code, message = problem
                await JSONResponse(failure(ctx, code, message, "request"), status_code=status)(scope, replay, collect)
            else:
                await self.app(scope, replay, collect)
            if stream_started:
                return
            response_start = next(m for m in messages if m["type"] == "http.response.start")
            status = response_start["status"]
            response_bytes = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
            response_media = dict(response_start.get("headers", [])).get(b"content-type", b"").split(b";", 1)[0].decode("ascii", "replace")
            if path == "/api/dialogs/tts" and status == 200 and response_media in TTS_MEDIA:
                response = {"omitted": "audio_bytes", "size_bytes": len(response_bytes), "mime": response_media}
            else:
                response = json_body(response_bytes)
        except JournalUnavailable:
            if stream_started:
                await stream_error("JOURNAL_UNAVAILABLE","Журнал недоступен. Проверка не завершена.")
            else:
                await self.unavailable(ctx, scope, receive, send)
            return
        except Exception as exc:
            if stream_started:
                try:
                    self.journal.write(level="ERROR",component="http",operation=route,step="stream_error",
                        context=ctx,result="error",error={"code":"STREAM_INTERRUPTED","source":"transport",
                        "location":error_location(exc)},next_action="stop")
                    await stream_error("STREAM_INTERRUPTED","Поток проверки прерван.")
                except (OSError,JournalUnavailable):
                    pass
                return
            # Buffer is still private; do not propagate raw exceptions to ASGI server.
            diagnostic = error_location(exc)
            status = 500
            response = failure(ctx, "INTERNAL_ERROR", "Внутренняя ошибка приложения.")
            messages = []
            await JSONResponse(response, status_code=status)(scope, replay, collect)

        error = None
        if status >= 400:
            detail = response.get("error", {}) if isinstance(response, dict) else {}
            error = {"code": detail.get("code", "HTTP_ERROR"), "source": detail.get("source", "backend"),
                     "symptom": detail.get("message", "HTTP error"), "last_step": "request"}
            if diagnostic:
                error["location"] = diagnostic
        try:
            self.journal.write(level="ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO",
                               component="http", operation=route, step="response", context=ctx,
                               duration_ms=duration(start), result="error" if status >= 400 else "ok",
                               response={"status": status, "body": response}, error=error,
                               next_action="inspect_error" if error else "complete")
        except JournalUnavailable:
            await self.unavailable(ctx, scope, receive, send)
            return
        for msg in messages:
            if msg["type"] == "http.response.start":
                msg = {**msg, "headers": [*msg.get("headers", []),
                                         (b"x-operation-id", ctx.operation_id.encode("ascii")),
                                         (b"cache-control", b"no-store")]}
            await send(msg)

    @staticmethod
    async def unavailable(ctx, scope, receive, send):
        response = JSONResponse(failure(ctx, "JOURNAL_UNAVAILABLE",
                                        "Диагностический журнал недоступен. Проверьте доступ и свободное место.",
                                        "journal"), status_code=503,
                                headers={"X-Operation-ID": ctx.operation_id, "Cache-Control": "no-store"})
        await response(scope, receive, send)


class ProbeResponse(StreamingResponse):
    """Close the owned async generator even on a failed downstream send."""
    async def stream_response(self, send):
        try:
            await super().stream_response(send)
        finally:
            await self.body_iterator.aclose()


class PromptEdit(PromptInput):
    mode: Literal["sequential","realtime"]


class RenameDialog(DialogInput):
    title: str = Field(min_length=1,max_length=200,pattern=r"^[^\r\n\x00]*\S[^\r\n\x00]*$")


class DeleteDialog(DialogInput):
    confirmed: bool


class SpeechInput(EmptyInput):
    dialog_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    turn_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class CheckInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=1000)


def create_app(config=None, known_secrets=(), *, secret_source=None, provider_transport=None, llm_transport=None, stt_transport=None, tts_transport=None):
    config = config or Config.from_env()
    journal = Journal(config, known_secrets)
    database = Database(config, journal)

    @asynccontextmanager
    async def lifespan(app):
        context = Operation.new()
        started = time.monotonic()
        database.initialize(context)
        journal.write(level="INFO", component="lifecycle", operation="server", step="startup",
                      context=context, result="ok", duration_ms=duration(started),
                      response={"status": "ready", "version": APP_VERSION}, next_action="serve")
        try:
            yield
        finally:
            journal.write(level="INFO", component="lifecycle", operation="server", step="shutdown",
                          context=context, result="ok", duration_ms=duration(started),
                          response={"status": "stopped"}, next_action="exit")

    # The application has its own mandatory JSONL audit. Do not initialize
    # FastAPI's optional OpenTelemetry path before the audit middleware.
    # FastAPI 0.165.1 can call an incompatible get_logger signature there.
    app = FastAPI(title="Restaurant AI", version=APP_VERSION, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None,
                  telemetry={"tracing": False, "metrics": False, "logs": False,
                             "operation_spans": False, "auto_configure": False})
    app.state.journal = journal
    app.state.database = database
    app.state.restaurant_mcp = RestaurantMCP(database)
    settings = SettingsService(database, secret_source, provider_transport)
    app.state.settings_service = settings
    probe = CompatibilityProbe(settings, app.state.restaurant_mcp, llm_transport)
    app.state.llm_probe = probe
    agent = DialogAgent(settings, app.state.restaurant_mcp, llm_transport, lock=probe.lock)
    app.state.dialog_agent = agent
    stt = PolzaSTT(settings, agent.store, probe.lock, stt_transport)
    app.state.stt = stt
    tts = PolzaTTS(settings, agent.store, probe.lock, tts_transport)
    app.state.tts = tts
    speech_grant = None  # one fresh completed turn; never durable or reusable

    @app.websocket("/api/dialogs/live/{dialog_id}")
    async def live(socket: WebSocket,dialog_id: str):
        await yandex_live.run(socket,dialog_id,settings,app.state.restaurant_mcp,journal,probe.lock)
    app.add_middleware(AuditAPI, journal=journal, config=config)

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc):
        ctx = request.state.operation
        return JSONResponse(failure(ctx, "INVALID_INPUT", "Проверьте тип, длину и поля JSON-запроса.",
                                    "validation"), status_code=422)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc):
        if not hasattr(request.state, "operation"):
            return Response(status_code=exc.status_code)
        code, message = {
            404: ("NOT_FOUND", "Метод API не найден."),
            405: ("METHOD_NOT_ALLOWED", "Этот HTTP-метод не поддерживается."),
        }.get(exc.status_code, ("HTTP_ERROR", "HTTP-запрос отклонён."))
        return JSONResponse(failure(request.state.operation, code, message, "http"),
                            status_code=exc.status_code, headers=exc.headers)

    @app.get("/api/health")
    async def health(request: Request):
        return success(request.state.operation, {"status": "ready", "version": APP_VERSION,
                                                  "stage": 10, "external_calls": False, "provider_key_check_available": True,
                                                  "llm_probe_available": True, "text_chat_available": True, "stt_api_available": True, "tts_api_available": True})

    @app.post("/api/diagnostics/check")
    async def check(data: CheckInput, request: Request):
        return success(request.state.operation, {"checked": True, "length": len(data.message)})

    @app.get("/api/schedule")
    def schedule(request: Request, weekday: int = Query(ge=0, le=6),
                 guests: int | None = Query(default=None, ge=1),
                 start_hour: int | None = Query(default=None, ge=12, le=23),
                 end_hour: int | None = Query(default=None, ge=13, le=24)):
        ctx = request.state.operation
        try:
            data = database.day_schedule(ctx, weekday, guests, start_hour, end_hour)
        except ScheduleInputError as exc:
            return JSONResponse(failure(ctx, "INVALID_SCHEDULE", str(exc), "validation"), status_code=422)
        except (DatabaseError, sqlite3.Error):
            return JSONResponse(failure(ctx, "DB_UNAVAILABLE", "Не удалось получить расписание. Повторите проверку позже.",
                                        "sqlite"), status_code=503)
        return success(ctx, data)

    def settings_response(request, action):
        ctx = request.state.operation
        try:
            return success(ctx, action(ctx))
        except SecretUnavailable:
            return JSONResponse(failure(ctx,"SECRET_UNAVAILABLE","Защищённое хранилище ключа недоступно.","secret_store"),status_code=503)
        except (SettingsError, ProviderError) as exc:
            return JSONResponse(failure(ctx,exc.code,str(exc),"settings"),status_code=exc.status)
        except (DatabaseError, sqlite3.Error):
            return JSONResponse(failure(ctx,"DB_UNAVAILABLE","Не удалось сохранить или прочитать настройки.","sqlite"),status_code=503)

    @app.get("/api/settings/journal")
    def journal_page(request: Request, page: int = Query(default=1, ge=1, le=2**53-1),
                     snapshot: int | None = Query(default=None, ge=0, le=2**53-1)):
        ctx = request.state.operation
        if any(key not in ("page", "snapshot") for key in request.query_params) or any(
                len(request.query_params.getlist(key)) > 1 for key in ("page", "snapshot")):
            return JSONResponse(failure(ctx, "INVALID_INPUT", "Допустимы только номер страницы и снимок журнала.", "validation"),
                                status_code=422)
        try:
            return success(ctx, journal.read_page(page, snapshot))
        except JournalCursorInvalid:
            return JSONResponse(failure(ctx, "INVALID_CURSOR", "Страница или снимок недоступны. Обновите журнал.", "journal"),
                                status_code=422)
        except JournalUnavailable:
            return JSONResponse(failure(ctx, "JOURNAL_UNAVAILABLE", "Не удалось прочитать журнал. Проверьте файл и доступ.", "journal"),
                                status_code=503)

    @app.get("/api/settings/journal/export")
    def journal_export(request: Request):
        ctx = request.state.operation
        if request.query_params:
            return JSONResponse(failure(ctx, "INVALID_INPUT", "Выгрузка не принимает параметры.", "validation"),
                                status_code=422)
        try:
            body, length, close = journal.prepare_export()
            return StreamingResponse(body, media_type="application/x-ndjson",
                                     headers={"Content-Disposition": 'attachment; filename="events.jsonl"',
                                              "Content-Length": str(length),
                                              "X-Content-Type-Options": "nosniff"},
                                     background=BackgroundTask(close))
        except JournalUnavailable:
            return JSONResponse(failure(ctx, "JOURNAL_UNAVAILABLE", "Не удалось выгрузить журнал. Проверьте файл и доступ.", "journal"),
                                status_code=503)

    @app.post("/api/settings/journal/clear")
    async def journal_clear(request: Request):
        ctx = request.state.operation
        if request.query_params or request.headers.get("x-journal-clear") != "confirm":
            return JSONResponse(failure(ctx, "INVALID_INPUT", "Требуется явное подтверждение очистки.", "validation"),
                                status_code=422)
        async for chunk in request.stream():
            if chunk:
                return JSONResponse(failure(ctx, "INVALID_INPUT", "Очистка не принимает тело запроса.", "validation"),
                                    status_code=422)
        if probe.lock.locked():
            return JSONResponse(failure(ctx, "JOURNAL_BUSY", "Дождитесь завершения модельной операции.", "journal"),
                                status_code=409)
        async with probe.lock:
            try:
                return success(ctx, journal.clear(ctx))
            except JournalBusy as exc:
                return JSONResponse(failure(ctx, "JOURNAL_BUSY", str(exc), "journal"), status_code=409)
            except JournalUnavailable:
                return JSONResponse(failure(ctx, "JOURNAL_UNAVAILABLE", "Не удалось очистить журнал. Проверьте файл и доступ.", "journal"),
                                    status_code=503)

    @app.get("/api/settings/providers")
    def providers(request: Request):
        return settings_response(request,settings.provider_configuration)

    @app.put("/api/settings/providers")
    async def active_provider(data: LiveInput | ActiveProviderInput,request: Request):
        if probe.lock.locked():
            ctx=request.state.operation
            return JSONResponse(failure(ctx,"MODEL_BUSY","Дождитесь окончания модельной операции."),status_code=409)
        async with probe.lock:
            if isinstance(data,LiveInput):
                return settings_response(request,lambda ctx:settings.set_live(ctx,data))
            return settings_response(request,lambda ctx:settings.set_active_provider(ctx,data.provider))

    @app.put("/api/settings/yandex")
    async def save_yandex(data: YandexInput,request: Request):
        if probe.lock.locked():
            ctx=request.state.operation
            return JSONResponse(failure(ctx,"MODEL_BUSY","Дождитесь окончания модельной операции."),status_code=409)
        async with probe.lock:
            return settings_response(request,lambda ctx:settings.save_yandex(ctx,data))

    @app.get("/api/settings")
    def get_settings(request: Request):
        return settings_response(request,settings.refresh_snapshot)

    @app.put("/api/settings/key")
    def save_key(data: KeyInput,request: Request):
        return settings_response(request,lambda ctx:settings.save_key(ctx,data.api_key))

    @app.delete("/api/settings/key")
    def delete_key(request: Request):
        return settings_response(request,settings.delete_key)

    @app.put("/api/settings/models")
    async def save_models(data: ModelInput,request: Request):
        if "stt_provider" not in data.model_fields_set:
            return settings_response(request,lambda ctx:settings.save_models(ctx,data))
        if probe.lock.locked():
            return JSONResponse(failure(request.state.operation,"MODEL_BUSY","Дождитесь окончания модельной операции."),status_code=409)
        async with probe.lock:
            return settings_response(request,lambda ctx:settings.save_models(ctx,data))

    @app.post("/api/settings/check")
    def check_key(data: EmptyInput,request: Request):
        return settings_response(request,settings.check_key)

    @app.post("/api/settings/llm-probe")
    async def check_llm(data: ProbeInput,request: Request):
        return ProbeResponse(probe.run(request.state.operation,data.probe_id),
                                 media_type="application/x-ndjson")

    @app.get("/api/dialogs")
    def list_dialogs(request: Request):
        return settings_response(request,agent.store.list)

    @app.post("/api/dialogs")
    def new_dialog(data: EmptyInput,request: Request):
        return settings_response(request,agent.store.create)

    @app.post("/api/dialogs/get")
    def get_dialog(data: DialogInput,request: Request):
        return settings_response(request,lambda ctx:agent.store.get(ctx,agent.protect_text(ctx,data.dialog_id)))

    @app.post("/api/dialogs/rename")
    def rename_dialog(data: RenameDialog,request: Request):
        return settings_response(request,lambda ctx:agent.store.change_dialog(
            ctx,agent.protect_text(ctx,data.dialog_id),title=agent.protect_text(ctx,data.title.strip())))

    @app.post("/api/dialogs/delete")
    async def delete_dialog(data: DeleteDialog,request: Request):
        ctx=request.state.operation
        if not data.confirmed:
            return JSONResponse(failure(ctx,"CONFIRM_REQUIRED","Подтвердите удаление диалога."),status_code=422)
        if probe.lock.locked():
            return JSONResponse(failure(ctx,"MODEL_BUSY","Дождитесь окончания разговора или обработки."),status_code=409)
        async with probe.lock:
            return settings_response(request,lambda ctx:agent.store.change_dialog(
                ctx,agent.protect_text(ctx,data.dialog_id),delete=True))

    @app.post("/api/dialogs/stt")
    async def transcribe(request: Request, dialog_id: str = Query(pattern=r"^[a-f0-9]{32}$"),
                         fragment_id: str = Query(pattern=r"^[a-f0-9]{32}$")):
        ctx = request.state.operation
        if set(request.query_params) != {"dialog_id", "fragment_id"} or any(
                len(request.query_params.getlist(k)) != 1 for k in ("dialog_id", "fragment_id")):
            return JSONResponse(failure(ctx,"INVALID_INPUT","Недопустимые параметры фрагмента.","validation"),status_code=422)
        media = request.headers.get("content-type","").split(";",1)[0].strip().lower()
        try:
            data = await stt.run(ctx, dialog_id, fragment_id, media, await request.body())
            return success(ctx, data)
        except SecretUnavailable:
            return JSONResponse(failure(ctx,"SECRET_UNAVAILABLE","Защищённое хранилище ключа недоступно.","stt"),status_code=503)
        except (SettingsError, STTError) as exc:
            return JSONResponse(failure(ctx,exc.code,str(exc),"stt"),status_code=exc.status)
        except (DatabaseError, sqlite3.Error):
            return JSONResponse(failure(ctx,"DB_UNAVAILABLE","Не удалось сохранить результат или расходы распознавания.","sqlite"),status_code=503)

    @app.post("/api/dialogs/turn")
    async def turn(data: TurnInput,request: Request):
        nonlocal speech_grant
        speech_grant = None
        ctx = request.state.operation

        async def with_speech_offer():
            nonlocal speech_grant
            async with aclosing(agent.run(ctx,data)) as events:
                async for chunk in events:
                    event = json.loads(chunk)
                    if event.get("type") == "accepted":
                        try:
                            identity, selection, voice = settings.tts_assignment(ctx)
                            event["wait_for_tts"] = bool(identity and voice in CANDIDATE_VOICES.get(selection, ()))
                        except (DatabaseError, sqlite3.Error):
                            event["wait_for_tts"] = False
                        yield (json.dumps(event,ensure_ascii=False)+"\n").encode("utf-8")
                    elif event.get("type") == "result":
                        # Only a successfully committed, freshly generated
                        # reply can authorize one local synthesis request.
                        try:
                            identity, selection, voice = settings.tts_assignment(ctx)
                            if selection != "off":
                                if identity and voice in CANDIDATE_VOICES.get(selection, ()):
                                    speech_grant = (data.dialog_id, data.turn_id,
                                                    (identity,selection,voice), time.monotonic()+120)
                                    event["tts_ready"] = True
                                else:
                                    event["tts_notice"] = "Озвучивание не настроено: выберите голос и сохраните настройки."
                        except (DatabaseError, sqlite3.Error):
                            event["tts_notice"] = "Не удалось прочитать настройки озвучивания."
                        yield (json.dumps(event,ensure_ascii=False)+"\n").encode("utf-8")
                    else:
                        yield chunk

        return ProbeResponse(with_speech_offer(),media_type="application/x-ndjson")

    @app.post("/api/dialogs/turn/stop")
    async def stop_turn(data: SpeechInput, request: Request):
        ctx=request.state.operation
        if request.query_params:
            return JSONResponse(failure(ctx,"INVALID_INPUT","Недопустимые параметры остановки.","validation"),status_code=422)
        # SpeechInput validates both opaque IDs; no echo or key lookup.
        # Avoid blocking cancellation on a metadata worker's settings lock.
        return success(ctx,{"requested":agent.stop_turn(data.dialog_id,data.turn_id)})

    @app.post("/api/dialogs/tts")
    async def synthesize(data: SpeechInput, request: Request):
        nonlocal speech_grant
        ctx = replace(request.state.operation, dialog_id=data.dialog_id, turn_id=data.turn_id)
        if request.query_params:
            return JSONResponse(failure(ctx,"INVALID_INPUT","Недопустимые параметры озвучивания.","validation"),status_code=422)
        grant = speech_grant
        if not grant or grant[:2] != (data.dialog_id,data.turn_id) or time.monotonic() > grant[3]:
            return JSONResponse(failure(ctx,"TTS_NOT_FRESH","Озвучивание доступно только для нового завершённого ответа.","tts"),status_code=409)
        # Consume before any await. The local adapter checks assignment
        # and persisted turn under the existing shared model lock.
        speech_grant = None
        try:
            result = await tts.run(ctx,grant[2][2],expected=grant[2])
            if result is None:
                return JSONResponse(failure(ctx,"TTS_DISABLED","Озвучивание отключено.","tts"),status_code=409)
            return Response(content=result.audio, media_type=result.mime,
                            headers={"X-Dialog-ID":data.dialog_id,"X-Turn-ID":data.turn_id,
                                     "X-Content-Type-Options":"nosniff"})
        except SecretUnavailable:
            return JSONResponse(failure(ctx,"SECRET_UNAVAILABLE","Защищённое хранилище ключа недоступно.","tts"),status_code=503)
        except (SettingsError, TTSError) as exc:
            return JSONResponse(failure(ctx,exc.code,str(exc),"tts"),status_code=exc.status)
        except (DatabaseError, sqlite3.Error):
            return JSONResponse(failure(ctx,"DB_UNAVAILABLE","Не удалось сохранить результат или расходы озвучивания.","sqlite"),status_code=503)

    @app.get("/api/prompt")
    def get_prompt(request: Request):
        return settings_response(request,lambda ctx:{"text":agent.store.get_prompt(ctx)})

    @app.put("/api/prompt")
    def set_prompt(data: PromptInput,request: Request):
        return settings_response(request,lambda ctx:agent.save_prompt(ctx,data.text))

    @app.get("/api/prompt/editor")
    def prompt_editor(request: Request):
        def read(ctx):
            saved=agent.store.prompt_overrides(ctx)
            common=agent.store.get_prompt(ctx)
            return {
                "sequential":saved.get("sequential",sequential_instructions(common)),
                "realtime":saved.get("realtime",REALTIME_PROMPT),
                "sequential_rules":FIRST_INTEGRATION_CONTRACT+"\nДанные сервера: <контекст диалога в JSON>",
                "sequential_final":final_system_prompt(common,"<план в JSON>","<проверенный факт в JSON>"),
                "realtime_rules":REALTIME_RULES+"\nЭтап выбора действия. Доверенный контекст:\n<контекст диалога в JSON>",
                "realtime_speech":speech_instructions("<ID реплики>","<ответ сервера в JSON>"),
            }
        return settings_response(request,read)

    @app.put("/api/prompt/editor")
    def save_prompt_editor(data: PromptEdit,request: Request):
        def save(ctx):
            text=agent.protect_text(ctx,data.text)
            RealtimeRestaurant(settings,app.state.restaurant_mcp).protect_text(ctx,text)
            agent.store.set_prompt_override(ctx,data.mode,text)
            return {"text":text}
        return settings_response(request,save)

    # Serve exactly the allowed UI, not the repository, database or log directory.
    def asset(name, media):
        return FileResponse(config.root / name, media_type=media,
                            headers={"Cache-Control": "no-store, max-age=0"})

    @app.get("/")
    @app.get("/index.html")
    async def index():
        return asset("index.html", "text/html")

    @app.get("/styles.css")
    async def styles():
        return asset("styles.css", "text/css")

    @app.get("/app.js")
    async def script():
        return asset("app.js", "application/javascript")

    @app.get("/live.js")
    async def live_script():
        return asset("live.js","application/javascript")

    @app.get("/favicon.ico")
    async def favicon():
        return Response(status_code=204)

    return app


app = create_app()
