"""Settings application service; provider-specific IO stays in adapters."""
from dataclasses import replace
from datetime import datetime
from decimal import Decimal, localcontext
import threading
from uuid import uuid4
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .contracts import Cost
from .polza import PolzaAdapter, ProviderError, money
from .secret_store import EncryptedKeyStore, SecretUnavailable
from .schema import TTS_VOICES
from .realtime_cost import MODEL as LIVE_MODEL

STT = "ai-sage/gigaam-v3"
LLM = "deepseek/deepseek-v4.1-flash"
YANDEX_STT = "yandex/speechkit-general"
YANDEX_LLM = "yandex/deepseek-v4.1-flash"
YANDEX_TTS = "yandex/speechkit-tts-v1"
YANDEX_VOICES = ("alena", "filipp")
TTS = {"off":None, "mai":"microsoft/mai-voice-2-flash"}
CATALOG = {"stt":[{"id":STT,"label":"GigaAM-v3","provider":"polza"}],
           "llm":[{"id":LLM,"label":"DeepSeek V4.1 Flash","provider":"polza"}],
           "tts":[{"id":k,"model":v,"provider":"polza" if v else None,
                   "voices":list(TTS_VOICES[k]),"voices_verified":bool(TTS_VOICES[k])} for k,v in TTS.items()]}


class SettingsError(RuntimeError):
    def __init__(self, code, message, status=422):
        super().__init__(message)
        self.code,self.status=code,status


class EmptyInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class KeyInput(EmptyInput):
    api_key: str = Field(min_length=8,max_length=512,repr=False)

    @field_validator("api_key")
    @classmethod
    def validate_key(cls, value):
        if value is not None and (not value.isascii() or any(not 33 <= ord(c) <= 126 for c in value)):
            raise ValueError("Invalid API key format")
        return value


class YandexInput(KeyInput):
    api_key: str | None = Field(default=None,min_length=8,max_length=512,repr=False)
    folder_id: str = Field(pattern=r"^[a-z0-9]{1,50}$")
    stt: Literal["yandex/speechkit-general"] | None = None
    llm: Literal["yandex/deepseek-v4.1-flash"] | None = None
    voice: Literal["alena","filipp"] | None = None


class ActiveProviderInput(EmptyInput):
    provider: Literal["polza","yandex"]


class LiveInput(EmptyInput):
    provider: Literal["off","yandex"]
    model: Literal[LIVE_MODEL]
    voice: Literal["alena","filipp"]


class ModelInput(EmptyInput):
    yandex_stt: Literal[YANDEX_STT] = YANDEX_STT
    yandex_llm: Literal[YANDEX_LLM] = YANDEX_LLM
    yandex_tts: Literal[YANDEX_TTS] = YANDEX_TTS
    stt_provider: Literal["polza","yandex"] = "polza"
    llm_provider: Literal["polza","yandex"] = "polza"
    tts_provider: Literal["polza","yandex"] = "polza"
    yandex_voice: Literal["alena","filipp"] | None = None
    stt: Literal["ai-sage/gigaam-v3"]
    llm: Literal["deepseek/deepseek-v4.1-flash"]
    tts: Literal["off","mai"]
    # A null voice does not authorize synthesis.
    voice: str | None = Field(default=None,max_length=80)

    @model_validator(mode="after")
    def validate_voice(self):
        routes={"stt_provider","llm_provider","tts_provider","yandex_voice"}
        if self.model_fields_set & routes and not routes <= self.model_fields_set:
            raise ValueError("Incomplete cascade configuration")
        if self.voice is not None and self.voice not in TTS_VOICES[self.tts]:
            raise ValueError("Invalid voice for selected model")
        return self


