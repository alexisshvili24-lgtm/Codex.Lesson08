"""Internal booking business boundary. No HTTP, LLM or network calls.

The caller supplies a trusted dialog/operation context and a write grant after
the actual user action. A tool argument cannot manufacture that permission.
"""
from dataclasses import dataclass
from datetime import datetime
import json
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .database import DatabaseError
from .journal import JournalUnavailable
from .schedule import ScheduleInputError, ensure_future, validate_interval, relative_weekday
from .schema import INSERT_RESERVATION, EMPTY_DIALOG_SLOTS


class ToolFailure(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DayArgs(NoArgs):
    weekday: int = Field(ge=0, le=6)


class AvailabilityArgs(DayArgs):
    day_offset: int = Field(ge=0, le=7)
    guests: int = Field(ge=1, le=1000000)
    start_hour: int = Field(ge=12, le=23)
    end_hour: int = Field(ge=13, le=24)


class ProposalArgs(AvailabilityArgs):
    name: str | None = Field(min_length=1, max_length=200)
    table_id: Literal["table_2", "table_4", "table_10"]

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if value is None:
            return None
        value = value.strip()
        if not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("Invalid name")
        return value


class CreateArgs(ProposalArgs):
    name: str = Field(min_length=1, max_length=200)


class CancelArgs(NoArgs):
    weekday: int | None = Field(default=None, ge=0, le=6)
    start_hour: int | None = Field(default=None, ge=12, le=23)
    end_hour: int | None = Field(default=None, ge=13, le=24)


TOOL_MODELS = {
    "get_restaurant_info": NoArgs,
    "get_day_schedule": DayArgs,
    "check_availability": AvailabilityArgs,
    "create_reservation": CreateArgs,
    "cancel_reservation": CancelArgs,
}
TOOL_DESCRIPTIONS = {
    "get_restaurant_info": "Restaurant opening hours and table capacities.",
    "get_day_schedule": "Active bookings and busy intervals for a weekday (Monday=0).",
    "check_availability": "Available tables for an exact future hourly interval and guest count; day_offset is days from today in Yekaterinburg (0..7).",
    "create_reservation": "Create the exact confirmed booking, using a trusted backend write grant, not model-supplied confirmation.",
    "cancel_reservation": "Cancel the active booking of the current trusted dialog following an explicit user request.",
}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def parse_args(tool, arguments):
    model = TOOL_MODELS.get(tool)
    if model is None:
        raise ToolFailure("UNKNOWN_TOOL", "Инструмент не разрешён.")
    try:
        return model.model_validate(arguments)
    except ValidationError:
        # Never echo arbitrary untrusted values or Pydantic's raw exceptions.
        raise ToolFailure("INVALID_ARGUMENTS", "Проверьте обязательные поля, типы и диапазоны.") from None


@dataclass(frozen=True)
class WriteGrant:
    """Trusted, immutable authorization supplied by the backend, never MCP args.

    Stage 3 tests supply explicit trusted grants. Stage 6/7 will connect these
    to saved user-confirmation/cancellation state; the model cannot construct
    a grant through its tools. Expiry is rechecked at execution, not on replay.
    """
    kind: str
    operation_id: str
    dialog_id: str
    arguments_json: str
    expires_at: datetime
    reservation_id: int | None = None
    proposal_id: str | None = None

    @classmethod
    def confirmed_create(cls, context, arguments, expires_at, proposal_id=None):
        return cls._from_action("create_reservation", context, arguments, expires_at, proposal_id=proposal_id)

    @classmethod
    def explicit_cancel(cls, context, arguments, expires_at, reservation_id):
        if type(reservation_id) is not int or reservation_id < 1:
            raise ValueError("Expected active reservation id required")
        return cls._from_action("cancel_reservation", context, arguments, expires_at, reservation_id)

    @classmethod
    def _from_action(cls, kind, context, arguments, expires_at, reservation_id=None, proposal_id=None):
        if not context.dialog_id or not context.operation_id:
            raise ValueError("Trusted operation and dialog required")
        if expires_at.tzinfo is None or expires_at.utcoffset() is None:
            raise ValueError("Timezone-aware expiry required")
        data = parse_args(kind, arguments).model_dump(mode="json")
        return cls(kind, context.operation_id, context.dialog_id,
                   canonical(data), expires_at, reservation_id, proposal_id)


class BookingTools:
    def __init__(self, database, clock=None):
        self.db = database
        self.clock = clock or (lambda: datetime.now(database.config.zone))

    def invoke(self, context, tool, arguments, grant=None):
        args = parse_args(tool, arguments)
        if tool == "get_restaurant_info":
            with self.db.connection(context) as conn:
                tables = self.db.execute(conn, context,
                    "SELECT id AS table_id,display_number AS number,capacity FROM restaurant_tables ORDER BY capacity")
            return {"open_hour": 12, "close_hour": 24, "timezone": self.db.config.zone_name, "tables": tables}
        if tool == "get_day_schedule":
            # Use the same audited snapshot for intervals and active booking rows.
            with self.db.connection(context) as conn:
                bookings = self.db.execute(conn, context,
                    """SELECT id,table_id,weekday,start_hour,end_hour,guests,origin,status
                       FROM reservations WHERE weekday=? AND status='active'
                       ORDER BY table_id,start_hour,id""", (args.weekday,))
            return {"weekday": args.weekday, "open_hour": 12, "close_hour": 24,
                    "reservations": bookings}
        if tool == "check_availability":
            self._future(args, self.clock())
            data = self.db.day_schedule(context, args.weekday, args.guests, args.start_hour, args.end_hour)
            data["available_table_ids"] = [t["table_id"] for t in data["tables"] if t["available"]]
            return data
        # Both write tools require a trusted scope, never an id/flag chosen by the model.
        return self._write(context, tool, args, grant)

    def _future(self, args, now):
        try:
            validate_interval(args.start_hour, args.end_hour)
            if relative_weekday(now, args.day_offset) != args.weekday:
                raise ScheduleInputError("День недели не соответствует сдвигу.")
            ensure_future(now, args.day_offset, args.start_hour)
        except ScheduleInputError as exc:
            raise ToolFailure("INVALID_TIME", str(exc)) from None

    def _write(self, context, tool, args, grant):
        if not context.dialog_id or not context.operation_id:
            raise ToolFailure("DIALOG_REQUIRED", "Не задан текущий диалог.")
        payload = canonical(args.model_dump(mode="json"))
        if (not isinstance(grant, WriteGrant) or grant.kind != tool
                or grant.dialog_id != context.dialog_id
                or grant.operation_id != context.operation_id
                or grant.arguments_json != payload):
            raise ToolFailure("WRITE_NOT_AUTHORIZED", "Нет подтверждения именно этой операции.")
        if tool == "cancel_reservation" and (type(grant.reservation_id) is not int or grant.reservation_id < 1):
            raise ToolFailure("WRITE_NOT_AUTHORIZED", "Не определена отменяемая бронь.")

        # Include the target reservation for a cancellation: a delayed replay
        # must not cancel a newer active booking in the same dialog.
        fingerprint = canonical({"arguments": args.model_dump(mode="json"),
                                 "reservation_id": grant.reservation_id})
        with self.db.connection(context) as conn:
            with self.db.transaction(conn, context):
                prior = self.db.execute(conn, context,
                    """SELECT kind,dialog_id,payload_json,result_json FROM processed_operations
                       WHERE operation_id=?""", (context.operation_id,))
                if prior:
                    item = prior[0]
                    if (item["kind"], item["dialog_id"], item["payload_json"]) != (tool, context.dialog_id, fingerprint):
                        raise ToolFailure("IDEMPOTENCY_CONFLICT", "Идентификатор уже использован для другой операции.")
                    return {**json.loads(item["result_json"]), "replayed": True}
                now = self.clock()
                if grant.expires_at <= now:
                    raise ToolFailure("CONFIRMATION_EXPIRED", "Подтверждение устарело.")
                if not self.db.execute(conn, context, "SELECT id FROM visible_dialogs WHERE id=?", (context.dialog_id,)):
                    raise ToolFailure("DIALOG_NOT_FOUND", "Текущий диалог не найден.")
                stamp = now.astimezone(self.db.config.zone).isoformat(timespec="seconds")
                if tool == "create_reservation":
                    if grant.proposal_id is not None:
                        proposal = self.db.execute(conn, context,
                            """SELECT arguments_json,day_reference,expires_at FROM booking_proposals
                               WHERE dialog_id=? AND proposal_id=?""", (context.dialog_id,grant.proposal_id))
                        # The trusted grant can supply a name for an unnamed offer.
                        # Every other argument must match the persisted offer.
                        unnamed_payload = canonical({**args.model_dump(mode="json"), "name": None})
                        if (not proposal or proposal[0]["arguments_json"] not in (payload, unnamed_payload)
                                or proposal[0]["day_reference"]!=now.astimezone(self.db.config.zone).date().isoformat()
                                or datetime.fromisoformat(proposal[0]["expires_at"])!=grant.expires_at):
                            raise ToolFailure("CONFIRMATION_CHANGED","Предложение изменилось или устарело; подтвердите новое.")
                    data = self._create(conn, context, args, now, stamp)
                    if grant.proposal_id is not None:
                        self.db.execute(conn,context,"DELETE FROM booking_proposals WHERE dialog_id=? AND proposal_id=?",
                                        (context.dialog_id,grant.proposal_id))
                else:
                    data = self._cancel(conn, context, args, grant.reservation_id, stamp)
                self.db.execute(conn, context,
                    """INSERT INTO processed_operations(operation_id,kind,dialog_id,reservation_id,payload_json,result_json,created_at)
                       VALUES(?,?,?,?,?,?,?)""",
                    (context.operation_id, tool, context.dialog_id, data["reservation_id"],
                     fingerprint, canonical(data), stamp))
                return {**data, "replayed": False}

    def _create(self, conn, context, args, now, stamp):
        self._future(args, now)
        if args.guests > 10:
            raise ToolFailure("NO_AVAILABILITY", "Нет столика такой вместимости.")
        active = self.db.execute(conn, context,
            "SELECT id FROM reservations WHERE dialog_id=? AND status='active'", (context.dialog_id,))
        if active:
            raise ToolFailure("ACTIVE_RESERVATION_EXISTS", "В диалоге уже есть активная бронь.")
        # Select inside BEGIN IMMEDIATE; DB triggers remain a second line of defence.
        rows = self.db.execute(conn, context,
            """SELECT t.id AS table_id FROM restaurant_tables t WHERE t.capacity>=?
               AND NOT EXISTS (SELECT 1 FROM reservations r WHERE r.table_id=t.id
                   AND r.weekday=? AND r.status='active' AND ? < r.end_hour AND ? > r.start_hour)
               ORDER BY t.capacity""", (args.guests, args.weekday, args.start_hour, args.end_hour))
        if not rows:
            raise ToolFailure("NO_AVAILABILITY", "На этот интервал свободных подходящих столиков нет.")
        if rows[0]["table_id"] != args.table_id:
            raise ToolFailure("AVAILABILITY_CHANGED", "Расписание изменилось; требуется новое подтверждение.")
        self.db.execute(conn, context, INSERT_RESERVATION,
            (args.table_id, args.weekday, args.start_hour, args.end_hour, args.name, args.guests,
             "active", "dialog", context.dialog_id, stamp, stamp))
        row = self.db.execute(conn, context,
            """SELECT id,table_id,weekday,start_hour,end_hour,name,guests,status
               FROM reservations WHERE dialog_id=? AND status='active'""", (context.dialog_id,))[0]
        self.db.execute(conn, context, "UPDATE dialogs SET updated_at=? WHERE id=?", (stamp, context.dialog_id))
        return {"reservation_id": row.pop("id"), **row}

    def _cancel(self, conn, context, args, expected_id, stamp):
        rows = self.db.execute(conn, context,
            """SELECT id,table_id,weekday,start_hour,end_hour,name,guests,status FROM reservations
               WHERE dialog_id=? AND origin='dialog' AND status='active'""", (context.dialog_id,))
        if not rows:
            raise ToolFailure("RESERVATION_NOT_FOUND", "Активная бронь текущего диалога не найдена.")
        row = rows[0]
        if row["id"] != expected_id:
            raise ToolFailure("RESERVATION_CHANGED", "Активная бронь изменилась.")
        for field in ("weekday", "start_hour", "end_hour"):
            expected = getattr(args, field)
            if expected is not None and expected != row[field]:
                raise ToolFailure("CANCEL_MISMATCH", "Названный день или время не совпадает с бронью.")
        self.db.execute(conn, context,
            """UPDATE reservations SET status='cancelled',updated_at=?
               WHERE id=? AND dialog_id=? AND origin='dialog' AND status='active'""",
            (stamp, expected_id, context.dialog_id))
        updated = self.db.execute(conn, context,
            "SELECT status FROM reservations WHERE id=?", (expected_id,))
        if updated != [{"status": "cancelled"}]:
            raise DatabaseError("Не удалось подтвердить отмену.")
        self.db.execute(conn, context, "UPDATE dialogs SET updated_at=? WHERE id=?", (stamp, context.dialog_id))
        # Reset the trusted dialog context and any proposal in the very same
        # transaction as the booking status and processed_operations record.
        # This remains true if the final LLM answer or client delivery fails.
        slots={**EMPTY_DIALOG_SLOTS,"name":row["name"]}
        self.db.execute(conn,context,"""INSERT INTO dialog_context(dialog_id,slots_json,day_reference,availability_checked)
            VALUES(?,?,NULL,0) ON CONFLICT(dialog_id) DO UPDATE SET
            slots_json=excluded.slots_json,day_reference=NULL,availability_checked=0""",
            (context.dialog_id,canonical(slots)))
        self.db.execute(conn,context,"DELETE FROM booking_proposals WHERE dialog_id=?",(context.dialog_id,))
        row["status"] = "cancelled"
        return {"reservation_id": row.pop("id"), **row}
