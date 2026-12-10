"""Audited storage for the stage-5 chat. No network or provider dependency."""
from datetime import datetime, date
from decimal import Decimal, localcontext
import json
from uuid import uuid4

from .settings import SettingsError
from .schedule import ensure_future, ScheduleInputError

EMPTY = {"name":None,"guests":None,"weekday":None,"day_offset":None,
         "start_hour":None,"end_hour":None,"duration_hours":None}


class DialogStore:
    def __init__(self,db):
        self.db=db

    def now(self):
        return datetime.now(self.db.config.zone)

    def stamp(self):
        return self.now().isoformat(timespec="microseconds")

    def get_prompt(self,ctx):
        with self.db.connection(ctx) as conn:
            return self.db.execute(conn,ctx,"SELECT text FROM agent_prompt WHERE id=1")[0]["text"]

    def set_prompt(self,ctx,text):
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                self.db.execute(conn,ctx,"UPDATE agent_prompt SET text=? WHERE id=1",(text,))
        return {"text":text}

    def list(self,ctx):
        with self.db.connection(ctx) as conn:
            return self.db.execute(conn,ctx,"SELECT id,title,created_at,updated_at FROM dialogs ORDER BY updated_at DESC,id")

    def create(self,ctx):
        ident=uuid4().hex
        stamp=self.stamp()
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                self.db.execute(conn,ctx,"INSERT INTO dialogs(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                                (ident,"Новый диалог",stamp,stamp))
        return self.get(ctx,ident)

    def costs(self,ctx,ident):
        with self.db.connection(ctx) as conn:
            rows=self.db.execute(conn,ctx,"SELECT cost_status,cost_rub FROM usage_events WHERE dialog_id=?",(ident,))
        with localcontext() as dc:
            dc.prec=128
            actual=sum((Decimal(r["cost_rub"]) for r in rows if r["cost_status"]=="actual"),Decimal(0))
            estimate=sum((Decimal(r["cost_rub"]) for r in rows if r["cost_status"]=="estimated"),Decimal(0))
            return {"actual_rub":format(actual,"f"),"estimated_rub":format(estimate,"f"),
                    "total_rub":format(actual+estimate,"f"),
                    "unknown_count":sum(r["cost_status"]=="unknown" for r in rows),"count":len(rows)}

    def get(self,ctx,ident):
        with self.db.connection(ctx) as conn:
            dialog=self.db.execute(conn,ctx,"SELECT id,title,created_at,updated_at FROM dialogs WHERE id=?",(ident,))
            if not dialog:
                raise SettingsError("DIALOG_NOT_FOUND","Диалог не найден.",404)
            rows=self.db.execute(conn,ctx,"SELECT slots_json,day_reference,availability_checked FROM dialog_context WHERE dialog_id=?",(ident,))
            slots=json.loads(rows[0]["slots_json"]) if rows else dict(EMPTY)
            today=self.now().date()
            checked=False
            if rows and rows[0]["day_reference"] and slots["day_offset"] is not None:
                offset=slots["day_offset"]-(today-date.fromisoformat(rows[0]["day_reference"])).days
                if 0<=offset<=7:
                    slots["day_offset"]=offset
                    # Never display a stale assertion of availability after restart/day change.
                    checked=bool(rows[0]["availability_checked"]) and rows[0]["day_reference"]==today.isoformat()
                    if checked:
                        try:
                            ensure_future(self.now(),offset,slots["start_hour"])
                        except ScheduleInputError:
                            checked=False
                else:
                    slots["weekday"]=slots["day_offset"]=None
            turns=self.db.execute(conn,ctx,"SELECT turn_id,user_text,reply_text,state,error_code FROM dialog_turns WHERE dialog_id=? ORDER BY created_at,rowid",(ident,))
            active=self.db.execute(conn,ctx,"SELECT id AS reservation_id,table_id,weekday,start_hour,end_hour,name,guests,status FROM reservations WHERE dialog_id=? AND status='active'",(ident,))
        return {**dialog[0],"slots":slots,"availability_checked":checked,"turns":turns,
                "reservation":active[0] if active else None,"costs":self.costs(ctx,ident)}

    def begin(self,ctx,text):
        stamp=self.stamp()
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                if not self.db.execute(conn,ctx,"SELECT id FROM dialogs WHERE id=?",(ctx.dialog_id,)):
                    raise SettingsError("DIALOG_NOT_FOUND","Диалог не найден.",404)
                if self.db.execute(conn,ctx,"SELECT turn_id FROM dialog_turns WHERE turn_id=?",(ctx.turn_id,)) or self.db.execute(conn,ctx,"SELECT call_id FROM usage_events WHERE operation_id=? LIMIT 1",(ctx.operation_id,)):
                    raise SettingsError("TURN_REPLAY","Эта реплика уже принята. Откройте сохранённый диалог.",409)
                if self.db.execute(conn,ctx,"SELECT turn_id FROM dialog_turns WHERE dialog_id=? AND state='pending'",(ctx.dialog_id,)):
                    raise SettingsError("TURN_BUSY","Предыдущая реплика ещё обрабатывается.",409)
                self.db.execute(conn,ctx,"INSERT INTO dialog_turns(turn_id,dialog_id,user_text,state,created_at) VALUES(?,?,?,'pending',?)",
                                (ctx.turn_id,ctx.dialog_id,text,stamp))
                self.db.execute(conn,ctx,"UPDATE dialogs SET title=CASE WHEN title='Новый диалог' THEN ? ELSE title END,updated_at=? WHERE id=?",
                                (text[:80],stamp,ctx.dialog_id))

    def finish(self,ctx,reply,slots,checked,reference):
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                if self.db.execute(conn,ctx,"SELECT state FROM dialog_turns WHERE turn_id=? AND dialog_id=?",(ctx.turn_id,ctx.dialog_id))!=[{"state":"pending"}]:
                    raise SettingsError("TURN_CONFLICT","Состояние реплики изменилось.",409)
                self.db.execute(conn,ctx,"UPDATE dialog_turns SET state='completed',reply_text=? WHERE turn_id=? AND dialog_id=? AND state='pending'",
                                (reply,ctx.turn_id,ctx.dialog_id))
                if self.db.execute(conn,ctx,"SELECT state FROM dialog_turns WHERE turn_id=? AND dialog_id=?",(ctx.turn_id,ctx.dialog_id))!=[{"state":"completed"}]:
                    raise SettingsError("TURN_CONFLICT","Состояние реплики изменилось.",409)
                self.db.execute(conn,ctx,"""INSERT INTO dialog_context(dialog_id,slots_json,day_reference,availability_checked)
                    VALUES(?,?,?,?) ON CONFLICT(dialog_id) DO UPDATE SET slots_json=excluded.slots_json,
                    day_reference=excluded.day_reference,availability_checked=excluded.availability_checked""",
                    (ctx.dialog_id,json.dumps(slots,ensure_ascii=False),reference,int(checked)))
                self.db.execute(conn,ctx,"UPDATE dialogs SET updated_at=? WHERE id=?",(self.stamp(),ctx.dialog_id))

    def fail(self,ctx,code):
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                self.db.execute(conn,ctx,"UPDATE dialog_turns SET state='error',error_code=? WHERE turn_id=? AND dialog_id=? AND state='pending'",
                                (code,ctx.turn_id,ctx.dialog_id))
