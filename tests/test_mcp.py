"""Stage 3: real SDK protocol tests on isolated temporary SQLite/JSONL."""
import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mcp import ClientSession

from backend.booking_tools import WriteGrant
from backend.config import Config, ROOT
from backend.contracts import Operation
from backend.database import Database, DatabaseError
from backend.journal import Journal, JournalUnavailable
from backend.main import create_app
from backend.restaurant_mcp import RestaurantMCP
from backend.schema import SCHEMA, TABLES, INSERT_RESERVATION
from backend.schedule import make_seed
from test_backend import bounded_async, request

# Sunday, 12:00 in Yekaterinburg; next Monday table_2 is occupied all day.
NOW = datetime(2026, 12, 6, 7, tzinfo=timezone.utc)
STAMP = NOW.isoformat()
ARGS = {"weekday": 0, "day_offset": 1, "guests": 2, "start_hour": 18, "end_hour": 20,
        "name": "Учебный гость", "table_id": "table_4"}
TOOLS = {"get_restaurant_info", "get_day_schedule", "check_availability",
         "create_reservation", "cancel_reservation"}


class MCPTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.cfg = Config(db_path=root / "restaurant.sqlite3", log_path=root / "events.jsonl")
        self.journal = Journal(self.cfg, ("known-test-value",))
        self.db = Database(self.cfg, self.journal)
        self.ctx = Operation.new()
        self.db.initialize(self.ctx)
        self.mcp = RestaurantMCP(self.db, lambda: NOW)
        with self.db.connection(self.ctx) as conn:
            with self.db.transaction(conn, self.ctx):
                for dialog in ("a", "b", "c"):
                    self.db.execute(conn, self.ctx,
                        "INSERT INTO dialogs(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                        (dialog, dialog, STAMP, STAMP))

    def query(self, sql, params=()):
        with self.db.connection(self.ctx) as conn:
            return self.db.execute(conn, self.ctx, sql, params)

    def active(self, dialog):
        return self.query("SELECT id,table_id,status FROM reservations WHERE dialog_id=? AND status='active'", (dialog,))

    async def call(self, tool, args, context=None, grant=None, mcp=None):
        async with (mcp or self.mcp).connect(context or Operation.new(), grant) as session:
            return await session.call_tool(tool, args)

    def data(self, result):
        self.assertFalse(result.isError, result.structuredContent)
        self.assertTrue(result.structuredContent["ok"])
        return result.structuredContent["data"]

    def error(self, result, code):
        self.assertTrue(result.isError, result.structuredContent)
        self.assertFalse(result.structuredContent["ok"])
        self.assertEqual(result.structuredContent["error"]["code"], code)

    def create_grant(self, context, args=ARGS, expiry=NOW+timedelta(minutes=5)):
        return WriteGrant.confirmed_create(context, args, expiry)

    def cancel_grant(self, context, reservation_id, args=None):
        return WriteGrant.explicit_cancel(context, args or {}, NOW+timedelta(minutes=5), reservation_id)

    @bounded_async
    async def test_sdk_handshake_discovery_and_wire_audit(self):
        context = Operation.new(dialog_id="a", turn_id="test-turn", call_id="test-call", attempt=1)
        async with self.mcp.connect(context) as session:
            self.assertIsInstance(session, ClientSession)
            listed = await session.list_tools()
            self.assertEqual({t.name for t in listed.tools}, TOOLS)
            self.assertTrue(all(t.inputSchema["additionalProperties"] is False for t in listed.tools))
            self.assertTrue(all(t.outputSchema["additionalProperties"] is False for t in listed.tools))
            info = self.data(await session.call_tool("get_restaurant_info", {}))
            self.assertEqual([x["capacity"] for x in info["tables"]], [2,4,10])
            self.assertEqual((info["open_hour"], info["close_hour"], info["timezone"]),
                             (12,24,"Asia/Yekaterinburg"))
        events = [e for e in self.journal.read_events() if e["operation_id"] == context.operation_id]
        wire = [e for e in events if e["component"] == "mcp"]
        req = [e["request"] for e in wire if e["step"] == "request"]
        resp = [e["response"] for e in wire if e["step"] == "response"]
        notes = [e["request"] for e in wire if e["step"] == "notification"]
        self.assertTrue(all(x["jsonrpc"] == "2.0" for x in req + resp + notes))
        self.assertEqual({x["method"] for x in req}, {"initialize", "tools/list", "tools/call"})
        self.assertTrue(any(x["method"] == "notifications/initialized" for x in notes))
        self.assertEqual({x["id"] for x in req}, {x["id"] for x in resp})
        self.assertTrue(any(x["result"].get("protocolVersion") for x in resp))
        tool_req = next(x for x in req if x["method"] == "tools/call")
        self.assertEqual(tool_req["params"]["name"], "get_restaurant_info")
        tool_resp = next(x for x in resp if x["id"] == tool_req["id"])
        self.assertEqual(tool_resp["result"]["structuredContent"]["data"], info)
        self.assertTrue(all(e["turn_id"] == "test-turn" and e["call_id"] == "test-call" for e in wire))
        self.assertTrue(all(e["duration_ms"] >= 0 for e in wire if e["step"] == "response"))
        self.assertTrue(any(e["component"] == "sql" and e["step"] == "response" for e in events))

    @bounded_async
    async def test_day_schedule_seed_and_availability(self):
        async with self.mcp.connect(Operation.new()) as session:
            rows = []
            for day in range(7):
                data = self.data(await session.call_tool("get_day_schedule", {"weekday":day}))
                self.assertEqual(data["weekday"], day)
                rows.extend(data["reservations"])
            self.assertEqual(len(rows),20)
            self.assertTrue(all(r["origin"] == "seed" and r["status"] == "active" for r in rows))
            self.assertEqual(sum(r["end_hour"]-r["start_hour"] for r in rows),76)
            check = {k:v for k,v in ARGS.items() if k not in ("name","table_id")}
            data = self.data(await session.call_tool("check_availability", check))
            self.assertEqual(data["available_table_ids"],["table_4","table_10"])
            self.assertEqual(data["selected_table_id"],"table_4")
            data = self.data(await session.call_tool("check_availability", {**check,"guests":11}))
            self.assertEqual(data["available_table_ids"],[])
            self.assertIsNone(data["selected_table_id"])

    @bounded_async
    async def test_strict_arguments_unknown_tool_and_time(self):
        async with self.mcp.connect(Operation.new(dialog_id="a")) as session:
            for name,args in [
                ("get_restaurant_info",{"extra":True}), ("get_day_schedule",{"weekday":True}),
                ("get_day_schedule",{"weekday":"0"}), ("get_day_schedule",{"weekday":7}),
                ("check_availability",{"weekday":0}), ("create_reservation",{**ARGS,"guests":2.0}),
                ("create_reservation",{**ARGS,"dialog_id":"b","confirmed":True}),
                ("cancel_reservation",{"reservation_id":1}),
                ("create_reservation",{**ARGS,"name":" "}),
            ]:
                self.error(await session.call_tool(name,args),"INVALID_ARGUMENTS")
            self.error(await session.call_tool("run_sql",{"sql":"SELECT 1"}),"UNKNOWN_TOOL")
            check = {k:v for k,v in ARGS.items() if k not in ("name","table_id")}
            self.error(await session.call_tool("check_availability",{**check,"day_offset":0}),"INVALID_TIME")
            self.error(await session.call_tool("check_availability",{**check,"end_hour":17}),"INVALID_TIME")
        self.assertEqual(self.active("a"),[])

    @bounded_async
    async def test_past_today_and_future_same_weekday(self):
        late = NOW + timedelta(hours=5, minutes=15)
        mcp = RestaurantMCP(self.db,lambda:late)
        check = {"weekday":6,"day_offset":0,"start_hour":17,"end_hour":18,"guests":2}
        self.error(await self.call("check_availability",check,mcp=mcp),"INVALID_TIME")
        data = self.data(await self.call("check_availability",{**check,"day_offset":7},mcp=mcp))
        self.assertEqual(data["weekday"],6)
        self.assertIsNotNone(data["selected_table_id"])

    @bounded_async
    async def test_confirmation_scope_expiry_and_exact_parameters(self):
        context = Operation.new(dialog_id="a")
        self.error(await self.call("create_reservation",ARGS,context),"WRITE_NOT_AUTHORIZED")
        self.error(await self.call("create_reservation",ARGS,Operation.new()),"DIALOG_REQUIRED")
        grant = self.create_grant(context)
        self.error(await self.call("create_reservation",{**ARGS,"name":"Другое имя"},context,grant),
                   "WRITE_NOT_AUTHORIZED")
        self.error(await self.call("create_reservation",ARGS,Operation.new(dialog_id="b"),grant),
                   "WRITE_NOT_AUTHORIZED")
        self.error(await self.call("create_reservation",ARGS,context,self.create_grant(context,expiry=NOW)),
                   "CONFIRMATION_EXPIRED")
        self.assertEqual(self.active("a"),[])
        self.assertEqual(self.active("b"),[])
        self.assertEqual(self.query("SELECT * FROM processed_operations"),[])

    @bounded_async
    async def test_create_idempotent_restart_and_one_active(self):
        context = Operation.new(dialog_id="a")
        grant = self.create_grant(context)
        data = self.data(await self.call("create_reservation",ARGS,context,grant))
        self.assertEqual((data["status"],data["table_id"],data["replayed"]),("active","table_4",False))
        self.assertEqual(len(self.active("a")),1)
        self.assertEqual(len(self.query("SELECT * FROM processed_operations")),1)
        # Reopen the persistent store and retry after confirmation expiry.
        db = Database(self.cfg,self.journal)
        db.initialize(Operation.new())
        mcp = RestaurantMCP(db,lambda: NOW+timedelta(hours=1))
        replay = self.data(await self.call("create_reservation",ARGS,context,grant,mcp))
        self.assertEqual(replay,{**data,"replayed":True})
        self.assertEqual(len(self.active("a")),1)
        new_ctx = Operation.new(dialog_id="a")
        other = {**ARGS,"table_id":"table_10"}
        self.error(await self.call("create_reservation",other,new_ctx,self.create_grant(new_ctx,other)),
                   "ACTIVE_RESERVATION_EXISTS")
        changed = {**ARGS,"name":"Другое имя"}
        self.error(await self.call("create_reservation",changed,context,self.create_grant(context,changed)),
                   "IDEMPOTENCY_CONFLICT")
        self.assertEqual(len(self.query("SELECT * FROM processed_operations")),1)

    @bounded_async
    async def test_selected_table_change_requires_confirmation(self):
        context = Operation.new(dialog_id="a")
        wrong = {**ARGS,"table_id":"table_10"}
        self.error(await self.call("create_reservation",wrong,context,self.create_grant(context,wrong)),
                   "AVAILABILITY_CHANGED")
        big = {**ARGS,"guests":11,"table_id":"table_10"}
        self.error(await self.call("create_reservation",big,context,self.create_grant(context,big)),
                   "NO_AVAILABILITY")
        self.assertEqual(self.active("a"),[])

    @bounded_async
    async def test_concurrent_conflict_and_atomic_idempotency(self):
        args = {**ARGS,"guests":10,"table_id":"table_10"}
        a,b = Operation.new(dialog_id="a"),Operation.new(dialog_id="b")
        results = await asyncio.gather(
            self.call("create_reservation",args,a,self.create_grant(a,args)),
            self.call("create_reservation",args,b,self.create_grant(b,args)))
        successes = [r for r in results if not r.isError]
        failures = [r for r in results if r.isError]
        self.assertEqual((len(successes),len(failures)),(1,1))
        self.error(failures[0],"NO_AVAILABILITY")
        self.assertEqual(len(self.query("SELECT id FROM reservations WHERE origin='dialog' AND status='active'")),1)
        self.assertEqual(len(self.query("SELECT * FROM processed_operations")),1)
        c = Operation.new(dialog_id="c")
        grant = self.create_grant(c)
        results = await asyncio.gather(self.call("create_reservation",ARGS,c,grant),
                                       self.call("create_reservation",ARGS,c,grant))
        values = [self.data(r) for r in results]
        self.assertEqual(values[0]["reservation_id"],values[1]["reservation_id"])
        self.assertEqual(sorted(x["replayed"] for x in values),[False,True])
        self.assertEqual(len(self.active("c")),1)

    @bounded_async
    async def test_cancel_mismatch_foreign_seed_and_rebook(self):
        context = Operation.new(dialog_id="a")
        data = self.data(await self.call("create_reservation",ARGS,context,self.create_grant(context)))
        rid = data["reservation_id"]
        wrong = Operation.new(dialog_id="a")
        args = {"weekday":1}
        self.error(await self.call("cancel_reservation",args,wrong,self.cancel_grant(wrong,rid,args)),
                   "CANCEL_MISMATCH")
        foreign = Operation.new(dialog_id="b")
        self.error(await self.call("cancel_reservation",{},foreign,self.cancel_grant(foreign,rid)),
                   "RESERVATION_NOT_FOUND")
        seed = Operation.new(dialog_id="a")
        seed_id = self.query("SELECT id FROM reservations WHERE origin='seed' ORDER BY id")[0]["id"]
        self.error(await self.call("cancel_reservation",{},seed,self.cancel_grant(seed,seed_id)),
                   "RESERVATION_CHANGED")
        self.error(await self.call("cancel_reservation",{},seed),"WRITE_NOT_AUTHORIZED")
        cancel = Operation.new(dialog_id="a")
        grant = self.cancel_grant(cancel,rid)
        cancelled = self.data(await self.call("cancel_reservation",{},cancel,grant))
        self.assertEqual((cancelled["reservation_id"],cancelled["status"]),(rid,"cancelled"))
        self.assertEqual(self.active("a"),[])
        check = {k:v for k,v in ARGS.items() if k not in ("name","table_id")}
        self.assertEqual(self.data(await self.call("check_availability",check))["selected_table_id"],"table_4")
        again = Operation.new(dialog_id="a")
        new = self.data(await self.call("create_reservation",ARGS,again,self.create_grant(again)))
        self.assertNotEqual(new["reservation_id"],rid)
        old_replay = self.data(await self.call("cancel_reservation",{},cancel,grant))
        self.assertTrue(old_replay["replayed"])
        self.assertEqual(old_replay["reservation_id"],rid)
        self.assertEqual(self.active("a")[0]["id"],new["reservation_id"])
        stale = Operation.new(dialog_id="a")
        self.error(await self.call("cancel_reservation",{},stale,self.cancel_grant(stale,rid)),
                   "RESERVATION_CHANGED")
        self.assertEqual(self.active("a")[0]["id"],new["reservation_id"])
        self.assertEqual(self.query("SELECT count(*) AS n FROM reservations WHERE origin='seed' AND status='active'"),[{"n":20}])

    @bounded_async
    async def test_audit_error_before_delivery_and_recovery_of_committed_write(self):
        context = Operation.new(dialog_id="a")
        grant = self.create_grant(context)
        real_write = self.journal.write

        def fail_response(**kwargs):
            if (kwargs["component"] == "mcp" and kwargs["step"] == "response"
                    and kwargs["operation"] == "tools/call"):
                raise JournalUnavailable("synthetic response audit failure")
            return real_write(**kwargs)

        with patch.object(self.journal,"write",side_effect=fail_response):
            with self.assertRaises(Exception):
                await self.call("create_reservation",ARGS,context,grant)
        # SQL commit occurred, but the client did not receive success. Recover
        # only with the same operation, not a second reservation.
        self.assertEqual(len(self.active("a")),1)
        replay = self.data(await self.call("create_reservation",ARGS,context,grant))
        self.assertTrue(replay["replayed"])
        self.assertEqual(len(self.active("a")),1)

    @bounded_async
    async def test_mcp_error_logging_and_secret_redaction(self):
        ctx = Operation.new(dialog_id="a")
        async with self.mcp.connect(ctx) as session:
            self.error(await session.call_tool("create_reservation",{**ARGS,"secret":"known-test-value"}),
                       "INVALID_ARGUMENTS")
        events = [e for e in self.journal.read_events() if e["operation_id"] == ctx.operation_id]
        req = next(e["request"] for e in events if e["component"] == "mcp" and e["operation"] == "tools/call" and e["step"] == "request")
        self.assertEqual(req["params"]["arguments"]["secret"],"[REDACTED]")
        error = next(e for e in events if e["component"] == "mcp" and e["operation"] == "tools/call" and e["step"] == "response")
        self.assertEqual(error["error"]["code"],"INVALID_ARGUMENTS")
        self.assertNotIn("known-test-value",self.cfg.log_path.read_text(encoding="utf-8"))

    @bounded_async
    async def test_database_unavailable_is_error_not_free_schedule(self):
        config = replace(self.cfg,db_path=Path(self.cfg.db_path.parent)/"missing.sqlite3")
        mcp = RestaurantMCP(Database(config,self.journal),lambda:NOW)
        check = {k:v for k,v in ARGS.items() if k not in ("name","table_id")}
        self.error(await self.call("check_availability",check,mcp=mcp),"DB_UNAVAILABLE")
        self.assertFalse(config.db_path.exists())

    @bounded_async
    async def test_application_private_mcp_no_http_routes(self):
        app = create_app(self.cfg)
        async with app.router.lifespan_context(app):
            self.assertIsInstance(app.state.restaurant_mcp,RestaurantMCP)
            async with app.state.restaurant_mcp.connect(Operation.new()) as session:
                self.assertEqual({t.name for t in (await session.list_tools()).tools},TOOLS)
            for path in ("/mcp","/sse","/api/mcp","/api/mcp/tools","/api/reservations"):
                for method in ("GET","POST"):
                    status,_,_=await request(app,path,method)
                    self.assertEqual(status,404)
            status,_,raw=await request(app,"/api/schedule",query=b"weekday=0")
            self.assertEqual(status,200)
            self.assertEqual(json.loads(raw)["data"]["tables"][0]["capacity"],2)


class MigrationTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg=Config(db_path=Path(tmp.name)/"old.sqlite3",log_path=Path(tmp.name)/"events.jsonl")
        self.db=Database(self.cfg,Journal(self.cfg))
        self.ctx=Operation.new()
        with self.db.connection(self.ctx,create=True) as conn:
            with self.db.transaction(conn,self.ctx):
                for sql in SCHEMA:
                    self.db.execute(conn,self.ctx,sql)
                for table in TABLES:
                    self.db.execute(conn,self.ctx,"INSERT INTO restaurant_tables(id,display_number,capacity) VALUES(?,?,?)",table)
                for row in make_seed(STAMP):
                    self.db.execute(conn,self.ctx,INSERT_RESERVATION,row)
                self.db.execute(conn,self.ctx,"INSERT INTO dialogs(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                                ("old","old",STAMP,STAMP))
                self.db.execute(conn,self.ctx,INSERT_RESERVATION,
                                ("table_4",0,18,20,"Старая бронь",2,"active","dialog","old",STAMP,STAMP))
                self.db.execute(conn,self.ctx,"PRAGMA user_version=1")

    def query(self,sql):
        with self.db.connection(self.ctx) as conn:
            return self.db.execute(conn,self.ctx,sql)

    def test_v1_migration_preserves_rows_and_restart(self):
        before=self.query("SELECT * FROM reservations ORDER BY id")
        dialogs=self.query("SELECT * FROM dialogs")
        self.assertEqual(len(before),21)
        self.db.initialize(Operation.new())
        self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":10}])
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"),before)
        self.assertEqual(self.query("SELECT * FROM dialogs"),dialogs)
        self.assertEqual(self.query("SELECT * FROM processed_operations"),[])
        self.assertEqual(self.query("PRAGMA integrity_check"),[{"integrity_check":"ok"}])
        self.assertEqual(self.query("PRAGMA foreign_key_check"),[])
        self.db.initialize(Operation.new())
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"),before)

    def test_failed_migration_rolls_back_without_reset(self):
        before=self.query("SELECT * FROM reservations ORDER BY id")
        self.query("CREATE TABLE processed_operations (bad TEXT)")
        with self.assertRaises(sqlite3.Error):
            self.db.initialize(Operation.new())
        self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":1}])
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"),before)
        self.assertEqual(self.query("PRAGMA foreign_key_check"),[])


class Task11Contract(unittest.TestCase):
    def test_inherits_launch_and_stop(self):
        previous=json.loads((ROOT/".bridge/tasks/task-10/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-11/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":11,"branch":"bridge/task-11","worktree":"task-11"})
        self.assertTrue((ROOT/"backend/__main__.py").is_file())


if __name__ == "__main__":
    unittest.main()
