"""Actual MCP SDK client/server over private bidirectional memory streams.

Messages are serialized and parsed as JSON-RPC between SDK sessions. No
socket, separate listener, subprocess, public endpoint or provider call.
"""
from contextlib import asynccontextmanager
from datetime import timedelta
import json
import sqlite3
import time

import anyio
from mcp import ClientSession, types
from mcp.server import Server
from mcp.shared.memory import create_client_server_memory_streams
from mcp.shared.message import SessionMessage

from .booking_tools import BookingTools, TOOL_MODELS, TOOL_DESCRIPTIONS, ToolFailure
from .database import DatabaseError
from .journal import JournalUnavailable, error_location


def object_schema(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def array_schema(items):
    return {"type": "array", "items": items}


INTEGER = {"type": "integer"}
STRING = {"type": "string"}
BOOLEAN = {"type": "boolean"}
TABLE_ID = {"enum": ["table_2", "table_4", "table_10"]}
HOURS = {"open_hour": {"const": 12}, "close_hour": {"const": 24}}
INTERVAL = {"start_hour": INTEGER, "end_hour": INTEGER}
TABLE = {"table_id": TABLE_ID, "number": INTEGER, "capacity": INTEGER}
BOOKING = {"table_id": TABLE_ID, "weekday": INTEGER, **INTERVAL, "guests": INTEGER}
WRITE_DATA = {"reservation_id": INTEGER, **BOOKING, "name": STRING, "replayed": BOOLEAN}
OUTPUT_DATA = {
    "get_restaurant_info": object_schema({**HOURS, "timezone": STRING,
                                          "tables": array_schema(object_schema(TABLE))}),
    "get_day_schedule": object_schema({**HOURS, "weekday": INTEGER,
        "reservations": array_schema(object_schema({"id": INTEGER, **BOOKING,
            "origin": {"enum": ["seed", "dialog"]}, "status": {"const": "active"}}))}),
    "check_availability": object_schema({**HOURS, "weekday": INTEGER, "guests": INTEGER, **INTERVAL,
        "tables": array_schema(object_schema({**TABLE,
            "busy": array_schema(object_schema(INTERVAL)), "available": BOOLEAN})),
        "selected_table_id": {"anyOf": [TABLE_ID, {"type": "null"}]},
        "available_table_ids": array_schema(TABLE_ID)}),
    "create_reservation": object_schema({**WRITE_DATA, "status": {"const": "active"}}),
    "cancel_reservation": object_schema({**WRITE_DATA, "status": {"const": "cancelled"}}),
}


def error_result(code, message):
    data = {"ok": False, "error": {"code": code, "message": message}}
    return types.CallToolResult(content=[types.TextContent(type="text", text=message)],
                                structuredContent=data, isError=True)


def success_result(data):
    return types.CallToolResult(content=[types.TextContent(type="text", text="Structured tool result.")],
                                structuredContent={"ok": True, "data": data}, isError=False)


class RestaurantMCP:
    def __init__(self, database, clock=None):
        self.database = database
        self.journal = database.journal
        self.tools = BookingTools(database, clock)

    def _server(self, context, grant):
        # A separate SDK server/session per trusted operation: no shared mutable
        # dialog or confirmation state and no model-provided identity.
        server = Server("lesson08-restaurant")

        @server.list_tools()
        async def list_tools():
            return [types.Tool(name=name, description=TOOL_DESCRIPTIONS[name],
                               inputSchema=model.model_json_schema(),
                               outputSchema=object_schema({"ok": {"const": True}, "data": OUTPUT_DATA[name]}))
                    for name, model in TOOL_MODELS.items()]

        @server.call_tool(validate_input=False)
        async def call_tool(name, arguments):
            # Pydantic's strict models enforce schema, including unknown tools,
            # booleans vs integers and extra keys. Do not echo raw bad values.
            try:
                data = await anyio.to_thread.run_sync(
                    lambda: self.tools.invoke(context, name, arguments, grant))
                return success_result(data)
            except ToolFailure as exc:
                return error_result(exc.code, str(exc))
            except JournalUnavailable:
                return error_result("JOURNAL_UNAVAILABLE", "Журнал недоступен; результат записи может быть неизвестен.")
            except (DatabaseError, sqlite3.Error) as exc:
                self.journal.write(level="ERROR", component="mcp", operation="tool_failure",
                    step="diagnostic", context=context, result="error",
                    error={"code": "DB_UNAVAILABLE", "source": "sqlite",
                           "symptom": type(exc).__name__, "last_step": "tool",
                           "location": error_location(exc)}, next_action="stop_and_inspect")
                return error_result("DB_UNAVAILABLE", "Операция с расписанием не подтверждена.")
            except Exception as exc:
                self.journal.write(level="ERROR", component="mcp", operation="tool_failure",
                    step="diagnostic", context=context, result="error",
                    error={"code": "INTERNAL_ERROR", "source": "mcp",
                           "symptom": type(exc).__name__, "last_step": "tool",
                           "location": error_location(exc)}, next_action="stop_and_inspect")
                return error_result("INTERNAL_ERROR", "Внутренняя ошибка инструмента.")
        return server

    async def _relay(self, source, destination, context, direction, pending):
        async with source, destination:
            async for message in source:
                if isinstance(message, Exception):
                    self.journal.write(level="ERROR", component="mcp", operation="transport",
                        step="diagnostic", context=context, result="error",
                        error={"source": "mcp", "code": "TRANSPORT_ERROR",
                               "symptom": type(message).__name__, "last_step": "receive"},
                        next_action="stop_and_inspect")
                    raise RuntimeError("Internal MCP transport failed")
                # This is the actual SDK JSON-RPC message, not a reconstruction
                # of the tool invocation. Transport metadata stays in memory.
                wire = message.message.model_dump_json(by_alias=True, exclude_none=True)
                payload = json.loads(wire)
                method = payload.get("method")
                request_id = payload.get("id")
                elapsed = None
                problem = None
                if method is not None:
                    step = "request" if request_id is not None else "notification"
                    if request_id is not None:
                        pending[(direction, request_id)] = (method, time.monotonic())
                else:
                    step = "response"
                    reverse = "server_to_client" if direction == "client_to_server" else "client_to_server"
                    method, start = pending.pop((reverse, request_id), ("unknown", None))
                    if start is not None:
                        elapsed = round((time.monotonic() - start) * 1000, 3)
                    result = payload.get("result") or {}
                    if "error" in payload:
                        problem = {"code": "JSON_RPC_ERROR", "source": "mcp", "last_step": "response"}
                    elif isinstance(result, dict) and result.get("isError"):
                        detail = (result.get("structuredContent") or {}).get("error") or {}
                        problem = {"code": detail.get("code", "TOOL_ERROR"),
                                   "source": "mcp", "last_step": "tool"}
                # Audit before delivery; an unavailable journal cancels the
                # transport. Do not fabricate a success or auto-retry a write.
                self.journal.write(level="WARNING" if problem else "INFO",
                    component="mcp", operation=method or "jsonrpc", step=step,
                    context=context, result="error" if problem else "prepared",
                    duration_ms=elapsed, error=problem,
                    request=payload if step != "response" else None,
                    response=payload if step == "response" else None,
                    next_action="forward_" + direction)
                parsed = types.JSONRPCMessage.model_validate_json(wire)
                await destination.send(SessionMessage(parsed, message.metadata))

    @asynccontextmanager
    async def connect(self, context, grant=None):
        """Yield initialized SDK ClientSession for trusted application code only.

        If a write call fails at transport/audit level, its outcome is unknown;
        recover with the same operation id and exact authorized action, never
        issue another write with a different id blindly.
        """
        server = self._server(context, grant)
        pending = {}
        # Two official stream pairs allow a full duplex JSON-RPC audit relay
        # without modifying private SDK methods or exposing an HTTP transport.
        async with create_client_server_memory_streams() as (client, client_relay):
            async with create_client_server_memory_streams() as (server_relay, server_stream):
                async with anyio.create_task_group() as group:
                    group.start_soon(self._relay, client_relay[0], server_relay[1],
                                     context, "client_to_server", pending)
                    group.start_soon(self._relay, server_relay[0], client_relay[1],
                                     context, "server_to_client", pending)
                    async def run_server():
                        await server.run(server_stream[0], server_stream[1],
                                         server.create_initialization_options())
                    group.start_soon(run_server)
                    try:
                        async with ClientSession(client[0], client[1],
                                                 read_timeout_seconds=timedelta(seconds=10)) as session:
                            await session.initialize()
                            yield session
                    finally:
                        group.cancel_scope.cancel()
