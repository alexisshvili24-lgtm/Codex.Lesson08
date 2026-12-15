"""First stage-5 integration gate, using the real read-only MCP protocol.

The only accepted action is a fixed synthetic restaurant-information probe.
No arbitrary prompt, model ID, URL, write tool, or user data reaches Polza.
The user explicitly authorizes this paid check in the local UI.
"""
import asyncio
from contextlib import aclosing
from dataclasses import replace
import json
import re
import sqlite3

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .booking_tools import TOOL_MODELS, TOOL_DESCRIPTIONS
from .database import DatabaseError
from .journal import JournalUnavailable, error_location
from .llm_stream import LLMError, PolzaLLM, strict_json
from .secret_store import SecretUnavailable
from .settings import SettingsError, LLM

TOOL="get_restaurant_info"
SYSTEM=("Ты — тестовый администратор вымышленного ресторана. "
        "Сначала обязательно запроси инструмент get_restaurant_info с пустыми аргументами. "
        "Не выдумывай факты. После результата инструмента верни один JSON-объект. "
        "reply_text должен быть первым полем, затем action и slots. "
        "Не добавляй Markdown, другие поля, другие инструменты или действия.")
USER="Назови часы работы ресторана и вместимость столиков только по данным инструмента."
TOOLS=[{"type":"function","function":{"name":TOOL,"description":TOOL_DESCRIPTIONS[TOOL],
                                    "parameters":TOOL_MODELS[TOOL].model_json_schema()}}]


class ProbeInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    confirm_paid: bool
    probe_id: str=Field(pattern=r"^[a-f0-9]{32}$")

    @field_validator("confirm_paid")
    @classmethod
    def confirmed(cls,value):
        if not value:
            raise ValueError("Explicit paid probe confirmation required")
        return value


