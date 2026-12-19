"""Stage-2 isolated tests; TESTER executes these, never against a working DB."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sqlite3
import unittest

from backend.config import Config, ROOT
from backend.contracts import Operation
from backend.database import Database, DatabaseError
from backend.journal import Journal, JournalUnavailable
from backend.main import create_app
from backend.schedule import (ScheduleInputError, ensure_future, make_seed, normalize_hour,
                              relative_weekday, validate_interval, overlaps)
from backend.schema import INSERT_RESERVATION
from test_backend import bounded_async, request

STAMP = "2026-12-04T12:00:00+05:00"


class RulesTests(unittest.TestCase):
    def test_seed_profile(self):
        rows = make_seed(STAMP)
        self.assertEqual(len(rows), 20)
        self.assertEqual(sum(r[3]-r[2] for r in rows), 76)
        self.assertEqual(set(r[1] for r in rows), set(range(7)))
        self.assertEqual(len(set(r[0] for r in rows)), 3)
        lengths = [r[3]-r[2] for r in rows]
        self.assertEqual((lengths.count(1), lengths.count(12)), (1, 1))
        self.assertTrue(all(2 <= n <= 6 for n in lengths if n not in (1,12)))
        for i, a in enumerate(rows):
            for b in rows[i+1:]:
                self.assertFalse(a[1] == b[1] and overlaps(a[2], a[3], b[2], b[3]))

    def test_clock_and_interval(self):
        # UTC Saturday 20:00 -> Sunday 01:00 in Yekaterinburg.
        sunday = datetime(2026, 12, 5, 20, tzinfo=timezone.utc)
        self.assertEqual(relative_weekday(sunday, 1), 0)
        tuesday = datetime(2026, 12, 8, 8, tzinfo=timezone.utc)
        self.assertEqual(relative_weekday(tuesday, 1), 2)
        afternoon = datetime(2026, 12, 8, 12, 15, tzinfo=timezone.utc)
        self.assertEqual(normalize_hour("17:15"), 17)
        self.assertEqual(normalize_hour("24:00", ending=True), 24)
        with self.assertRaises(ScheduleInputError):
            ensure_future(afternoon, 0, 17)
        self.assertEqual(ensure_future(afternoon, 0, 18), 1)
        self.assertEqual(ensure_future(afternoon, 7, 17), 1)
        validate_interval(23, 24)
        for start,end in ((23,1),(17,17),(11,12),(24,25),(17.5,19)):
            with self.assertRaises(ScheduleInputError):
                validate_interval(start,end)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.cfg = Config(db_path=root / "restaurant.sqlite3", log_path=root / "events.jsonl")
        self.journal = Journal(self.cfg)
        self.db = Database(self.cfg, self.journal)
        self.ctx = Operation.new()
        self.db.initialize(self.ctx)

    def query(self, sql, params=()):
        with self.db.connection(self.ctx) as conn:
            return self.db.execute(conn, self.ctx, sql, params)

    def insert(self, conn, dialog, table, day, start, end, guests=1, status="active"):
        self.db.execute(conn, self.ctx, INSERT_RESERVATION,
                        (table,day,start,end,"Тест",guests,status,"dialog",dialog,STAMP,STAMP))

    def dialog(self, conn, id):
        self.db.execute(conn, self.ctx, "INSERT INTO dialogs(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                        (id,id,STAMP,STAMP))

    def test_persistence_and_schema(self):
        before = self.query("SELECT * FROM reservations ORDER BY id")
        self.assertEqual(len(before), 20)
        self.assertEqual(sum(r["end_hour"]-r["start_hour"] for r in before),76)
        self.assertEqual(self.query("PRAGMA user_version"), [{"user_version":10}])
        self.assertEqual(self.query("PRAGMA foreign_keys"), [{"foreign_keys":1}])
        self.assertEqual(self.query("PRAGMA busy_timeout"), [{"timeout":3000}])
        self.assertEqual(self.query("PRAGMA journal_mode"), [{"journal_mode":"delete"}])
        self.assertEqual(self.query("PRAGMA synchronous"), [{"synchronous":2}])
        self.assertEqual(self.query("PRAGMA integrity_check"), [{"integrity_check":"ok"}])
        self.assertEqual(self.query("PRAGMA foreign_key_check"), [])
        Database(self.cfg, self.journal).initialize(Operation.new())
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"), before)

    def test_read_all_days_and_capacity(self):
        for day in range(7):
            data = self.db.day_schedule(self.ctx, day)
            self.assertEqual([t["capacity"] for t in data["tables"]], [2,4,10])
            self.assertIsNone(data["selected_table_id"])
            self.assertTrue(all(t["available"] is None for t in data["tables"]))
        self.assertEqual([t["capacity"] for t in self.db.day_schedule(self.ctx,2,4)["tables"]],[4,10])
        self.assertEqual([t["capacity"] for t in self.db.day_schedule(self.ctx,4,8)["tables"]],[10])
        self.assertEqual(self.db.day_schedule(self.ctx,4,11)["tables"],[])
        # Seed day 0 has table_2 occupied all day, other two free.
        self.assertEqual(self.db.day_schedule(self.ctx,0,2,18,20)["selected_table_id"],"table_4")
        self.assertEqual(self.db.day_schedule(self.ctx,0,5,18,20)["selected_table_id"],"table_10")

    def test_constraints_and_rollback(self):
        with self.db.connection(self.ctx) as conn:
            with self.db.transaction(conn,self.ctx):
                self.dialog(conn,"a")
                self.dialog(conn,"b")
                self.insert(conn,"a","table_4",0,18,20,4)
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.transaction(conn,self.ctx):
                    self.insert(conn,"b","table_4",0,19,21)
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.transaction(conn,self.ctx):
                    self.insert(conn,"a","table_10",0,18,20)
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.transaction(conn,self.ctx):
                    self.insert(conn,"b","table_4",0,20,21,5)
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.transaction(conn,self.ctx):
                    self.insert(conn,"missing","table_10",0,20,21)
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.transaction(conn,self.ctx):
                    self.insert(conn,"b","table_10",7,20,21)
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.transaction(conn,self.ctx):
                    self.insert(conn,"b","table_10",0,20,20)
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.transaction(conn,self.ctx):
                    self.db.execute(conn,self.ctx,"UPDATE reservations SET status='cancelled' WHERE origin='seed'")
        self.assertEqual(len(self.query("SELECT id FROM reservations WHERE origin='dialog'")),1)
        self.assertEqual(self.query("PRAGMA foreign_key_check"),[])

    def test_parallel_tables_adjacent_and_cancelled(self):
        with self.db.connection(self.ctx) as conn:
            with self.db.transaction(conn,self.ctx):
                for id in ("a","b","c","d"):
                    self.dialog(conn,id)
                self.insert(conn,"a","table_4",0,18,20)
                self.insert(conn,"b","table_10",0,18,20)
                self.insert(conn,"c","table_4",0,20,22)
                self.insert(conn,"d","table_10",0,18,20,status="cancelled")
        self.assertIsNone(self.db.day_schedule(self.ctx,0,2,18,20)["selected_table_id"])
        self.assertEqual(self.db.day_schedule(self.ctx,0,2,20,22)["selected_table_id"],"table_10")
        self.assertEqual(self.db.day_schedule(self.ctx,0,2,22,23)["selected_table_id"],"table_4")
        Database(self.cfg,self.journal).initialize(Operation.new())
        self.assertEqual(len(self.query("SELECT id FROM reservations WHERE origin='dialog'")),4)

    def test_concurrent_writers(self):
        with self.db.connection(self.ctx) as conn:
            with self.db.transaction(conn,self.ctx):
                self.dialog(conn,"a")
                self.dialog(conn,"b")
        def attempt(dialog):
            ctx = Operation.new(dialog_id=dialog)
            try:
                with self.db.connection(ctx) as conn:
                    with self.db.transaction(conn,ctx):
                        self.db.execute(conn,ctx,INSERT_RESERVATION,
                            ("table_10",0,18,20,"Тест",1,"active","dialog",dialog,STAMP,STAMP))
                return "ok"
            except sqlite3.IntegrityError:
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt,("a","b"))),["conflict","ok"])
        self.assertEqual(len(self.query("SELECT id FROM reservations WHERE origin='dialog'")),1)

    def test_failed_transaction_not_persisted(self):
        with self.db.connection(self.ctx) as conn:
            with self.assertRaises(RuntimeError):
                with self.db.transaction(conn,self.ctx):
                    self.dialog(conn,"rollback")
                    raise RuntimeError("controlled failure")
        self.assertEqual(self.query("SELECT id FROM dialogs WHERE id=?",("rollback",)),[])
        self.assertTrue(any(e.get("request",{}).get("sql")=="ROLLBACK"
                            for e in self.journal.read_events() if isinstance(e.get("request"),dict)))

    def test_unknown_version_no_reset(self):
        with self.db.connection(self.ctx) as conn:
            self.db.execute(conn,self.ctx,"PRAGMA user_version=99")
        before = self.query("SELECT * FROM reservations ORDER BY id")
        with self.assertRaises(DatabaseError):
            self.db.initialize(Operation.new())
        self.assertEqual(self.query("PRAGMA user_version"),[{"user_version":109}])
        self.assertEqual(self.query("SELECT * FROM reservations ORDER BY id"),before)

    def test_sql_log_correlation_and_parameterization(self):
        ctx = Operation.new()
        self.db.day_schedule(ctx,2,4,18,20)
        events = [e for e in self.journal.read_events() if e["operation_id"]==ctx.operation_id]
        rows = [e for e in events if e["step"]=="response" and e["request"]["sql"].lstrip().startswith("SELECT")]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["request"]["params"],[2])
        self.assertIn("r.weekday=?",rows[0]["request"]["sql"])
        self.assertTrue(rows[0]["response"]["rows"])
        self.assertGreaterEqual(rows[0]["duration_ms"],0)
        self.assertTrue(all(e["component"]=="sql" and e["timestamp"].endswith("+05:00") for e in events))

    def test_journal_failure_prevents_write(self):
        bad = Path(self.tmp.name)/"directory"
        bad.mkdir()
        broken = Database(replace(self.cfg,log_path=bad),Journal(replace(self.cfg,log_path=bad)))
        with self.assertRaises(JournalUnavailable):
            broken.initialize(Operation.new())
        self.assertEqual(len(self.query("SELECT id FROM reservations")),20)

    def test_unversioned_nonempty_database_preserved(self):
        path = Path(self.tmp.name)/"other.sqlite3"
        cfg = replace(self.cfg,db_path=path)
        db = Database(cfg,self.journal)
        with db.connection(self.ctx,create=True) as conn:
            db.execute(conn,self.ctx,"CREATE TABLE unknown_data (value TEXT)")
            db.execute(conn,self.ctx,"INSERT INTO unknown_data VALUES (?)",("keep",))
        with self.assertRaises(DatabaseError):
            db.initialize(self.ctx)
        with db.connection(self.ctx) as conn:
            self.assertEqual(db.execute(conn,self.ctx,"SELECT value FROM unknown_data"),[{"value":"keep"}])


class ScheduleAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.cfg = Config(db_path=root/"restaurant.sqlite3",log_path=root/"events.jsonl")
        self.app = create_app(self.cfg)

    @bounded_async
    async def test_schedule_api_and_sql_audit(self):
        async with self.app.router.lifespan_context(self.app):
            status,headers,raw = await request(self.app,"/api/schedule",query=b"weekday=0&guests=2&start_hour=18&end_hour=20")
            self.assertEqual(status,200)
            result=json.loads(raw)
            self.assertEqual(result["data"]["selected_table_id"],"table_4")
            self.assertEqual(headers[b"x-operation-id"].decode(),result["operation_id"])
            events=[e for e in self.app.state.journal.read_events() if e["operation_id"]==result["operation_id"]]
            self.assertEqual((events[0]["component"],events[-1]["component"]),("http","http"))
            self.assertTrue(any(e["component"]=="sql" and e["step"]=="response" for e in events))
            self.assertTrue(all(e["component"] in ("http","sql") for e in events))

    @bounded_async
    async def test_invalid_queries_and_no_write_or_file_route(self):
        async with self.app.router.lifespan_context(self.app):
            for query in (b"weekday=7",b"weekday=0%20OR%201=1",b"weekday=0&guests=0",
                          b"weekday=0&start_hour=18",b"weekday=0&start_hour=19&end_hour=18"):
                status,_,raw=await request(self.app,"/api/schedule",query=query)
                self.assertEqual(status,422)
                self.assertFalse(json.loads(raw)["ok"])
            status,_,_=await request(self.app,"/api/schedule","POST",query=b"weekday=0")
            self.assertEqual(status,405)
            status,_,_=await request(self.app,"/data/restaurant.sqlite3")
            self.assertEqual(status,404)

    @bounded_async
    async def test_database_unavailable_is_not_empty_schedule(self):
        # No lifespan here: the configured file does not exist. Read-only
        # operation must not create a replacement DB or claim free tables.
        status,_,raw=await request(self.app,"/api/schedule",query=b"weekday=0")
        self.assertEqual(status,503)
        self.assertEqual(json.loads(raw)["error"]["code"],"DB_UNAVAILABLE")
        self.assertFalse(self.cfg.db_path.exists())


class Task10Contract(unittest.TestCase):
    def test_inherits_launch_and_stop(self):
        tasks=ROOT/".bridge/tasks"
        previous=json.loads((tasks/"task-8/run.json").read_text(encoding="utf-8"))
        current=json.loads((tasks/"task-10/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":10,"branch":"bridge/task-10","worktree":"task-10"})
        self.assertTrue((ROOT/"backend/__main__.py").is_file())


if __name__=="__main__":
    unittest.main()
