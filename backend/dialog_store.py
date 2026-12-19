"""Audited storage for the stage-5 chat. No network or provider dependency."""
from datetime import datetime, date, timedelta
from decimal import Decimal, localcontext
import json
from uuid import uuid4

from .settings import SettingsError
from .schedule import ensure_future, ScheduleInputError
from .booking_tools import ProposalArgs, canonical
from .schema import EMPTY_DIALOG_SLOTS as EMPTY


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

    def prompt_overrides(self,ctx):
        with self.db.connection(ctx) as conn:
            return {row["mode"]:row["text"] for row in self.db.execute(
                conn,ctx,"SELECT mode,text FROM prompt_overrides")}

    def set_prompt_override(self,ctx,mode,text):
        with self.db.connection(ctx) as conn,self.db.transaction(conn,ctx):
            self.db.execute(conn,ctx,"""INSERT INTO prompt_overrides(mode,text) VALUES(?,?)
                ON CONFLICT(mode) DO UPDATE SET text=excluded.text""",(mode,text))

    def list(self,ctx):
        with self.db.connection(ctx) as conn:
            return self.db.execute(conn,ctx,"SELECT id,title,created_at,updated_at FROM visible_dialogs ORDER BY updated_at DESC,id")

    def change_dialog(self,ctx,ident,*,title=None,delete=False):
        with self.db.connection(ctx) as conn,self.db.transaction(conn,ctx):
            if not self.db.execute(conn,ctx,"SELECT id FROM visible_dialogs WHERE id=?",(ident,)):
                raise SettingsError("DIALOG_NOT_FOUND","Диалог не найден.",404)
            if self.db.execute(conn,ctx,"SELECT 1 FROM dialog_turns WHERE dialog_id=? AND state='pending'",(ident,)):
                raise SettingsError("TURN_BUSY","Дождитесь окончания обработки сообщения.",409)
            if delete:
                # Reservations and usage records still require the parent ID.
                self.db.execute(conn,ctx,"DELETE FROM booking_proposals WHERE dialog_id=?",(ident,))
                self.db.execute(conn,ctx,"DELETE FROM dialog_context WHERE dialog_id=?",(ident,))
                self.db.execute(conn,ctx,"DELETE FROM dialog_turns WHERE dialog_id=?",(ident,))
                self.db.execute(conn,ctx,"UPDATE dialogs SET title='Удалённый диалог' WHERE id=?",(ident,))
                self.db.execute(conn,ctx,"INSERT INTO deleted_dialogs(dialog_id) VALUES(?)",(ident,))
                return {"id":ident}
            self.db.execute(conn,ctx,"UPDATE dialogs SET title=? WHERE id=?",(title,ident))
            return {"id":ident,"title":title}

    def create(self,ctx):
        ident=uuid4().hex
        stamp=self.stamp()
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                self.db.execute(conn,ctx,"INSERT INTO dialogs(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                                (ident,"Новый диалог",stamp,stamp))
        return self.get(ctx,ident)

    def costs(self,ctx,ident,live_audio=None):
        with self.db.connection(ctx) as conn:
            rows=self.db.execute(conn,ctx,"SELECT cost_status,cost_rub,source,quantity FROM usage_events WHERE dialog_id=?",(ident,))
        with localcontext() as dc:
            dc.prec=128
            actual=sum((Decimal(r["cost_rub"]) for r in rows if r["cost_status"]=="actual"),Decimal(0))
            estimate=sum((Decimal(r["cost_rub"]) for r in rows if r["cost_status"]=="estimated"),Decimal(0))
            details={}
            for source in ("realtime_text","realtime_audio"):
                amounts=[Decimal(r["cost_rub"]) for r in rows if r["source"]==source and r["cost_rub"] is not None]
                if amounts:
                    details[source]=format(sum(amounts),"f")
            if live_audio is not None:
                estimate+=live_audio
                details["realtime_audio"]=format(Decimal(details.get("realtime_audio","0"))+live_audio,"f")
            if details:
                details["missing"]=sum(int(r["quantity"]) for r in rows if r["source"]=="realtime_missing")
            return {**({"realtime":details} if details else {}),
                    "actual_rub":format(actual,"f"),"estimated_rub":format(estimate,"f"),
                    "total_rub":format(actual+estimate,"f"),
                    "unknown_count":sum(r["cost_status"]=="unknown" for r in rows),"count":len(rows)}

    def get(self,ctx,ident):
        with self.db.connection(ctx) as conn:
            dialog=self.db.execute(conn,ctx,"SELECT id,title,created_at,updated_at FROM visible_dialogs WHERE id=?",(ident,))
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
            cancelled=self.db.execute(conn,ctx,"SELECT id AS reservation_id,status FROM reservations WHERE dialog_id=? AND origin='dialog' AND status='cancelled' ORDER BY id DESC LIMIT 1",(ident,))
            offers=self.db.execute(conn,ctx,"SELECT proposal_id,arguments_json,day_reference,expires_at FROM booking_proposals WHERE dialog_id=?",(ident,))
            proposal=None
            if offers and not active and not any(t["state"]=="pending" for t in turns):
                offer=offers[0]
                now=self.now()
                if offer["day_reference"]==now.date().isoformat() and datetime.fromisoformat(offer["expires_at"])>now:
                    args=ProposalArgs.model_validate_json(offer["arguments_json"]).model_dump(mode="json")
                    try:
                        ensure_future(now,args["day_offset"],args["start_hour"])
                    except ScheduleInputError:
                        pass
                    else:
                        proposal={"id":offer["proposal_id"],"arguments":args,"expires_at":offer["expires_at"]}
        return {**dialog[0],"slots":slots,"availability_checked":checked,"turns":turns,
                "reservation":active[0] if active else None,"last_cancelled_reservation":cancelled[0] if cancelled else None,
                "proposal":proposal,"costs":self.costs(ctx,ident)}

    def begin(self,ctx,text,keep_proposal=False):
        stamp=self.stamp()
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                if not self.db.execute(conn,ctx,"SELECT id FROM visible_dialogs WHERE id=?",(ctx.dialog_id,)):
                    raise SettingsError("DIALOG_NOT_FOUND","Диалог не найден.",404)
                if self.db.execute(conn,ctx,"SELECT turn_id FROM dialog_turns WHERE turn_id=?",(ctx.turn_id,)) or self.db.execute(conn,ctx,"SELECT call_id FROM usage_events WHERE operation_id=? LIMIT 1",(ctx.operation_id,)):
                    raise SettingsError("TURN_REPLAY","Эта реплика уже принята. Откройте сохранённый диалог.",409)
                if self.db.execute(conn,ctx,"SELECT turn_id FROM dialog_turns WHERE dialog_id=? AND state='pending'",(ctx.dialog_id,)):
                    raise SettingsError("TURN_BUSY","Предыдущая реплика ещё обрабатывается.",409)
                if not keep_proposal:
                    self.db.execute(conn,ctx,"DELETE FROM booking_proposals WHERE dialog_id=?",(ctx.dialog_id,))
                self.db.execute(conn,ctx,"INSERT INTO dialog_turns(turn_id,dialog_id,user_text,state,created_at) VALUES(?,?,?,'pending',?)",
                                (ctx.turn_id,ctx.dialog_id,text,stamp))
                self.db.execute(conn,ctx,"UPDATE dialogs SET title=CASE WHEN title='Новый диалог' THEN ? ELSE title END,updated_at=? WHERE id=?",
                                (text[:80],stamp,ctx.dialog_id))

    def finish(self,ctx,reply,slots,checked,reference,proposal_args=None,*,keep_context=False):
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                if self.db.execute(conn,ctx,"SELECT state FROM dialog_turns WHERE turn_id=? AND dialog_id=?",(ctx.turn_id,ctx.dialog_id))!=[{"state":"pending"}]:
                    raise SettingsError("TURN_CONFLICT","Состояние реплики изменилось.",409)
                self.db.execute(conn,ctx,"UPDATE dialog_turns SET state='completed',reply_text=? WHERE turn_id=? AND dialog_id=? AND state='pending'",
                                (reply,ctx.turn_id,ctx.dialog_id))
                if self.db.execute(conn,ctx,"SELECT state FROM dialog_turns WHERE turn_id=? AND dialog_id=?",(ctx.turn_id,ctx.dialog_id))!=[{"state":"completed"}]:
                    raise SettingsError("TURN_CONFLICT","Состояние реплики изменилось.",409)
                self.db.execute(conn,ctx,"UPDATE dialogs SET updated_at=? WHERE id=?",(self.stamp(),ctx.dialog_id))
                if keep_context:
                    return
                self.db.execute(conn,ctx,"""INSERT INTO dialog_context(dialog_id,slots_json,day_reference,availability_checked)
                    VALUES(?,?,?,?) ON CONFLICT(dialog_id) DO UPDATE SET slots_json=excluded.slots_json,
                    day_reference=excluded.day_reference,availability_checked=excluded.availability_checked""",
                    (ctx.dialog_id,json.dumps(slots,ensure_ascii=False),reference,int(checked)))
                # A non-confirming turn consumes the previous offer; any new offer gets a new ID.
                self.db.execute(conn,ctx,"DELETE FROM booking_proposals WHERE dialog_id=?",(ctx.dialog_id,))
                if proposal_args is not None:
                    args=ProposalArgs.model_validate(proposal_args).model_dump(mode="json")
                    now=self.now()
                    if now.date().isoformat()!=reference:
                        raise SettingsError("TURN_DATE_CHANGED","Дата изменилась; запросите новое предложение.",409)
                    try:
                        ensure_future(now,args["day_offset"],args["start_hour"])
                    except ScheduleInputError:
                        raise SettingsError("CONFIRMATION_EXPIRED","Время визита прошло; запросите новое предложение.",409) from None
                    if self.db.execute(conn,ctx,"SELECT id FROM reservations WHERE dialog_id=? AND status='active'",(ctx.dialog_id,)):
                        raise SettingsError("ACTIVE_RESERVATION_EXISTS","В диалоге уже есть активная бронь.",409)
                    self.db.execute(conn,ctx,"INSERT INTO booking_proposals(dialog_id,proposal_id,arguments_json,day_reference,expires_at) VALUES(?,?,?,?,?)",
                                    (ctx.dialog_id,uuid4().hex,canonical(args),reference,(now+timedelta(minutes=15)).isoformat()))

    def fail(self,ctx,code,*,keep_proposal=False):
        with self.db.connection(ctx) as conn:
            with self.db.transaction(conn,ctx):
                if not keep_proposal:
                    self.db.execute(conn,ctx,"DELETE FROM booking_proposals WHERE dialog_id=? AND EXISTS (SELECT 1 FROM dialog_turns WHERE turn_id=? AND dialog_id=? AND state='pending')",(ctx.dialog_id,ctx.turn_id,ctx.dialog_id))
                self.db.execute(conn,ctx,"UPDATE dialog_turns SET state='error',error_code=? WHERE turn_id=? AND dialog_id=? AND state='pending'",
                                (code,ctx.turn_id,ctx.dialog_id))
