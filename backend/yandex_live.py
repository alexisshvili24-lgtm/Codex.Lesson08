"""Local WebSocket bridge for one continuous Yandex voice conversation."""
import asyncio
import base64
from contextlib import aclosing
from dataclasses import replace
import json
import re
from uuid import uuid4

from fastapi import WebSocketDisconnect
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from .contracts import Cost, Operation
from .dialog_agent import TurnInput
from .settings import YANDEX_LLM, SettingsError
from .journal import error_location, redact

MODEL = "speech-realtime-deepseek-v4-flash"


def local_connection(socket):
    host = socket.headers.get("host", "")
    return (socket.client is not None and socket.client.host in ("127.0.0.1", "::1")
            and re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host) is not None
            and socket.headers.get("origin") == "http://" + host)


def session_config(voice):
    return {"type":"session.update","session":{
        "type":"realtime","output_modalities":["audio"],
        "instructions":(
            "Ты русскоязычный администратор ресторана. Веди живой краткий разговор. "
            "Для каждой реплики гостя вызови restaurant_request ровно один раз. "
            "Сервер получает исходную расшифровку и сам проверяет параметры и подтверждение. "
            "Озвучивай полученный ответ, включая уточняющие вопросы. "
            "О создании или отмене брони сообщай только по результату функции. "
            "При перебивании слушай новую реплику. Не повторяй запись брони самостоятельно."),
        "audio":{"input":{"format":{"type":"audio/pcm","rate":24000},
                          "turn_detection":{"type":"server_vad","threshold":0.5,
                                            "silence_duration_ms":500}},
                 "output":{"format":{"type":"audio/pcm","rate":24000},"voice":voice}},
        "tools":[{"type":"function","name":"restaurant_request",
                  "description":"Обработать текущую реплику гостя через локальный диалог ресторана.",
                  "parameters":{"type":"object","properties":{},"additionalProperties":False}}]}}


