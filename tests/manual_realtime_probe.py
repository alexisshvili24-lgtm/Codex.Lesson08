"""Opt-in PAID native Realtime probe using saved Yandex credentials.

No microphone and no production booking writes. Only a read-only schedule
question against an isolated temporary restaurant. Provider JSON is audited
with the application journal; generated audio bytes are never logged.
Run from the application root with its Python: python -B tests/manual_realtime_probe.py
"""
import asyncio
import base64
from array import array
from dataclasses import replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from websockets.asyncio.client import connect
import httpx
from backend.config import Config
from backend.contracts import Operation, Cost
from backend.database import Database
from backend.journal import Journal, redact
from backend.settings import SettingsService
from backend.restaurant_mcp import RestaurantMCP
from backend.realtime_restaurant import RealtimeRestaurant
from backend.realtime_session import RealtimeSession
from backend.yandex_live import session_config, MODEL
from backend.yandex import TTS_URL, tts_cost
from backend.settings import YANDEX_TTS


async def main():
    cfg=Config()
    journal=Journal(cfg)
    production=SettingsService(Database(cfg,journal))
    lookup=Operation.new()
    identity,model=production.llm_identity(lookup)
    key=production.llm_key(lookup,identity,model)
    folder=production.yandex_folder(lookup,identity)
    journal.known_secrets=(*journal.known_secrets,key)
    text="Какие свободные столики есть завтра?"
    pcm=None
    barge="--barge" in sys.argv
    if "--audio" in sys.argv or barge:
        tts_usage=replace(lookup,call_id=uuid4().hex)
        production.record_usage(tts_usage,key_id=identity,role="tts",model=YANDEX_TTS,
            provider="yandex",cost=Cost("unknown",None,"attempt_started"),status="unknown")
        async with httpx.AsyncClient(timeout=30,trust_env=False) as client:
            response=await client.post(TTS_URL,headers={"Authorization":"Api-Key "+key},data={
                "text":text,"lang":"ru-RU","voice":"filipp","format":"lpcm",
                "sampleRateHertz":"16000","folderId":folder})
        journal.write(level="INFO",component="realtime_probe",operation="input_tts",step="response",
            context=lookup,result="received",response={"http_status":response.status_code,
                "audio_bytes":len(response.content),"error":redact(response.text,(key,)) if response.status_code!=200 else None})
        if response.status_code!=200 or not response.content or len(response.content)%2:
            raise RuntimeError("Synthetic input TTS failed")
        production.finish_attempt(tts_usage,tts_cost(text),"ok")
        # SpeechKit v1 does not synthesize 24 kHz. Resample this diagnostic
        # input from 16 to 24 kHz; browser capture itself is already 24 kHz.
        source=array("h",response.content)
        if sys.byteorder!="little": source.byteswap()
        samples=array("h")
        for index in range(len(source)*3//2):
            position=index*2
            base,remainder=divmod(position,3)
            samples.append(round((source[base]*(3-remainder)+source[min(base+1,len(source)-1)]*remainder)/3))
        if sys.byteorder!="little": samples.byteswap()
        pcm=samples.tobytes()+bytes(48000)
    with TemporaryDirectory() as tmp:
        db=Database(Config(db_path=Path(tmp)/"probe.sqlite3"),journal)
        db.initialize(lookup)
        settings=SettingsService(db)
        settings.llm_identity=lambda ctx:(identity,model)
        settings.llm_key=lambda *args:key
        service=RealtimeRestaurant(settings,RestaurantMCP(db))
        dialog=service.store.create(lookup)
        ctx=replace(lookup,dialog_id=dialog["id"])
        usage=replace(lookup,call_id=uuid4().hex)
        endpoint=f"wss://ai.api.cloud.yandex.net/v1/realtime/openai?model=gpt://{folder}/{MODEL}"
        async with connect(endpoint,additional_headers={"Authorization":"Api-Key "+key},
                           proxy=None,max_size=2097152,open_timeout=15) as ws:
            async def send(event):
                journal.write(level="INFO",component="realtime_probe",operation="send",step=event["type"],
                    context=ctx,result="prepared",request=redact(event,(key,)))
                await ws.send(json.dumps(event,ensure_ascii=False))
            browser=[]
            second_feeder=None
            async def emit(event):
                nonlocal second_feeder
                browser.append(event)
                if barge and event["type"]=="audio" and second_feeder is None:
                    # Reuse the same synthetic PCM while the first answer is
                    # being delivered. No physical microphone or speaker capture.
                    await dispatcher.playback({"type":"playback_interrupted","item_id":event["item_id"],
                        "turn_id":event["turn_id"],"audio_end_ms":0})
                    second_feeder=asyncio.create_task(feed())
            dispatcher=RealtimeSession(ctx,service,journal,send,emit)
            await send(session_config("filipp"))
            async with asyncio.timeout(75):
                while True:
                    event=json.loads(await ws.recv())
                    if event["type"]=="error":
                        raise RuntimeError(redact(event,(key,)))
                    if event["type"]=="session.updated": break
                production.record_usage(usage,key_id=identity,role="llm",model="yandex/"+MODEL,
                    provider="yandex",cost=Cost("unknown",None,"attempt_started"),status="unknown")
                try:
                    feeder=None
                    if pcm is None:
                        await send({"type":"conversation.item.create","item":{"type":"message","role":"user",
                            "content":[{"type":"input_text","text":text}]}})
                        await dispatcher.event({"type":"conversation.item.input_audio_transcription.completed",
                            "item_id":"synthetic-read-only-input","transcript":text})
                    else:
                        async def feed():
                            for offset in range(0,len(pcm),4800):
                                # Log metadata only, never the synthesized input bytes.
                                await ws.send(json.dumps({"type":"input_audio_buffer.append",
                                    "audio":base64.b64encode(pcm[offset:offset+4800]).decode("ascii")}))
                                await asyncio.sleep(0.1)
                        feeder=asyncio.create_task(feed())
                    while True:
                        event=json.loads(await ws.recv())
                        expected=None
                        if event.get("type")=="response.done" and dispatcher.active and dispatcher.active["mode"]=="speech":
                            expected=dispatcher.current.reply
                        await dispatcher.event(redact(event,(key,)))
                        if expected is not None and event["response"].get("status")=="completed":
                            spoken=" ".join(c.get("transcript",c.get("text",""))
                                for i in event["response"].get("output",[]) for c in i.get("content",[]))
                            if " ".join(spoken.split())!=" ".join(expected.split()):
                                raise RuntimeError("Spoken text did not match authoritative MCP result")
                        if dispatcher.tool_task:
                            result=await dispatcher.tool_task
                            print("NATIVE_TOOL_RESULT",result["reply"][:300])
                            if result["dialog"]["turns"][-1]["state"]!="completed":
                                raise RuntimeError("Native intent failed validation")
                            await dispatcher.tool_completed(result)
                        if not dispatcher.turns and sum(e["type"]=="dialog" for e in browser)>=(2 if barge else 1):
                            audio=sum(e["type"]=="audio" for e in browser)
                            if not audio: raise RuntimeError("No generated audio")
                            if barge and len({e["turn_id"] for e in browser if e["type"]=="audio"})!=2:
                                raise RuntimeError("Both voice turns must receive audio")
                            print("REALTIME_NATIVE_READ_ONLY_OK audio_chunks="+str(audio))
                            break
                finally:
                    if feeder:
                        feeder.cancel()
                        await asyncio.gather(feeder,return_exceptions=True)
                    if second_feeder:
                        second_feeder.cancel()
                        await asyncio.gather(second_feeder,return_exceptions=True)
                    production.finish_attempt(usage,Cost("unknown",None,"realtime_native_probe"),"unknown")


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
