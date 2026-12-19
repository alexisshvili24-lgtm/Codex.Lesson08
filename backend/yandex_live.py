"""Local duplex transport for the independent Realtime dispatcher."""
import asyncio
import base64
from dataclasses import replace
import json
import re
import time
from uuid import uuid4

from fastapi import WebSocketDisconnect
from websockets.asyncio.client import connect

from .contracts import Cost, Operation
from .settings import YANDEX_LLM, SettingsError
from .journal import error_location, redact
from .realtime_restaurant import RealtimeRestaurant, INSTRUCTIONS
from .realtime_session import RealtimeSession
from .realtime_cost import MODEL, RealtimeMeter

PAUSE_MS = 2000
SAMPLE_RATES = (24000,44100)


def local_connection(socket):
    host = socket.headers.get("host", "")
    return (socket.client is not None and socket.client.host in ("127.0.0.1", "::1")
            and re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host) is not None
            and socket.headers.get("origin") == "http://" + host)


def audio_configuration(message):
    if message.get("type")=="websocket.disconnect":
        raise WebSocketDisconnect()
    raw=message.get("text","")
    if not isinstance(raw,str) or len(raw)>2000:
        raise ValueError("Invalid audio configuration")
    event=json.loads(raw)
    fields={"type","sample_rate","native_rate","capture_rate","echo_cancellation","noise_suppression","auto_gain_control"}
    if (not isinstance(event,dict) or set(event)-fields or event.get("type")!="audio_config"
            or type(event.get("sample_rate")) is not int or event["sample_rate"] not in SAMPLE_RATES):
        raise ValueError("Unsupported audio clock")
    native=event.get("native_rate",event["sample_rate"])
    if type(native) is not int or (native,event["sample_rate"]) not in ((24000,24000),(44100,44100),(48000,24000)):
        raise ValueError("Unsupported native audio clock")
    capture_rate=event.get("capture_rate")
    if capture_rate is not None and (type(capture_rate) is not int or not 8000<=capture_rate<=192000):
        raise ValueError("Invalid microphone clock")
    echo=event.get("echo_cancellation")
    if not (echo is None or type(echo) is bool or echo in ("all","remote-only")):
        raise ValueError("Invalid echo setting")
    for name in ("noise_suppression","auto_gain_control"):
        if event.get(name) is not None and type(event[name]) is not bool:
            raise ValueError("Invalid capture setting")
    if echo is False:
        raise SettingsError("AUDIO_ECHO_DISABLED","Браузер отключил эхоподавление микрофона.",409)
    return event


def session_config(voice,sample_rate=24000):
    if type(sample_rate) is not int or sample_rate not in SAMPLE_RATES:
        raise ValueError("Unsupported audio clock")
    return {"type":"session.update","session":{
        "type":"realtime","output_modalities":["audio"],"instructions":INSTRUCTIONS,
        "audio":{"input":{"format":{"type":"audio/pcm","rate":sample_rate},"languages":["ru"],
                          "turn_detection":{"type":"server_vad","threshold":0.6,
                                            "silence_duration_ms":PAUSE_MS}},
                 "output":{"format":{"type":"audio/pcm","rate":sample_rate},"voice":voice}},
        "tools":[]}}


def validate_audio_clock(event,sample_rate):
    audio=event.get("session",{}).get("audio",{})
    for direction in ("input","output"):
        fmt=audio.get(direction,{}).get("format",{})
        # Yandex accepts configured rates but returns rate:null in the ACK.
        # An absent echo is not evidence that the audio clock was changed.
        if fmt.get("type")!="audio/pcm" or fmt.get("rate") not in (None,sample_rate):
            raise ValueError("Provider changed audio format/rate")