async def run(socket, dialog_id, settings, agent, journal, session_lock):
    if not local_connection(socket) or not re.fullmatch(r"[a-f0-9]{32}", dialog_id):
        await socket.close(code=1008)
        return
    await socket.accept()
    ctx = Operation.new(dialog_id=dialog_id)
    if session_lock.locked():
        await socket.send_json({"type":"error","message":"Голосовая сессия уже открыта."})
        await socket.close()
        return
    async with session_lock:
        pending = set()
        call = replace(ctx, call_id=uuid4().hex)
        recorded = False
        try:
            identity, model = settings.llm_identity(ctx)
            if model != YANDEX_LLM:
                raise SettingsError("PROVIDER","Выберите Яндекс в настройках.",409)
            key = settings.llm_key(ctx,identity,model)
            folder = settings.yandex_folder(ctx,identity)
            _, _, voice = settings.tts_assignment(ctx)
            if voice not in ("alena","filipp"):
                raise SettingsError("VOICE","Выберите Алёну или Филиппа в настройках.",409)
            agent.store.get(ctx,dialog_id)
            endpoint = f"wss://ai.api.cloud.yandex.net/v1/realtime/openai?model=gpt://{folder}/{MODEL}"
            journal.write(level="INFO",component="yandex_live",operation="session",step="connect",
                          context=ctx,result="started",request={"model":MODEL})
            async with connect(endpoint,additional_headers={"Authorization":"Api-Key "+key},
                               max_size=2*1024*1024,open_timeout=15,proxy=None) as upstream:
                settings.record_usage(call,key_id=identity,role="llm",model="yandex/"+MODEL,
                                      provider="yandex",cost=Cost("unknown",None,"realtime_session"),
                                      status="unknown")
                recorded = True
                config=session_config(voice)
                journal.write(level="INFO",component="yandex_live",operation="session",step="configure",
                              context=ctx,result="started",request=config)
                await upstream.send(json.dumps(config,ensure_ascii=False))
                state = {"transcript":None,"version":0,"consumed":0,"epoch":0,"audio":True,
                         "transcript_epoch":-1}
                input_epochs={}
                available = asyncio.Event()
                seen = set()

                async def process_tool(item):
                    if item.get("name") != "restaurant_request":
                        raise ValueError("Unexpected realtime tool")
                    call_id = item.get("call_id")
                    if not isinstance(call_id,str) or not 1 <= len(call_id) <= 200 or call_id in seen:
                        raise ValueError("Repeated realtime tool")
                    seen.add(call_id)
                    if len(seen)>200:
                        raise ValueError("Session turn limit")
                    epoch=state["epoch"]
                    try:
                        async with asyncio.timeout(5):
                            await available.wait()
                        if state["version"]<=state["consumed"] or state["transcript_epoch"]!=epoch:
                            raise ValueError("No fresh transcript")
                        version=state["version"]
                        text=state["transcript"]
                        state["consumed"]=version
                        available.clear()
                        journal.write(level="INFO",component="yandex_live",operation="tool",step="request",
                                      context=ctx,result="received",request={"name":"restaurant_request",
                                      "input_version":version})
                        # Revalidate key/provider before any operation that could create a booking.
                        settings.llm_key(ctx,identity,model)
                        prior=agent.store.get(ctx,dialog_id)
                        proposal=prior["proposal"]
                        inp=TurnInput(dialog_id=dialog_id,turn_id=uuid4().hex,text=text,
                                      proposal_id=proposal["id"] if proposal else None)
                        reply=None
                        async with aclosing(agent.run(ctx,inp)) as events:
                            async for chunk in events:
                                event=json.loads(chunk)
                                if event["type"]=="error":
                                    reply=event["message"]
                                elif event["type"]=="result":
                                    reply=next(t["reply_text"] for t in event["dialog"]["turns"]
                                               if t["turn_id"]==inp.turn_id)
                                    await socket.send_json({"type":"dialog","data":event["dialog"]})
                        if reply is None:
                            raise ValueError("No dialog result")
                        await upstream.send(json.dumps({"type":"conversation.item.create","item":{
                            "type":"function_call_output","call_id":call_id,"output":reply}},ensure_ascii=False))
                        if epoch==state["epoch"]:
                            await upstream.send(json.dumps({"type":"response.create"}))
                    except (TimeoutError,ValueError):
                        await upstream.send(json.dumps({"type":"conversation.item.create","item":{
                            "type":"function_call_output","call_id":call_id,
                            "output":"Не удалось однозначно определить реплику. Попроси повторить её."}},ensure_ascii=False))
                        await upstream.send(json.dumps({"type":"response.create"}))

                async def uplink():
                    while True:
                        chunk=await socket.receive_bytes()
                        if not 0 < len(chunk) <= 24000 or len(chunk)%2:
                            raise ValueError("Invalid PCM chunk")
                        settings.llm_key(ctx,identity,model)
                        await upstream.send(json.dumps({"type":"input_audio_buffer.append",
                                                       "audio":base64.b64encode(chunk).decode("ascii")}))

                async def downlink():
                    async for raw in upstream:
                        event=json.loads(raw)
                        kind=event.get("type")
                        if kind=="session.updated":
                            await socket.send_json({"type":"ready"})
                        elif kind=="input_audio_buffer.speech_started":
                            state["epoch"]+=1
                            state["audio"]=False
                            input_epochs[event.get("item_id")]=state["epoch"]
                            await socket.send_json({"type":"interrupted"})
                        elif kind=="response.created":
                            state["audio"]=True
                        elif kind=="conversation.item.input_audio_transcription.completed":
                            text=agent.protect_text(ctx,event.get("transcript",""))
                            if not text.strip() or len(text)>4000:
                                raise ValueError("Invalid transcript")
                            state["transcript"]=text
                            state["transcript_epoch"]=input_epochs.get(event.get("item_id"),state["epoch"])
                            state["version"]+=1
                            available.set()
                            await socket.send_json({"type":"transcript","text":text})
                        elif kind=="response.output_audio.delta" and state["audio"]:
                            audio=event.get("delta")
                            if not isinstance(audio,str) or len(audio)>2*1024*1024:
                                raise ValueError("Invalid audio")
                            await socket.send_json({"type":"audio","audio":audio})
                        elif kind=="response.output_item.done" and event.get("item",{}).get("type")=="function_call":
                            task=asyncio.create_task(process_tool(event["item"]))
                            pending.add(task)
                            # Exceptions are collected by the main loop, not discarded.
                        elif kind=="response.done":
                            journal.write(level="INFO",component="yandex_live",operation="response",step="usage",
                                          context=ctx,result="received",
                                          response={"usage":event.get("response",{}).get("usage")})
                        elif kind=="error":
                            provider_error=event.get("error",{})
                            journal.write(level="ERROR",component="yandex_live",operation="session",step="provider",
                                          context=ctx,result="error",error={
                                              "code":redact(str(provider_error.get("code","PROVIDER_ERROR"))[:200],(key,)),
                                              "message":redact(str(provider_error.get("message",""))[:3000],(key,))})
                            raise ValueError("Yandex realtime error")

                tasks={asyncio.create_task(uplink()),asyncio.create_task(downlink())}
                try:
                    async with asyncio.timeout(900):
                        while True:
                            done,_=await asyncio.wait(tasks|pending,timeout=0.25,return_when=asyncio.FIRST_COMPLETED)
                            for task in done:
                                task.result()
                                if task in tasks:
                                    return
                                pending.discard(task)
                finally:
                    for task in tasks|pending:
                        task.cancel()
                    await asyncio.gather(*tasks,*pending,return_exceptions=True)
        except (WebSocketDisconnect,WebSocketException,SettingsError,ValueError,TimeoutError,OSError) as exc:
            journal.write(level="ERROR",component="yandex_live",operation="session",step="closed",
                          context=ctx,result="error",error={"code":type(exc).__name__,"location":error_location(exc)})
            try:
                await socket.send_json({"type":"error","message":
                    str(exc) if isinstance(exc,SettingsError) else
                    "Голосовая сессия прервана. Проверьте историю и состояние брони перед новым подключением."})
            except (RuntimeError,WebSocketDisconnect):
                pass
        except Exception as exc:
            journal.write(level="ERROR",component="yandex_live",operation="session",step="failed",
                          context=ctx,result="error",error={"code":type(exc).__name__,"location":error_location(exc)})
            try:
                await socket.send_json({"type":"error","message":
                    "Не удалось завершить голосовую операцию. Проверьте историю диалога перед повтором."})
            except (RuntimeError,WebSocketDisconnect):
                pass
        finally:
            if recorded:
                settings.finish_attempt(call,Cost("unknown",None,"realtime_usage_unpriced"),"unknown")
            try:
                await socket.close()
            except (RuntimeError,WebSocketDisconnect):
                pass