class SettingsService:
    def __init__(self, database, secret_source=None, provider_transport=None):
        self.db=database
        self.vault=EncryptedKeyStore(secret_source)
        self.provider=PolzaAdapter(database.journal,provider_transport)
        self.lock=threading.RLock()
        # A persisted value is historical until refreshed in this process.
        self.key_usage_stale=True

    def _row(self, context, conn=None):
        sql="SELECT instance_id,key_id,key_cipher,stt,llm,tts,voice,key_usage_rub,checked_at FROM settings WHERE id=1"
        if conn is not None:
            return self.db.execute(conn,context,sql)[0]
        with self.db.connection(context) as c:
            return self.db.execute(c,context,sql)[0]

    def _yandex_row(self,context,conn):
        return self.db.execute(conn,context,
            "SELECT y.*,s.instance_id || '-yandex' AS instance_id FROM yandex_settings y "
            "CROSS JOIN settings s WHERE y.id=1 AND s.id=1")[0]

    def _active_row(self,context,role="llm"):
        with self.db.connection(context) as conn:
            yandex=self._yandex_row(context,conn)
            if yandex[{"stt":"stt_active","llm":"active","tts":"tts_active"}[role]]:
                return {**yandex,"provider":"yandex","stt":YANDEX_STT,"llm":YANDEX_LLM,
                        "tts":"yandex" if yandex["voice"] else "off"}
            return {**self._row(context,conn),"provider":"polza"}

    def provider_configuration(self,context):
        with self.lock,self.db.connection(context) as conn:
            row=self._yandex_row(context,conn)
            return {"active":"yandex" if row["active"] else "polza",
                    "routes":{k:"yandex" if row[col] else "polza" for k,col in
                              (("stt","stt_active"),("llm","active"),("tts","tts_active"))},
                    "realtime":{"provider":"yandex" if row["live_voice"] else "off",
                                "model":LIVE_MODEL,"voice":row["live_voice"] or "filipp"},
                    "folder_id":row["folder_id"],"key_saved":row["key_cipher"] is not None,
                    "voice":row["voice"],
                    "costs":{role:self.totals(context,row["key_id"],role,model)
                             for role,model in (("stt",YANDEX_STT),("llm",YANDEX_LLM),("tts",YANDEX_TTS))} | {"realtime":self.totals(context,row["key_id"],"llm","yandex/"+LIVE_MODEL)}}

    def save_yandex(self,context,data):
        with self.lock:
            with self.db.connection(context) as conn,self.db.transaction(conn,context):
                row=self._yandex_row(context,conn)
                identity,cipher=row["key_id"],row["key_cipher"]
                if data.api_key is not None:
                    if cipher is not None:
                        self._secret(row)
                    cipher,identity=self.vault.encrypt_and_identify(row["instance_id"],data.api_key,create=cipher is None)
                if cipher is None:
                    raise SettingsError("KEY_MISSING","Введите API-ключ Яндекса.")
                self.db.execute(conn,context,
                    "UPDATE yandex_settings SET folder_id=?,key_id=?,key_cipher=? WHERE id=1",
                    (data.folder_id,identity,cipher))
                if data.stt and data.llm:  # Previous clients explicitly enabled the entire cascade.
                    self.db.execute(conn,context,"UPDATE yandex_settings SET active=1,stt_active=1,tts_active=1,voice=? WHERE id=1",(data.voice,))
            return self.provider_configuration(context)

    def set_active_provider(self,context,provider):
        with self.lock:
            with self.db.connection(context) as conn,self.db.transaction(conn,context):
                if provider=="yandex":
                    self._secret(self._yandex_row(context,conn))
                self.db.execute(conn,context,"UPDATE yandex_settings SET active=?,stt_active=?,tts_active=? WHERE id=1",(int(provider=="yandex"),)*3)
            return self.provider_configuration(context)

    def set_live(self,context,data):
        with self.lock:
            with self.db.connection(context) as conn,self.db.transaction(conn,context):
                if data.provider=="yandex":
                    self._secret(self._yandex_row(context,conn))
                self.db.execute(conn,context,"UPDATE yandex_settings SET live_voice=? WHERE id=1",
                                (data.voice if data.provider=="yandex" else None,))
            return self.provider_configuration(context)

    def live_credentials(self,context,expected=None):
        with self.lock,self.db.connection(context) as conn:
            row=self._yandex_row(context,conn)
            if not row["live_voice"]:
                raise SettingsError("LIVE_DISABLED","Включите живой разговор в настройках Realtime.",409)
            if expected is not None and row["key_id"]!=expected:
                raise SettingsError("KEY_CHANGED","Ключ Яндекса изменился.",409)
            return row["key_id"],self._secret(row),row["folder_id"],row["live_voice"]

    def yandex_folder(self,context,identity):
        with self.lock,self.db.connection(context) as conn:
            row=self._yandex_row(context,conn)
            if not row["active"] or row["key_id"]!=identity:
                raise SettingsError("KEY_CHANGED","Настройки Яндекса изменились.",409)
            return row["folder_id"]

    def _secret(self,row):
        if row["key_cipher"] is None:
            raise SettingsError("KEY_MISSING","API-ключ не настроен.",409)
        return self.vault.decrypt(row["instance_id"],row["key_cipher"])

    def _stamp(self):
        return datetime.now(self.db.config.zone).isoformat(timespec="seconds")

    def snapshot(self,context):
        with self.lock:
            row=self._row(context)
            state="absent"
            if row["key_cipher"] is not None:
                try:
                    self._secret(row)
                    state="configured"
                except SecretUnavailable:
                    state="unavailable"
            selection=row["tts"] if row["tts"] in TTS else "off"
            models={"stt":row["stt"],"llm":row["llm"],"tts":selection,
                    "voice":row["voice"] if selection!="off" else None}
            costs={}
            for role,model in (("stt",row["stt"]),("llm",row["llm"]),("tts",TTS[selection])):
                costs[role]=self.totals(context,row["key_id"],role,model)
            return {"provider":"polza","key_state":state,"key_mask":"••••••••" if state!="absent" else None,
                    "key_usage_rub":row["key_usage_rub"] if state=="configured" else None,
                    "checked_at":row["checked_at"] if state=="configured" else None,
                    "key_usage_stale":self.key_usage_stale or state!="configured",
                    "models":models,"catalog":CATALOG,"costs":costs,
                    "model_calls_enabled":True}

    def save_key(self,context,value):
        with self.lock:
            row=self._row(context)
            # If a stored key is unreadable, do not overwrite it silently.
            if row["key_cipher"] is not None:
                self._secret(row)
            cipher,identity=self.vault.encrypt_and_identify(row["instance_id"],value,create=row["key_cipher"] is None)
            with self.db.connection(context) as conn:
                with self.db.transaction(conn,context):
                    self.db.execute(conn,context,
                        "UPDATE settings SET key_id=?,key_cipher=?,key_usage_rub=NULL,checked_at=NULL WHERE id=1",
                        (identity,cipher))
            self.key_usage_stale=True
            self.refresh_usage(context,identity)
            return self.snapshot(context)

    def delete_key(self,context):
        with self.lock:
            with self.db.connection(context) as conn:
                with self.db.transaction(conn,context):
                    self.db.execute(conn,context,
                        "UPDATE settings SET key_id=NULL,key_cipher=NULL,key_usage_rub=NULL,checked_at=NULL WHERE id=1")
            self.key_usage_stale=True
            # No decrypted cache exists. Financial rows keep historical
            # opaque key IDs; encryption key stays in the OS vault.
            return self.snapshot(context)

    def save_models(self,context,model):
        with self.lock:
            with self.db.connection(context) as conn:
                with self.db.transaction(conn,context):
                    if "stt_provider" in model.model_fields_set:
                        flags=tuple(int(p=="yandex") for p in (model.stt_provider,model.llm_provider,model.tts_provider))
                        if any(flags):
                            self._secret(self._yandex_row(context,conn))
                        self.db.execute(conn,context,"UPDATE yandex_settings SET stt_active=?,active=?,tts_active=?,voice=? WHERE id=1",
                                        (*flags,model.yandex_voice))
                    self.db.execute(conn,context,"UPDATE settings SET stt=?,llm=?,tts=?,voice=? WHERE id=1",
                                    (model.stt,model.llm,model.tts,model.voice))
            return self.snapshot(context)

    def _refresh_key(self,context,row):
        # Caller holds lifecycle lock; network outside SQL transaction.
        self.key_usage_stale=True
        metadata_context=replace(context,call_id=uuid4().hex,attempt=1)
        result=self.provider.check_key(metadata_context,self._secret(row))
        with self.db.connection(context) as conn:
            with self.db.transaction(conn,context):
                self.db.execute(conn,context,"UPDATE settings SET key_usage_rub=?,checked_at=? WHERE id=1",
                                (result["usage_rub"],self._stamp()))
        self.key_usage_stale=False

    def refresh_usage(self,context,identity=None):
        """Best-effort metadata only; never retry or create usage_events."""
        with self.lock:
            row=self._row(context)
            if row["key_cipher"] is None or (identity is not None and row["key_id"]!=identity):
                return None
            try:
                self._refresh_key(context,row)
            except (ProviderError,SecretUnavailable):
                # Provider adapter audits failures. Preserve last confirmed
                # total; a failed metadata read is not a failed generation.
                self.key_usage_stale=True
            row=self._row(context)
            return {"key_usage_rub":row["key_usage_rub"],"checked_at":row["checked_at"],
                    "key_usage_stale":self.key_usage_stale}

    def refresh_snapshot(self,context):
        with self.lock:
            self.refresh_usage(context)
            return self.snapshot(context)

    def check_key(self,context):
        with self.lock:
            self._refresh_key(context,self._row(context))
            return self.snapshot(context)

    def llm_identity(self,context):
        """Return only the configured identity and model for a trusted call."""
        with self.lock:
            row=self._active_row(context)
            self._secret(row)
            return row["key_id"],row["llm"]

    def llm_key(self,context,identity,model):
        with self.lock:
            row=self._active_row(context)
            if row["key_id"]!=identity or row["llm"]!=model:
                raise SettingsError("KEY_CHANGED","Ключ или модель изменились; дальнейший вызов остановлен.",409)
            return self._secret(row)

    def stt_identity(self,context):
        with self.lock:
            row=self._active_row(context,"stt")
            self._secret(row)
            return row["key_id"],row["stt"]

    def stt_key(self,context,identity,model):
        with self.lock:
            row=self._active_row(context,"stt")
            if row["key_id"]!=identity or row["stt"]!=model:
                raise SettingsError("KEY_CHANGED","Ключ или модель изменились; распознавание остановлено.",409)
            return self._secret(row)

    def tts_selection(self,context):
        # Off skips even key decryption. Internal adapter only.
        identity,selection,_=self.tts_assignment(context)
        return identity,selection

    def tts_assignment(self,context):
        with self.lock:
            row=self._active_row(context,"tts")
            if row["tts"] not in TTS and row["tts"]!="yandex":
                return row["key_id"],"off",None
            return row["key_id"],row["tts"],row["voice"]

    def tts_key(self,context,identity,selection,voice=None):
        with self.lock:
            row=self._active_row(context,"tts")
            if row["key_id"]!=identity or row["tts"]!=selection or (voice is not None and row["voice"]!=voice):
                raise SettingsError("KEY_CHANGED","Ключ или модель изменились; синтез остановлен.",409)
            return self._secret(row)

    def finish_attempt(self,context,cost:Cost,status):
        """Settle exactly the durable pending attempt; never double charge."""
        if status not in {"ok","error","unknown"} or not context.call_id:
            raise ValueError("Invalid attempt settlement")
        data=cost.to_json()
        if cost.cost_rub is not None:
            money(cost.cost_rub)
        fields=("status","cost_status","cost_rub","source","quantity","unit","tariff_reference")
        values=(status,*(data[k] for k in fields[1:]))
        with self.db.connection(context) as conn:
            with self.db.transaction(conn,context):
                rows=self.db.execute(conn,context,
                    """SELECT status,cost_status,cost_rub,source,quantity,unit,tariff_reference
                       FROM usage_events WHERE call_id=? AND operation_id=?""",(context.call_id,context.operation_id))
                if not rows:
                    raise ValueError("Unknown attempt")
                row=rows[0]
                if tuple(row.values())==values:
                    return False
                if row["status"]!="unknown" or row["source"]!="attempt_started":
                    raise ValueError("Attempt already settled")
                self.db.execute(conn,context,
                    """UPDATE usage_events SET status=?,cost_status=?,cost_rub=?,source=?,quantity=?,unit=?,tariff_reference=?
                       WHERE call_id=? AND operation_id=?""",(*values,context.call_id,context.operation_id))
        with self.lock:
            self.key_usage_stale=True
        return True

    def record_usage(self,context,*,key_id,role,model,cost:Cost,status,provider="polza"):
        # Internal future model adapter boundary; never exposed as HTTP.
        if role not in {"stt","llm","tts"} or not key_id or not model or not context.call_id:
            raise ValueError("Missing usage identity")
        if status not in {"ok","error","unknown"}:
            raise ValueError("Invalid usage status")
        data=cost.to_json()
        if data["cost_rub"] is not None:
            money(cost.cost_rub)
        values=(context.call_id,context.operation_id,context.dialog_id,key_id,provider,role,model,
                status,data["cost_status"],data["cost_rub"],data["source"],data["quantity"],
                data["unit"],data["tariff_reference"])
        with self.db.connection(context) as conn:
            with self.db.transaction(conn,context):
                previous=self.db.execute(conn,context,
                    """SELECT call_id,operation_id,dialog_id,key_id,provider,role,model,status,cost_status,
                       cost_rub,source,quantity,unit,tariff_reference FROM usage_events WHERE call_id=?""",
                    (context.call_id,))
                if previous:
                    if tuple(previous[0].values())!=values:
                        raise ValueError("Usage call ID conflict")
                    return False
                self.db.execute(conn,context,
                    """INSERT INTO usage_events(call_id,operation_id,dialog_id,key_id,provider,role,model,status,
                       cost_status,cost_rub,source,quantity,unit,tariff_reference,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(*values,self._stamp()))
        return True

    def reconcile_usage(self,context,call_id,cost:Cost):
        """Refine a recorded attempt, without inserting a second charge."""
        if cost.cost_status!="actual":
            raise ValueError("Reconciliation requires confirmed actual cost")
        money(cost.cost_rub)
        data=cost.to_json()
        fields=("cost_status","cost_rub","source","quantity","unit","tariff_reference")
        values=tuple(data[k] for k in fields)
        with self.db.connection(context) as conn:
            with self.db.transaction(conn,context):
                rows=self.db.execute(conn,context,
                    """SELECT cost_status,cost_rub,source,quantity,unit,tariff_reference
                       FROM usage_events WHERE call_id=?""",(call_id,))
                if not rows:
                    raise ValueError("Unknown usage call ID")
                row=rows[0]
                if tuple(row.values())==values:
                    return False
                if row["cost_status"]=="actual":
                    raise ValueError("Actual cost conflict")
                self.db.execute(conn,context,
                    """UPDATE usage_events SET cost_status=?,cost_rub=?,source=?,quantity=?,unit=?,tariff_reference=?
                       WHERE call_id=?""",(*values,call_id))
        return True

    def totals(self,context,key_id,role,model):
        if model is None:
            return {"actual_rub":"0","estimated_rub":"0","total_rub":"0","unknown_count":0,"count":0}
        if key_id is None:
            return {"actual_rub":None,"estimated_rub":None,"total_rub":None,"unknown_count":0,"count":0}
        with self.db.connection(context) as conn:
            rows=self.db.execute(conn,context,
                "SELECT cost_status,cost_rub FROM usage_events WHERE key_id=? AND role=? AND model=?",
                (key_id,role,model))
        # Decimal exact sums for bounded decimal records, ample precision
        # for the maximum exponent/length accepted by money().
        with localcontext() as ctx:
            ctx.prec=128
            actual=sum((Decimal(r["cost_rub"]) for r in rows if r["cost_status"]=="actual"),Decimal(0))
            estimated=sum((Decimal(r["cost_rub"]) for r in rows if r["cost_status"]=="estimated"),Decimal(0))
            return {"actual_rub":format(actual,"f"),"estimated_rub":format(estimated,"f"),
                    "total_rub":format(actual+estimated,"f"),
                    "unknown_count":sum(r["cost_status"]=="unknown" for r in rows),"count":len(rows)}