async def run(socket, dialog_id, settings, mcp, journal, session_lock):
    if not local_connection(socket) or not re.fullmatch(r"[a-f0-9]{32}", dialog_id):
        await socket.close(code=1008)
        return
    await socket.accept()
    if session_lock.locked():
        await socket.send_json({"type":"error","message":"Другая операция уже выполняется. Дождитесь завершения."})
        await socket.close()
        return
    ctx = Operation.new(dialog_id=dialog_id)
    async with session_lock:
        call = replace(ctx, call_id=uuid4().hex)
        recorded = False
        graceful = False
        service = RealtimeRestaurant(settings,mcp)
        dispatcher = None
        tasks = set()
        try:
            async with asyncio.timeout(10):
                capture=audio_configuration(await socket.receive())
            sample_rate=capture["sample_rate"]
            journal.write(level="INFO",component="yandex_live",operation="session",step="audio_config",
                          context=ctx,result="received",request=capture)
            identity, model = settings.llm_identity(ctx)
            if model != YANDEX_LLM:
                raise SettingsError("PROVIDER","Выберите Яндекс в настройках.",409)
            key = settings.llm_key(ctx,identity,model)
            folder = settings.yandex_folder(ctx,identity)
            _, _, voice = settings.tts_assignment(ctx)
            if voice not in ("alena","filipp"):
                raise SettingsError("VOICE","Выберите Алёну или Филиппа в настройках.",409)
            service.store.get(ctx,dialog_id)
            endpoint = f"wss://ai.api.cloud.yandex.net/v1/realtime/openai?model=gpt://{folder}/{MODEL}"
            async with connect(endpoint,additional_headers={"Authorization":"Api-Key "+key},
                               max_size=2*1024*1024,open_timeout=15,proxy=None) as upstream:
                settings.record_usage(call,key_id=identity,role="llm",model="yandex/"+MODEL,
                                      provider="yandex",cost=Cost("unknown",None,"attempt_started"),
                                      status="unknown")
                meter=RealtimeMeter(settings,call,identity,sample_rate)
                recorded = True

                async def send(event):
                    if event["type"]!="input_audio_buffer.append":
                        journal.write(level="INFO",component="yandex_live",operation="send",step=event["type"],
                                      context=ctx,result="prepared",request=redact(event,(key,)))
                    await upstream.send(json.dumps(event,ensure_ascii=False))

                async def browser(event):
                    if event["type"]=="dialog":
                        event["data"]["costs"]=service.store.costs(ctx,dialog_id,meter.audio_cost())
                    await socket.send_json(event)

                dispatcher = RealtimeSession(ctx,service,journal,send,browser,sample_rate=sample_rate)
                dispatcher.pause=PAUSE_MS/1000
                await send(session_config(voice,sample_rate))
                events = asyncio.Queue(maxsize=64)

                async def read_browser():
                    try:
                        while True:
                            message = await socket.receive()
                            if message["type"]=="websocket.disconnect":
                                raise WebSocketDisconnect()
                            chunk = message.get("bytes")
                            if chunk is not None:
                                if not 0<len(chunk)<=24000 or len(chunk)%2:
                                    raise ValueError("Invalid PCM chunk")
                                settings.llm_key(ctx,identity,model)
                                if max(map(abs,memoryview(chunk).cast("h")))>=450:
                                    dispatcher.last_voice=time.monotonic()
                                await send({"type":"input_audio_buffer.append",
                                            "audio":base64.b64encode(chunk).decode("ascii")})
                                meter.sent+=len(chunk)
                            else:
                                text = message.get("text","")
                                if len(text)>2000:
                                    raise ValueError("Playback control limit")
                                event = json.loads(text)
                                if event=={"type":"finish"}:
                                    await events.put(("finish",None))
                                    return
                                if not isinstance(event,dict) or event.get("type") not in (
                                        "playback_interrupted","playback_completed","proposal_presented"):
                                    raise ValueError("Invalid playback control")
                                await events.put(("browser",event))
                    except Exception as exc:
                        await events.put(("closed",exc))

                async def read_provider():
                    try:
                        configured=False
                        async for raw in upstream:
                            event = json.loads(raw)
                            kind=event.get("type")
                            if kind=="response.created":
                                meter.pending.add(event["response"]["id"])
                            elif kind=="response.output_audio.delta":
                                meter.received+=len(base64.b64decode(event["delta"],validate=True))
                            elif kind=="response.done":
                                meter.finish_response(event["response"])
                            if event.get("type")=="session.updated":
                                validate_audio_clock(event,sample_rate)
                                if not configured:
                                    configured=True
                                    journal.write(level="INFO",component="yandex_live",operation="session",step="audio_clock",
                                        context=ctx,result="accepted",response={"requested_rate":sample_rate,
                                            "reported_input_rate":event["session"]["audio"]["input"]["format"].get("rate"),
                                            "reported_output_rate":event["session"]["audio"]["output"]["format"].get("rate")})
                            if event.get("type")=="conversation.item.input_audio_transcription.completed":
                                service.protect_text(ctx,event.get("transcript",""))
                            await events.put(("provider",redact(event,(key,))))
                        await events.put(("closed",ValueError("Provider stream ended")))
                    except Exception as exc:
                        await events.put(("closed",exc))

                tasks = {asyncio.create_task(read_browser()),asyncio.create_task(read_provider())}
                next_event = asyncio.create_task(events.get())
                tasks.add(next_event)
                ready = False
                async with asyncio.timeout(900):
                    while True:
                        watched = {next_event}
                        if dispatcher.tool_task:
                            watched.add(dispatcher.tool_task)
                        done,_ = await asyncio.wait(watched,timeout=0.25,return_when=asyncio.FIRST_COMPLETED)
                        if next_event in done:
                            source,event = next_event.result()
                            tasks.discard(next_event)
                            next_event = asyncio.create_task(events.get())
                            tasks.add(next_event)
                            if source=="closed":
                                raise event
                            if source=="finish":
                                graceful = True
                                break
                            if source=="browser":
                                await dispatcher.playback(event)
                            else:
                                if event.get("type")=="session.updated" and not ready:
                                    ready = True
                                    await socket.send_json({"type":"ready","sample_rate":sample_rate})
                                await dispatcher.event(event)
                                if event.get("type")=="response.done":
                                    await browser({"type":"cost","dialog_id":dialog_id,
                                        "costs":service.store.costs(ctx,dialog_id,meter.audio_cost())})
                        if dispatcher.tool_task and dispatcher.tool_task in done:
                            await dispatcher.tool_completed(dispatcher.tool_task.result())
                        if not done and dispatcher.current is None and dispatcher.turns:
                            await dispatcher.pump()
                        dispatcher.check_deadline()
        except WebSocketDisconnect:
            journal.write(level="INFO",component="yandex_live",operation="session",step="disconnected",
                          context=ctx,result="closed",next_action="finish_inflight_tool")
        except Exception as exc:
            journal.write(level="ERROR",component="yandex_live",operation="session",step="failed",
                          context=ctx,result="error",error={"code":getattr(exc,"code",type(exc).__name__),
                                                           "location":error_location(exc)})
            try:
                await socket.send_json({"type":"error","message":
                    str(exc) if isinstance(exc,SettingsError) else
                    "Голосовая сессия прервана. Проверьте историю и состояние брони перед новым подключением."})
            except (RuntimeError,WebSocketDisconnect):
                pass
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            # Keep any in-flight MCP write alive on interruption/disconnection.
            # Its own MCP timeout is bounded; storage finishes before releasing
            # the common operation lock. There is no automatic write retry.
            if dispatcher and dispatcher.tool_task:
                try:
                    await dispatcher.tool_task
                except Exception as exc:
                    journal.write(level="ERROR",component="yandex_live",operation="tool",step="shutdown",
                                  context=ctx,result="error",error={"code":getattr(exc,"code",type(exc).__name__),
                                                                   "location":error_location(exc)})
            if dispatcher:
                for turn in dispatcher.turns:
                    if turn.text is not None:
                        try:
                            service.abandon(turn.ctx,turn.text)
                        except Exception as exc:
                            journal.write(level="ERROR",component="yandex_live",operation="queue",step="save_unprocessed",
                                context=turn.ctx,result="error",error={"code":getattr(exc,"code",type(exc).__name__),
                                                                       "location":error_location(exc)})
            if recorded:
                meter.close()
            try:
                if recorded and graceful:
                    await socket.send_json({"type":"cost","dialog_id":dialog_id,
                                            "costs":service.store.costs(ctx,dialog_id)})
                await socket.close()
            except (RuntimeError,WebSocketDisconnect):
                pass
