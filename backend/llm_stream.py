"""Polza Chat Completions streaming adapter.

No model fallbacks, hidden SDK retries or provider-side tools. Yield provider
content and final assembled message separately. Each paid attempt has its
own durable usage record, including transport errors and unknown costs.
"""
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
import asyncio
import json
import time
from uuid import uuid4

import httpx

from . import yandex
from .settings import YANDEX_LLM
from .contracts import Cost
from .journal import JournalUnavailable, redact, error_location
from .polza import money

URL = "https://polza.ai/api/v1/chat/completions"
MAX_BODY = 2 * 1024 * 1024
MAX_FRAMES = 8192
MAX_LINE = 128 * 1024
TIMEOUT = 45
FIRST_RESPONSE_TIMEOUT = 30
DEADLINE = 90


class LLMError(RuntimeError):
    def __init__(self, code, message, *, retryable=False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


def invalid():
    return LLMError("LLM_FORMAT", "Ответ DeepSeek не соответствует потоковому контракту.")


def strict_json(value):
    def pairs(items):
        result = {}
        for key, item in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = item
        return result
    try:
        return json.loads(value, parse_float=Decimal, object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise invalid() from None


def cost_from_usage(usage):
    if not isinstance(usage, dict):
        return Cost("unknown", None, "polza_usage_missing")
    try:
        value = usage.get("cost_rub")
        money(value)
        amount = Decimal(value)
        tokens = usage.get("total_tokens")
        if type(tokens) is int and tokens >= 0:
            return Cost("actual", amount, "polza_usage.cost_rub", Decimal(tokens), "tokens")
        return Cost("actual", amount, "polza_usage.cost_rub")
    except (ValueError, TypeError, ArithmeticError):
        return Cost("unknown", None, "polza_usage_invalid_or_missing")


@asynccontextmanager
async def http_transport(api_key, payload):
    # httpx is already installed by the pinned MCP SDK; make its tested
    # version a direct dependency. Standard TLS, no redirects, no retries.
    timeout = httpx.Timeout(TIMEOUT, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        async with client.stream("POST", URL, json=payload,
            headers={"Authorization":"Bearer "+api_key, "Accept":"text/event-stream"}) as response:
            yield response


def safe_raw(value, key):
    # Also handle JSON-escaped spelling of the credential in raw frames.
    return redact(value, (key, json.dumps(key, ensure_ascii=False)[1:-1]))


async def lines(response):
    """Bound bytes before decoding; handle arbitrary TCP and UTF-8 boundaries."""
    pending = bytearray()
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > MAX_BODY:
            raise LLMError("LLM_LIMIT", "Поток DeepSeek слишком большой.")
        pending.extend(chunk)
        while True:
            pos = pending.find(b"\n")
            if pos < 0:
                break
            if pos > MAX_LINE:
                raise LLMError("LLM_LIMIT", "Слишком длинная строка SSE.")
            raw = bytes(pending[:pos]).removesuffix(b"\r")
            del pending[:pos+1]
            try:
                yield raw.decode("utf-8")
            except UnicodeError:
                raise invalid() from None
        if len(pending) > MAX_LINE:
            raise LLMError("LLM_LIMIT", "Слишком длинная строка SSE.")
    if pending:
        try:
            yield bytes(pending).decode("utf-8")
        except UnicodeError:
            raise invalid() from None


@dataclass
class Completion:
    content: str = ""
    calls: dict = field(default_factory=dict)
    finish: str | None = None
    usage: dict | None = None
    model: str | None = None
    response_id: str | None = None
    reasoning: str = ""
    done: bool = False
    chunks: int = 0

    def add(self, data):
        if not isinstance(data, dict):
            raise invalid()
        for attr, key in (("model","model"),("response_id","id")):
            value = data.get(key)
            if value is not None:
                if not isinstance(value, str) or not value or len(value)>512:
                    raise invalid()
                if getattr(self,attr) not in (None,value):
                    raise invalid()
                setattr(self,attr,value)
        if data.get("usage") is not None:
            if not isinstance(data["usage"],dict):
                raise invalid()
            self.usage = data["usage"]
        if data.get("error") is not None:
            raise LLMError("LLM_PROVIDER_ERROR", "Провайдер сообщил об ошибке в потоке.")
        choices = data.get("choices")
        if not isinstance(choices,list) or len(choices)>1:
            raise invalid()
        if not choices:
            return None
        choice = choices[0]
        if not isinstance(choice,dict) or choice.get("index",0)!=0:
            raise invalid()
        delta = choice.get("delta",{})
        if not isinstance(delta,dict):
            raise invalid()
        if delta.get("refusal"):
            raise LLMError("LLM_REFUSED","Модель отказалась выполнить запрос.")
        content = delta.get("content")
        if content is not None and not isinstance(content,str):
            raise invalid()
        reasoning = delta.get("reasoning_content")
        if reasoning is not None:
            if not isinstance(reasoning,str):
                raise invalid()
            self.reasoning += reasoning
        calls = delta.get("tool_calls",[])
        if calls is None:
            calls=[]
        if not isinstance(calls,list):
            raise invalid()
        for fragment in calls:
            if not isinstance(fragment,dict):
                raise invalid()
            idx=fragment.get("index")
            if type(idx) is not int or not 0<=idx<4:
                raise invalid()
            item=self.calls.setdefault(idx,{"id":"","type":"function","function":{"name":"","arguments":""}})
            if fragment.get("type","function")!="function":
                raise invalid()
            if "id" in fragment and fragment["id"] is not None:
                if not isinstance(fragment["id"],str):
                    raise invalid()
                item["id"]+=fragment["id"]
            function=fragment.get("function",{})
            if not isinstance(function,dict):
                raise invalid()
            for field_name in ("name","arguments"):
                part=function.get(field_name)
                if part is not None:
                    if not isinstance(part,str):
                        raise invalid()
                    item["function"][field_name]+=part
        finish=choice.get("finish_reason")
        if finish is not None:
            if self.finish is not None or not isinstance(finish,str):
                raise invalid()
            self.finish=finish
        if content:
            self.content+=content
            self.chunks+=1
        return self.content if content else None

    def validate(self):
        if not self.done:
            raise LLMError("LLM_STREAM_INTERRUPTED","Поток прерван до [DONE].",retryable=True)
        if self.finish not in ("stop","tool_calls"):
            raise LLMError("LLM_FINISH","Модель не завершила ответ штатно.")
        if self.finish=="stop" and (self.calls or not self.content):
            raise invalid()
        if self.finish=="tool_calls" and not self.calls:
            raise invalid()
        if sorted(self.calls)!=list(range(len(self.calls))):
            raise invalid()
        ids=set()
        for call in self.calls.values():
            if not call["id"] or len(call["id"])>512 or call["id"] in ids:
                raise invalid()
            ids.add(call["id"])
            if not call["function"]["name"] or not isinstance(strict_json(call["function"]["arguments"]),dict):
                raise invalid()

    def assistant_message(self):
        message={"role":"assistant","content":self.content or None}
        if self.calls:
            message["tool_calls"]=[self.calls[i] for i in sorted(self.calls)]
        if self.reasoning:
            message["reasoning_content"]=self.reasoning
        return message


HTTP_ERRORS={401:("LLM_INVALID_KEY","Провайдер отклонил API-ключ."),
             402:("LLM_FUNDS","Недостаточно средств или исчерпан лимит ключа."),
             403:("LLM_FORBIDDEN","Доступ к модели запрещён."),
             429:("LLM_RATE_LIMIT","Polza ограничила частоту запросов."),
             400:("LLM_REQUEST_REJECTED","Polza отклонила параметры модели. Совместимость не подтверждена."),
             404:("LLM_MODEL_NOT_FOUND","Выбранная модель или endpoint недоступны.")}


class PolzaLLM:
    def __init__(self, settings, transport=None):
        self.settings=settings
        self.journal=settings.db.journal
        self.transport=transport if transport is not None else http_transport

    def event(self, context, step, result, **kwargs):
        self.journal.write(level="ERROR" if result=="error" else "INFO",
            component="llm",operation="polza.chat.completions",step=step,
            context=context,result=result,**kwargs)

    async def stream_call(self, context, identity, model, payload):
        """One logical model step; one audited attempt, no automatic retry.

        Event kinds: reset (retry), content (cumulative source text), cost,
        complete (validated stream envelope), error (safe terminal error).
        Actual application schema is validated by the caller.
        """
        attempt=1
        ctx=replace(context,call_id=uuid4().hex,attempt=attempt)
        # Read/decrypt current key before each paid attempt. Deletion or
        # replacement between steps/retries must stop the next call.
        api_key=self.settings.llm_key(ctx, identity, model)
        if context.dialog_id is not None and safe_raw(payload,api_key)!=payload:
            raise LLMError("SECRET_IN_CONTEXT","Контекст содержит недопустимые секретные данные.")
        is_yandex=model==YANDEX_LLM
        endpoint=URL
        transport=self.transport
        calculate_cost=cost_from_usage
        session_headers={}
        if is_yandex:
            folder=self.settings.yandex_folder(ctx,identity)
            endpoint=yandex.LLM_URL
            payload={**payload,"model":f"gpt://{folder}/deepseek-v4.1-flash",
                     "stream_options":{"include_usage":True},"parallel_tool_calls":False}
            session_headers={"x-session-id":ctx.dialog_id} if ctx.dialog_id else {}
            transport=lambda key,body: yandex.request(endpoint,key,headers=session_headers,json=body)
            calculate_cost=yandex.llm_cost
        completion=Completion()
        problem=None
        http_status=None
        start=time.monotonic()
        self.event(ctx,"request","started",
            request={"method":"POST","url":endpoint,"authorization":"[REDACTED]",
                     "payload":safe_raw(payload,api_key),
                     **({"headers":session_headers} if session_headers else {})},next_action="send")
        self.settings.record_usage(ctx,key_id=identity,role="llm",model=model,
            cost=Cost("unknown",None,"attempt_started"),status="unknown",
            provider="yandex" if is_yandex else "polza")
        first_content=False
        reasoning_seen=False
        loop=asyncio.get_running_loop()
        deadline=loop.time()+DEADLINE
        first_deadline=min(deadline,loop.time()+FIRST_RESPONSE_TIMEOUT)
        try:
            async with asyncio.timeout_at(first_deadline) as timer:
                async with transport(api_key,payload) as response:
                    http_status=response.status_code
                    media=response.headers.get("content-type","").split(";",1)[0].strip().lower()
                    self.event(ctx,"http_headers","ok",
                        response={"status":http_status,"media_type":media},next_action="read")
                    if http_status!=200 or media!="text/event-stream":
                        raw=bytearray()
                        async for chunk in response.aiter_bytes():
                            raw.extend(chunk[:MAX_BODY+1-len(raw)])
                            if len(raw)>MAX_BODY:
                                break
                        body=bytes(raw[:MAX_BODY]).decode("utf-8","replace")
                        self.event(ctx,"raw_response","ok",response={"body":safe_raw(body,api_key),
                            "truncated":len(raw)>MAX_BODY},next_action="classify")
                        if len(raw)<=MAX_BODY:
                            try:
                                parsed=strict_json(body)
                                if isinstance(parsed,dict) and isinstance(parsed.get("usage"),dict):
                                    completion.usage=parsed["usage"]
                            except LLMError:
                                pass
                        if http_status!=200:
                            code,msg=HTTP_ERRORS.get(http_status,("LLM_HTTP_ERROR","Провайдер вернул ошибку HTTP."))
                            raise LLMError(code,msg)
                        raise LLMError("LLM_NOT_SSE","Провайдер не вернул поток SSE.")
                    frame=[]
                    count=0
                    async for line in lines(response):
                        count+=1
                        if count>MAX_FRAMES:
                            raise LLMError("LLM_LIMIT","Слишком много строк SSE.")
                        if line:
                            # Keep actual provider lines before processing.
                            self.event(ctx,"raw_frame","ok",response={"line":safe_raw(line,api_key)},next_action="parse")
                        if line.startswith("data:"):
                            frame.append(line[5:].removeprefix(" "))
                        elif line=="" and frame:
                            data="\n".join(frame)
                            frame=[]
                            if data=="[DONE]":
                                completion.done=True
                                break
                            content=completion.add(strict_json(data))
                            # Headers, keepalives, provider status and
                            # reasoning alone do not constitute an answer.
                            if completion.reasoning and not reasoning_seen:
                                reasoning_seen=True
                                yield ("progress",{"message":"Модель рассуждает…"})
                            if not first_content and (completion.content.strip() or any(
                                    c["function"]["arguments"].strip() for c in completion.calls.values())):
                                if loop.time()>=first_deadline:
                                    raise TimeoutError()
                                first_content=True
                                timer.reschedule(deadline)
                                yield ("progress",{"message":"Получаю ответ модели…"})
                            if content is not None:
                                # Never yield a reflected key. The probe also
                                # verifies every displayed character against MCP.
                                if safe_raw(content,api_key)!=content:
                                    raise LLMError("LLM_SECRET_REFLECTION","Получен недопустимый ответ модели.")
                                yield ("content",content)
                        elif line and not line.startswith((":","event:","id:","retry:")):
                            raise invalid()
                    completion.validate()
                    if (safe_raw(completion.assistant_message(),api_key)!=completion.assistant_message()
                        or safe_raw(completion.model,api_key)!=completion.model
                        or safe_raw(completion.response_id,api_key)!=completion.response_id):
                        raise LLMError("LLM_SECRET_REFLECTION","Получен недопустимый ответ модели.")
        except (httpx.TransportError,TimeoutError) as exc:
            if http_status is not None and http_status!=200:
                code,msg=HTTP_ERRORS.get(http_status,("LLM_HTTP_ERROR","Провайдер вернул ошибку HTTP."))
                problem=LLMError(code,msg)
            elif isinstance(exc,TimeoutError):
                problem=LLMError("LLM_TIMEOUT" if first_content else "LLM_FIRST_RESPONSE_TIMEOUT",
                    "Превышено время получения ответа модели." if first_content else
                    "За 30 секунд модель не вернула текст или аргументы инструмента. Запрос остановлен; автоматического повтора нет.")
            else:
                problem=LLMError("LLM_TRANSPORT","Транспортный сбой при обращении к провайдеру. Автоматического повтора нет.")
        except LLMError as exc:
            problem=exc
        except JournalUnavailable:
            # The durable pending row remains unknown. No next attempt.
            raise
        except (asyncio.CancelledError,GeneratorExit):
            self.settings.finish_attempt(ctx,calculate_cost(completion.usage),"unknown")
            self.event(ctx,"response","error",duration_ms=round((time.monotonic()-start)*1000,3),
                error={"code":"LLM_INTERRUPTED","source":"transport","last_step":"stream"},
                cost=calculate_cost(completion.usage),next_action="stop")
            raise
        except Exception as exc:
            problem=LLMError("LLM_INTERNAL","Внутренняя ошибка обработки потока.")
            self.event(ctx,"diagnostic","error",error={"code":problem.code,"source":"llm",
                "location":error_location(exc)},next_action="stop")
        cost=calculate_cost(completion.usage)
        self.settings.finish_attempt(ctx,cost,"error" if problem else "ok")
        self.event(ctx,"response","error" if problem else "ok",
            duration_ms=round((time.monotonic()-start)*1000,3),
            response={"http_status":http_status,"id":safe_raw(completion.response_id,api_key),
                      "requested_model":model,"actual_model":safe_raw(completion.model,api_key),
                      "finish_reason":completion.finish,"usage":safe_raw(completion.usage,api_key),
                      "done":completion.done,"content_chunks":completion.chunks},
            error={"code":problem.code,"source":"llm","last_step":"stream"} if problem else None,
            cost=cost,next_action="complete_or_stop")
        yield ("cost",{"attempt":attempt,"call_id":ctx.call_id,"cost":cost.to_json(),
                      "totals":self.settings.totals(ctx,identity,"llm",model)})
        # Cost is delivered before the bounded metadata request.
        if not is_yandex:
            yield ("progress",{"message":"Запрос завершён; обновляю сведения о расходах…"})
            metadata=await asyncio.to_thread(self.settings.refresh_usage,ctx,identity)
            if metadata is not None:
                yield ("key_usage",metadata)
        if problem is None:
            yield ("complete",completion)
            return
        yield ("error",problem)
        return
