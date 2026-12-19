"""SQLite data boundary. All SQL goes through the application JSONL audit."""
from contextlib import contextmanager
from datetime import datetime
import sqlite3
import time

from .journal import JournalUnavailable, error_location
from .schema import SCHEMA, SCHEMA_V2, SCHEMA_V3, SCHEMA_V4, SCHEMA_V5, SCHEMA_V6, SCHEMA_V7, SCHEMA_V8, SCHEMA_V9, SCHEMA_V10, DEFAULT_PROMPT, BOOKING_PROMPT, CANCELLATION_PROMPT, DIALOG_PROMPT, SCHEMA_VERSION, TABLES, INSERT_RESERVATION
from .schedule import make_seed, group_day, validate_query


BUSY_MS = 3000
KNOWN_CONSTRAINTS = {"CAPACITY_EXCEEDED", "TABLE_OVERLAP", "SEED_IMMUTABLE", "FIXED_TABLE"}


class DatabaseError(RuntimeError):
    """Safe database configuration/schema error."""


def milliseconds(start):
    return round((time.monotonic() - start) * 1000, 3)


class Database:
    def __init__(self, config, journal):
        self.config = config
        self.journal = journal

    def event(self, context, step, result, **kwargs):
        self.journal.write(level=kwargs.pop("level", "INFO"), component="sql",
                           operation=kwargs.pop("operation", "sqlite"), step=step,
                           context=context, result=result, **kwargs)

    def execute(self, conn, context, sql, params=()):
        """Execute one statement and capture all returned rows or change metadata."""
        start = time.monotonic()
        request = {"sql": sql, "params": list(params)}
        self.event(context, "request", "started", request=request, next_action="execute")
        try:
            cursor = conn.execute(sql, params)
            try:
                rows = [dict(row) for row in cursor.fetchall()] if cursor.description else []
                result = {"rows": rows, "rowcount": cursor.rowcount,
                          "lastrowid": cursor.lastrowid if sql.lstrip().upper().startswith("INSERT ") else None}
            finally:
                cursor.close()
        except sqlite3.Error as exc:
            code = getattr(exc, "sqlite_errorname", "SQLITE_ERROR")
            symptom = str(exc) if str(exc) in KNOWN_CONSTRAINTS else code
            self.event(context, "response", "error", level="ERROR",
                       request=request, duration_ms=milliseconds(start),
                       error={"source": "sqlite", "code": code, "symptom": symptom,
                              "last_step": "execute", "location": error_location(exc)},
                       next_action="rollback_or_stop")
            raise
        self.event(context, "response", "ok", request=request, response=result,
                   duration_ms=milliseconds(start), next_action="continue")
        return rows

    @contextmanager
    def connection(self, context, *, create=False):
        start = time.monotonic()
        self.event(context, "connect", "started", request={"create": create},
                   next_action="open")
        conn = None
        try:
            path = self.config.db_path.resolve()
            if create:
                path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path.as_uri() + ("?mode=rwc" if create else "?mode=rw"),
                                   uri=True, timeout=BUSY_MS / 1000, isolation_level=None)
            conn.row_factory = sqlite3.Row
        except (sqlite3.Error, OSError) as exc:
            self.event(context, "connect", "error", level="ERROR", duration_ms=milliseconds(start),
                       error={"source": "sqlite", "code": getattr(exc, "sqlite_errorname", "DB_OPEN_FAILED"),
                              "symptom": type(exc).__name__, "last_step": "open",
                              "location": error_location(exc)}, next_action="stop")
            raise DatabaseError("Не удалось открыть базу расписания.") from None
        try:
            self.event(context, "connect", "ok", duration_ms=milliseconds(start),
                       response={"sqlite_version": sqlite3.sqlite_version}, next_action="configure")
            if sqlite3.sqlite_version_info < (3, 37, 0):
                raise DatabaseError("Для STRICT-схемы требуется SQLite 3.37 или новее.")
            self.execute(conn, context, "PRAGMA foreign_keys=ON")
            self.execute(conn, context, "PRAGMA synchronous=FULL")
            fk = self.execute(conn, context, "PRAGMA foreign_keys")[0]["foreign_keys"]
            timeout = self.execute(conn, context, "PRAGMA busy_timeout")[0]["timeout"]
            mode = self.execute(conn, context, "PRAGMA journal_mode")[0]["journal_mode"]
            sync = self.execute(conn, context, "PRAGMA synchronous")[0]["synchronous"]
            if fk != 1 or timeout != BUSY_MS or mode.lower() != "delete" or sync != 2:
                raise DatabaseError("Не удалось подтвердить безопасную конфигурацию SQLite.")
            yield conn
        except DatabaseError as exc:
            self.event(context, "connection", "error", level="ERROR",
                       error={"source": "sqlite", "code": "DB_CONFIGURATION_OR_SCHEMA",
                              "symptom": str(exc), "last_step": "configure_or_use"},
                       next_action="stop")
            raise
        finally:
            conn.close()

    @contextmanager
    def transaction(self, conn, context):
        try:
            self.execute(conn, context, "BEGIN IMMEDIATE")
            yield
            self.execute(conn, context, "COMMIT")
        except BaseException:
            if conn.in_transaction:
                try:
                    self.execute(conn, context, "ROLLBACK")
                except JournalUnavailable:
                    # Rollback must not depend on a working audit. The journal
                    # already emitted its CRITICAL fallback. Do not retry COMMIT.
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise
            raise

    def initialize(self, context):
        with self.connection(context, create=True) as conn:
            with self.transaction(conn, context):
                version = self.execute(conn, context, "PRAGMA user_version")[0]["user_version"]
                if version == 0:
                    objects = self.execute(conn, context,
                        "SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")
                    if objects:
                        raise DatabaseError("Неверсионированная непустая БД: автоматическая миграция запрещена.")
                    for sql in SCHEMA:
                        self.execute(conn, context, sql)
                    for row in TABLES:
                        self.execute(conn, context,
                                     "INSERT INTO restaurant_tables(id,display_number,capacity) VALUES(?,?,?)", row)
                    timestamp = datetime.now(self.config.zone).isoformat(timespec="seconds")
                    for row in make_seed(timestamp):
                        self.execute(conn, context, INSERT_RESERVATION, row)
                    self.execute(conn, context, "PRAGMA user_version=1")
                    version = 1
                if version == 1:
                    for sql in SCHEMA_V2:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "PRAGMA user_version=2")
                    version = 2
                if version == 2:
                    for sql in SCHEMA_V3:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "PRAGMA user_version=3")
                    version = 3
                if version == 3:
                    for sql in SCHEMA_V4:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "INSERT INTO agent_prompt(id,text) VALUES(1,?)", (DEFAULT_PROMPT,))
                    self.execute(conn, context, "PRAGMA user_version=4")
                    version = 4
                if version == 4:
                    for sql in SCHEMA_V5:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "UPDATE agent_prompt SET text=? WHERE id=1 AND text=?", (BOOKING_PROMPT,DEFAULT_PROMPT))
                    self.execute(conn, context, "PRAGMA user_version=5")
                    version = 5
                if version == 5:
                    for sql in SCHEMA_V6:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "PRAGMA user_version=6")
                    version = 6
                if version == 6:
                    for sql in SCHEMA_V7:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "PRAGMA user_version=7")
                    version = 7
                if version == 7:
                    for sql in SCHEMA_V8:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "PRAGMA user_version=8")
                    version = 8
                if version == 8:
                    for sql in SCHEMA_V9:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "PRAGMA user_version=9")
                    version = 9
                if version == 9:
                    for sql in SCHEMA_V10:
                        self.execute(conn, context, sql)
                    self.execute(conn, context, "PRAGMA user_version=10")
                    version = 10
                if version != SCHEMA_VERSION:
                    raise DatabaseError("Неподдерживаемая версия схемы; данные не изменены.")
                self.execute(conn, context,
                    "SELECT operation_id,kind,dialog_id,reservation_id,payload_json,result_json,created_at FROM processed_operations LIMIT 0")
                if len(self.execute(conn, context, "SELECT instance_id,key_cipher,stt,llm,tts FROM settings WHERE id=1")) != 1:
                    raise DatabaseError("Строка настроек отсутствует; сброс запрещён.")
                self.execute(conn, context, "SELECT call_id,cost_rub FROM usage_events LIMIT 0")
                if len(self.execute(conn, context, "SELECT text FROM agent_prompt WHERE id=1")) != 1:
                    raise DatabaseError("Глобальный промпт отсутствует; сброс запрещён.")
                # Only the previous exact factory prompt changes; custom text survives.
                self.execute(conn, context, "UPDATE agent_prompt SET text=? WHERE id=1 AND text=?", (CANCELLATION_PROMPT,BOOKING_PROMPT))
                self.execute(conn, context, "UPDATE agent_prompt SET text=? WHERE id=1 AND text=?", (DIALOG_PROMPT,CANCELLATION_PROMPT))
                self.execute(conn, context, "SELECT dialog_id,slots_json,day_reference,availability_checked FROM dialog_context LIMIT 0")
                self.execute(conn, context, "SELECT turn_id,dialog_id,user_text,reply_text,state,error_code FROM dialog_turns LIMIT 0")
                self.execute(conn, context, "SELECT dialog_id,proposal_id,arguments_json,day_reference,expires_at FROM booking_proposals LIMIT 0")
                # An interrupted confirmation must never automatically execute.
                self.execute(conn, context, "DELETE FROM booking_proposals WHERE dialog_id IN (SELECT dialog_id FROM dialog_turns WHERE state='pending')")
                # One application process. A prior interrupted HTTP turn is not
                # resumed automatically; its user text and recorded costs survive.
                self.execute(conn, context, "UPDATE dialog_turns SET state='error',error_code='TURN_INTERRUPTED' WHERE state='pending'")
                expected = [{"id": t[0], "display_number": t[1], "capacity": t[2]} for t in TABLES]
                actual = self.execute(conn, context,
                    "SELECT id,display_number,capacity FROM restaurant_tables ORDER BY capacity")
                if actual != expected:
                    raise DatabaseError("Нарушена конфигурация столиков; автоматический сброс запрещён.")
                if self.execute(conn, context, "PRAGMA foreign_key_check"):
                    raise DatabaseError("Обнаружены нарушения внешних ключей.")
                if self.execute(conn, context, "PRAGMA quick_check") != [{"quick_check": "ok"}]:
                    raise DatabaseError("Проверка целостности SQLite не пройдена.")
        self.event(context, "schema_ready", "ok", operation="initialize",
                   response={"schema_version": SCHEMA_VERSION}, next_action="serve")

    def day_schedule(self, context, weekday, guests=None, start=None, end=None):
        validate_query(weekday, guests, start, end)
        with self.connection(context) as conn:
            rows = self.execute(conn, context, """SELECT t.id AS table_id, t.display_number, t.capacity,
                    r.start_hour, r.end_hour
                FROM restaurant_tables t LEFT JOIN reservations r
                  ON r.table_id=t.id AND r.weekday=? AND r.status='active'
                ORDER BY t.capacity,r.start_hour,r.end_hour""", (weekday,))
        return group_day(rows, weekday, guests, start, end)