class ProbeReply(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    reply_text: str=Field(min_length=1,max_length=512)
    action: Literal["info"]
    slots: dict

    @field_validator("slots")
    @classmethod
    def no_slots(cls,value):
        if value:
            raise ValueError("Probe does not extract booking slots")
        return value


def payload(messages,choice):
    return {"model":LLM,"messages":messages,"tools":TOOLS,"tool_choice":choice,
            "stream":True,"response_format":{"type":"json_object"},"max_tokens":1024}


def expected_reply(data):
    if not isinstance(data,dict):
        raise LLMError("MCP_FORMAT","Не подтверждены сведения о ресторане.")
    tables=data.get("tables")
    if (data.get("open_hour")!=12 or data.get("close_hour")!=24
        or not isinstance(tables,list) or len(tables)!=3
        or [(t.get("table_id"),t.get("capacity")) for t in tables if isinstance(t,dict)]
           !=[("table_2",2),("table_4",4),("table_10",10)]):
        raise LLMError("MCP_FORMAT","Не подтверждены часы работы и вместимость.")
    return "Ресторан открыт с 12:00 до 24:00. Вместимость столиков: 2, 4 и 10 гостей."


def reply_prefix(source):
    """Extract a top-level reply_text string from actual cumulative JSON.

    Skip complete preceding values with the JSON decoder, not a substring
    search: nested fields and quoted text cannot become the displayed reply.
    Incomplete fields wait for more data. The caller still checks each prefix
    against authoritative facts and strictly validates the final whole object.
    """
    opening=re.match(r"\s*\{",source)
    if not opening:
        return ""
    decoder=json.JSONDecoder()
    pos=opening.end()
    while pos<len(source):
        pos=re.compile(r"\s*").match(source,pos).end()
        try:
            key,pos=decoder.raw_decode(source,pos)
        except (ValueError,RecursionError):
            return ""
        if not isinstance(key,str):
            return ""
        pos=re.compile(r"\s*").match(source,pos).end()
        if source[pos:pos+1]!=":":
            return ""
        pos=re.compile(r"\s*").match(source,pos+1).end()
        if key=="reply_text":
            if source[pos:pos+1]!='"':
                return ""
            break
        try:
            _,pos=decoder.raw_decode(source,pos)
        except (ValueError,RecursionError):
            return ""
        pos=re.compile(r"\s*").match(source,pos).end()
        if source[pos:pos+1]!=",":
            return ""
        pos+=1
    else:
        return ""
    rest=source[pos+1:]
    end=0
    while end<len(rest):
        char=rest[end]
        if char=='"':
            break
        if char=="\\":
            if end+1>=len(rest):
                break
            if rest[end+1]=="u":
                if end+6>len(rest):
                    break
                end+=6
            else:
                end+=2
        else:
            end+=1
    try:
        value=json.loads('"'+rest[:end]+'"')
        # A supplementary character may arrive as two split JSON escapes.
        if rest[end:end+1]!='"' and value and 0xD800<=ord(value[-1])<=0xDBFF:
            value=value[:-1]
        if any(0xD800<=ord(char)<=0xDFFF for char in value):
            raise ValueError("Unpaired surrogate")
        return value
    except (ValueError,UnicodeError):
        raise LLMError("LLM_FORMAT","Некорректная строка reply_text.") from None


def encode(event,**values):
    return json.dumps({"type":event,**values},ensure_ascii=False,allow_nan=False,
                      separators=(",",":"))+"\n"


class CompatibilityProbe:
    def __init__(self,settings,mcp,transport=None):
        self.settings=settings
        self.mcp=mcp
        self.journal=settings.db.journal
        self.llm=PolzaLLM(settings,transport)
        self.lock=asyncio.Lock()

    def audit(self,ctx,step,result,**kwargs):
        self.journal.write(level="ERROR" if result=="error" else "INFO",
            component="llm_probe",operation="compatibility",step=step,context=ctx,
            result=result,**kwargs)

    def already_used(self,ctx):
        with self.settings.db.connection(ctx) as conn:
            return bool(self.settings.db.execute(conn,ctx,
                "SELECT call_id FROM usage_events WHERE operation_id=? LIMIT 1",(ctx.operation_id,)))

    async def run(self,http_context,probe_id):
        # Operation identity is stable across a replay of the exact HTTP
        # action. Link to the normal request's independent audit identity.
        ctx=replace(http_context,operation_id=probe_id)
        if self.lock.locked():
            yield encode("error",code="PROBE_BUSY",message="Проверка уже выполняется.")
            return
        async with self.lock:
            self.audit(ctx,"accepted","ok",request={"http_operation_id":http_context.operation_id,
                "confirmed_paid":True,"model":LLM,"scope":"fixed_read_only_probe"},next_action="validate")
            try:
                if self.already_used(ctx):
                    raise LLMError("PROBE_REPLAY","Эта оплачиваемая проверка уже запускалась. Не повторяю её автоматически.")
                identity,model=self.settings.llm_identity(ctx)
                if model!=LLM:
                    raise LLMError("LLM_MODEL_CHANGED","Назначение модели не соответствует проверяемому контракту.")
                messages=[{"role":"system","content":SYSTEM},{"role":"user","content":USER}]
                first=None
                second=None
                calls=0
                known=True
                actual_models=[]
                yield encode("status",phase="tool_call",message="Запрашиваю вызов инструмента у DeepSeek…")
                async with aclosing(self.llm.stream_call(ctx,identity,model,payload(messages,"required"))) as stream:
                    async for kind,value in stream:
                        if kind=="cost":
                            calls+=1
                            known=known and value["cost"]["cost_status"]=="actual"
                            yield encode("cost",phase="tool_call",**value)
                        elif kind=="key_usage":
                            yield encode("key_usage",**value)
                        elif kind=="reset":
                            yield encode("status",phase="retry",message=value["message"])
                        elif kind=="complete":
                            first=value
                        elif kind=="error":
                            raise value
                if first is None or first.finish!="tool_calls" or len(first.calls)!=1:
                    raise LLMError("LLM_TOOL_CONTRACT","DeepSeek не вернул единственный ожидаемый tool_call.")
                call=first.calls[0]
                if call["function"]["name"]!=TOOL or strict_json(call["function"]["arguments"])!={}:
                    raise LLMError("LLM_TOOL_REJECTED","Модель запросила недопустимый инструмент или аргументы.")
                actual_models.append(first.model)
                self.audit(ctx,"tool_validation","ok",response={"tool":TOOL},next_action="mcp")
                yield encode("status",phase="mcp",message="Выполняю настоящий локальный MCP-вызов…")
                try:
                    async with self.mcp.connect(ctx) as session:
                        result=await session.call_tool(TOOL,{})
                except JournalUnavailable:
                    raise
                except Exception:
                    raise LLMError("MCP_UNAVAILABLE","Не удалось получить сведения через MCP.") from None
                if result.isError or not isinstance(result.structuredContent,dict) or result.structuredContent.get("ok") is not True:
                    raise LLMError("MCP_UNAVAILABLE","MCP не подтвердил сведения о ресторане.")
                tool_data=result.structuredContent
                expected=expected_reply(tool_data.get("data"))
                self.audit(ctx,"mcp_validation","ok",response={"tool":TOOL,"data":tool_data},next_action="final_llm")
                # The fixed fact-based text makes the compatibility experiment
                # deterministic and prevents a model's unverified facts from
                # being streamed into the UI. Future dialogue is a separate
                # application service, not this fixed probe.
                second_messages=[{"role":"system","content":SYSTEM+
                    "\nИнструмент уже выполнен. Больше не вызывай инструменты. "
                    "Для точной проверки JSON верни reply_text в точности: "+expected+
                    ' Затем "action":"info" и "slots":{}. Желательно reply_text первым для раннего вывода; порядок полей не является условием валидности.'},
                    messages[1],first.assistant_message(),
                    {"role":"tool","tool_call_id":call["id"],
                     "content":json.dumps(tool_data,ensure_ascii=False,separators=(",",":"))}]
                shown=""
                updates=0
                bad_prefix=False
                yield encode("status",phase="reply",message="Получаю структурированный ответ DeepSeek в реальном времени…")
                async with aclosing(self.llm.stream_call(ctx,identity,model,payload(second_messages,"none"))) as stream:
                    async for kind,value in stream:
                        if kind=="cost":
                            calls+=1
                            known=known and value["cost"]["cost_status"]=="actual"
                            yield encode("cost",phase="reply",**value)
                        elif kind=="key_usage":
                            yield encode("key_usage",**value)
                        elif kind=="reset":
                            shown=""
                            updates=0
                            bad_prefix=False
                            yield encode("reset",message=value["message"])
                        elif kind=="content":
                            try:
                                prefix=reply_prefix(value)
                            except LLMError:
                                bad_prefix=True
                                continue
                            if not expected.startswith(prefix) or not prefix.startswith(shown):
                                bad_prefix=True
                            if not bad_prefix and len(prefix)>len(shown):
                                shown=prefix
                                updates+=1
                                yield encode("text",text=shown)
                        elif kind=="complete":
                            second=value
                        elif kind=="error":
                            raise value
                if second is None or second.finish!="stop" or second.calls:
                    raise LLMError("LLM_JSON_CONTRACT","Модель не вернула финальный JSON.")
                actual_models.append(second.model)
                try:
                    final=ProbeReply.model_validate(strict_json(second.content))
                except (ValueError,LLMError):
                    raise LLMError("LLM_JSON_CONTRACT","Финальный JSON не соответствует проверяемой схеме.") from None
                if final.reply_text!=expected or bad_prefix:
                    raise LLMError("LLM_FACT_MISMATCH","Ответ не совпадает с подтверждёнными сведениями MCP.")
                if shown!=final.reply_text or updates<2:
                    raise LLMError("LLM_STREAM_NOT_DEMONSTRATED","JSON получен, но постепенная выдача reply_text не подтверждена.")
                self.audit(ctx,"validated","ok",response={"tool_call":True,"mcp":True,"json":True,
                    "text_updates":updates,"calls":calls,"all_costs_actual":known,
                    "requested_model":model,"actual_models":actual_models},next_action="manual_gate")
                yield encode("result",text=final.reply_text,text_updates=updates,calls=calls,
                             all_costs_actual=known,requested_model=model,actual_models=actual_models)
            except JournalUnavailable:
                yield encode("error",code="JOURNAL_UNAVAILABLE",message="Журнал недоступен. Новые вызовы остановлены.")
            except (LLMError,SettingsError,SecretUnavailable,DatabaseError,sqlite3.Error) as exc:
                if isinstance(exc,(LLMError,SettingsError)):
                    code,message=exc.code,str(exc)
                elif isinstance(exc,SecretUnavailable):
                    code,message="SECRET_UNAVAILABLE","Защищённое хранилище недоступно."
                else:
                    code,message="DB_UNAVAILABLE","Не удалось сохранить или прочитать данные проверки."
                try:
                    self.audit(ctx,"failed","error",error={"code":code,"source":"probe",
                        "location":error_location(exc)},next_action="stop")
                except JournalUnavailable:
                    code,message="JOURNAL_UNAVAILABLE","Журнал недоступен. Новые вызовы остановлены."
                yield encode("error",code=code,message=message)
            except Exception as exc:
                self.audit(ctx,"failed","error",error={"code":"PROBE_INTERNAL","source":"probe",
                    "location":error_location(exc)},next_action="stop")
                yield encode("error",code="PROBE_INTERNAL",message="Внутренняя ошибка проверки.")
