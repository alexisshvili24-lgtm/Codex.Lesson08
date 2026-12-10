"""Stage 4: private MCP, provider settings and audited HTTP."""
from contextlib import asynccontextmanager
import json
import re
import sqlite3
import time
from urllib.parse import parse_qs

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from .config import APP_VERSION, Config
from .contracts import Operation
from .database import Database, DatabaseError
from .schedule import ScheduleInputError
from .restaurant_mcp import RestaurantMCP
from .journal import Journal, JournalUnavailable, error_location
from .settings import SettingsService, SettingsError, KeyInput, ModelInput, EmptyInput
from .secret_store import SecretUnavailable
from .polza import ProviderError

ROUTES = {"/api/health", "/api/diagnostics/check", "/api/schedule", "/api/settings", "/api/settings/key", "/api/settings/models", "/api/settings/check"}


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
    """Bounded stage-1 JSON transport. SSE requires a separate streaming design."""
    def __init__(self, app, journal, config):
        self.app, self.journal, self.config = app, journal, config

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not (path == "/api" or path.startswith("/api/")):
            await self.app(scope, receive, send)
            return
        ctx = Operation.new()
        scope.setdefault("state", {})["operation"] = ctx
        start = time.monotonic()
        method = scope.get("method", "")
        # Only known routes are logged verbatim: unknown paths may contain secrets.
        route = path if path in ROUTES else "/api/<unrecognized>"
        headers = dict(scope.get("headers", []))
        media_type = headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower()
        body, size, problem = bytearray(), 0, None
        disconnected = False
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                disconnected = True
                break
            chunk = msg.get("body", b"")
            size += len(chunk)
            if size > self.config.max_json_bytes:
                problem = (413, "BODY_TOO_LARGE", "Слишком большой JSON-запрос.")
                break
            body.extend(chunk)
            if not msg.get("more_body", False):
                break
        if not problem and body and media_type != b"application/json":
            problem = (415, "UNSUPPORTED_MEDIA", "Ожидается JSON-запрос.")
        decoded = None if problem else json_body(bytes(body))
        if not problem and body:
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
        if path.startswith("/api/settings"):
            logged_request["query"] = {"omitted": "settings_query"}
            if body:
                logged_request["body"] = {"omitted": "sensitive_settings_input", "size_bytes": size}
            origin = headers.get(b"origin")
            host = headers.get(b"host")
            # Until the explicitly planned VPS deployment this endpoint
            # is local only. Reject DNS-rebinding Host values as well.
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

        async def collect(msg):
            messages.append(msg)

        diagnostic = None
        try:
            if problem:
                status, code, message = problem
                await JSONResponse(failure(ctx, code, message, "request"), status_code=status)(scope, replay, collect)
            else:
                await self.app(scope, replay, collect)
            response_start = next(m for m in messages if m["type"] == "http.response.start")
            status = response_start["status"]
            response_bytes = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
            response = json_body(response_bytes)
        except JournalUnavailable:
            await self.unavailable(ctx, scope, receive, send)
            return
        except Exception as exc:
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


class CheckInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=1000)


def create_app(config=None, known_secrets=(), *, secret_source=None, provider_transport=None):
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
                                                  "stage": 4, "external_calls": False, "provider_key_check_available": True})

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

    @app.get("/api/settings")
    def get_settings(request: Request):
        return settings_response(request,settings.snapshot)

    @app.put("/api/settings/key")
    def save_key(data: KeyInput,request: Request):
        return settings_response(request,lambda ctx:settings.save_key(ctx,data.api_key))

    @app.delete("/api/settings/key")
    def delete_key(request: Request):
        return settings_response(request,settings.delete_key)

    @app.put("/api/settings/models")
    def save_models(data: ModelInput,request: Request):
        return settings_response(request,lambda ctx:settings.save_models(ctx,data))

    @app.post("/api/settings/check")
    def check_key(data: EmptyInput,request: Request):
        return settings_response(request,settings.check_key)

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

    @app.get("/favicon.ico")
    async def favicon():
        return Response(status_code=204)

    return app


app = create_app()
