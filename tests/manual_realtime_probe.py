"""Opt-in PAID native Realtime probe using saved Yandex credentials.

No microphone and no production booking writes. Default is a read-only schedule
question; --booking checks booking/lookup in an isolated temporary restaurant. Provider JSON is audited
with the application journal; generated audio bytes are never logged.
Run from the application root with its Python: python -B tests/manual_realtime_probe.py
"""
import asyncio
import base64
from array import array
import argparse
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
from backend.yandex_live import session_config, validate_audio_clock, MODEL
from backend.yandex import TTS_URL, tts_cost
from backend.settings import YANDEX_TTS


async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio",action="store_true")
    parser.add_argument("--barge",action="store_true")
    parser.add_argument("--rate",type=int,choices=(24000,44100),default=24000)
    parser.add_argument("--handshake",action="store_true",help="Only configure audio, without synthesis or generation")
    parser.add_argument("--booking",action="store_true",help="Book exactly once and find it in an isolated temporary restaurant")
    parser.add_argument("--burst-booking",action="store_true",help="With --booking, queue duration and confirmation fragments before planning completes")
    parser.add_argument("--change-booking",action="store_true",help="With --booking, cancel the old booking and confirm a replacement in temporary SQLite")
    parser.add_argument("--clarify-booking",action="store_true",help="With --booking, decline an offer and accept again without a name before supplying it")
    args=parser.parse_args()
    if args.burst_booking and not args.booking:
        parser.error("--burst-booking requires --booking")
    if args.change_booking and (not args.booking or args.burst_booking):
        parser.error("--change-booking requires --booking and cannot combine with --burst-booking")
    if args.clarify_booking and (not args.booking or args.burst_booking or args.change_booking):
        parser.error("--clarify-booking requires --booking alone")
    if args.booking and (args.audio or args.barge or args.handshake):
        parser.error("--booking cannot be combined with audio/barge/handshake")
    rate=args.rate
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
    barge=args.barge
    if (args.audio or barge) and not args.handshake:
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
        # SpeechKit v1 input fixture is 16 kHz. Only this diagnostic upsamples
        # it; the browser sends its native audio rate without any resampling.
        source=array("h",response.content)
        if sys.byteorder!="little": source.byteswap()
        samples=array("h")
        for index in range(len(source)*rate//16000):
            base,remainder=divmod(index*16000,rate)
            samples.append(round((source[base]*(rate-remainder)+source[min(base+1,len(source)-1)]*remainder)/rate))
        if sys.byteorder!="little": samples.byteswap()
        pcm=samples.tobytes()+bytes(rate*2)
    with TemporaryDirectory() as tmp:
        db=Database(Config(db_path=Path(tmp)/"probe.sqlite3"),journal)
        db.initialize(lookup)
        settings=SettingsService(db)
        settings.llm_identity=lambda ctx:(identity,model)
        settings.llm_key=lambda *args:key
        service=RealtimeRestaurant(settings,RestaurantMCP(db))
        booking_inputs=None
        if args.booking:
            from backend.dialog_agent import allowed_dates
            monday=next(day for day,label in allowed_dates(service.store.now()).items()
                        if label=="понедельник" and day!=service.store.now().date().isoformat())
            booking_inputs=[f"Хочу забронировать столик на понедельник {monday}, на четверых с 15 до 17",
                            "Константин","Да всё верно да бронируй","Привет какие брони у меня есть"]
            if args.burst_booking:
                booking_inputs=[f"Хочу столик на понедельник {monday}, на восемь человек с 17:00",
                                "Константин","На два","На два часа","Подтверждаю",
                                "Подтверждаю бронируй","Какая у меня бронь?"]
            if args.change_booking:
                booking_inputs[3:3]=["Отмени предыдущую бронь и сделай с 17 до 19", "Да, подтверждаю новую бронь"]
            if args.clarify_booking:
                booking_inputs=[f"Хочу забронировать на понедельник {monday}, на троих с 17 до 20",
                    "Нет",f"Ладно, подбери тот же вариант на понедельник {monday} на троих с 17 до 20",
                    "Хорошо создавай да да да создай","Константин","Да, подтверждаю","Какая у меня бронь?"]
            text=booking_inputs[0]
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
            dispatcher=RealtimeSession(ctx,service,journal,send,emit,sample_rate=rate)
            await send(session_config("filipp",rate))
            async with asyncio.timeout(120 if args.change_booking or args.clarify_booking else 75):
                while True:
                    event=json.loads(await ws.recv())
                    if event["type"]=="error":
                        raise RuntimeError(redact(event,(key,)))
                    if event["type"]=="session.updated":
                        audio=event.get("session",{}).get("audio",{})
                        formats={direction:audio.get(direction,{}).get("format") for direction in ("input","output")}
                        journal.write(level="INFO",component="realtime_probe",operation="configure",step="audio_clock",
                            context=ctx,result="received",response=formats)
                        print("PROVIDER_AUDIO_CLOCK",json.dumps(formats))
                        validate_audio_clock(event,rate)
                        if args.handshake:return
                        break
                production.record_usage(usage,key_id=identity,role="llm",model="yandex/"+MODEL,
                    provider="yandex",cost=Cost("unknown",None,"attempt_started"),status="unknown")
                try:
                    feeder=None
                    input_index=0
                    last_result=None
                    guarded_speech=0
                    if pcm is None:
                        await send({"type":"conversation.item.create","item":{"id":"synthetic-read-only-input","type":"message","role":"user",
                            "content":[{"type":"input_text","text":text}]}})
                        await dispatcher.event({"type":"conversation.item.input_audio_transcription.completed",
                            "item_id":"synthetic-read-only-input","transcript":text})
                    else:
                        async def feed():
                            block=rate//10*2
                            for offset in range(0,len(pcm),block):
                                # Log metadata only, never the synthesized input bytes.
                                await ws.send(json.dumps({"type":"input_audio_buffer.append",
                                    "audio":base64.b64encode(pcm[offset:offset+block]).decode("ascii")}))
                                await asyncio.sleep(0.1)
                        feeder=asyncio.create_task(feed())
                    while True:
                        event=json.loads(await ws.recv())
                        expected=None
                        completed_turn=None
                        if event.get("type")=="response.done" and dispatcher.active and dispatcher.active["mode"]=="speech":
                            expected=dispatcher.current.reply
                            completed_turn=dispatcher.current.ctx.turn_id
                        await dispatcher.event(redact(event,(key,)))
                        if expected is not None and event["response"].get("status")=="completed":
                            spoken=" ".join(c.get("transcript",c.get("text",""))
                                for i in event["response"].get("output",[]) for c in i.get("content",[]))
                            if " ".join(spoken.split())!=" ".join(expected.split()):
                                if not args.booking:
                                    raise RuntimeError("Spoken text did not match authoritative MCP result")
                                if any(e.get("turn_id")==completed_turn and e["type"]=="audio" for e in browser):
                                    raise RuntimeError("Mismatched lookup speech escaped verification")
                                guarded_speech+=1
                                print("SPEECH_BLOCKED authoritative text preserved")
                            elif args.booking:
                                # Deliberately interrupt instead of completing playback:
                                # booking must also work from the displayed proposal.
                                for ident,item in dispatcher.audio_items.items():
                                    if item["turn"].ctx.turn_id==completed_turn:
                                        await dispatcher.playback({"type":"playback_interrupted",
                                            "item_id":ident,"turn_id":completed_turn,"audio_end_ms":0})
                        if dispatcher.tool_task:
                            result=await dispatcher.tool_task
                            last_result=result
                            print("NATIVE_TOOL_RESULT",result["reply"][:300])
                            if result["dialog"]["turns"][-1]["state"]!="completed":
                                raise RuntimeError("Native intent failed validation")
                            if args.clarify_booking:
                                if input_index==1 and result["dialog"]["proposal"] is not None:
                                    raise RuntimeError("Declined offer was repeated instead of cleared")
                                if input_index==3 and (result["dialog"]["reservation"] or not result["dialog"]["proposal"] or "имя" not in result["reply"].lower()):
                                    raise RuntimeError("Missing name did not produce a normal clarification")
                            await dispatcher.tool_completed(result)
                            if args.booking and result["dialog"]["proposal"]:
                                await dispatcher.playback({"type":"proposal_presented",
                                    "proposal_id":result["dialog"]["proposal"]["id"],
                                    "turn_id":result["dialog"]["turns"][-1]["turn_id"]})
                        if not dispatcher.turns and booking_inputs and input_index+1<len(booking_inputs):
                            last=5 if args.burst_booking and input_index==1 else input_index+1
                            while input_index<last:
                                input_index+=1
                                text=booking_inputs[input_index]
                                ident="booking-input-"+str(input_index)
                                await send({"type":"conversation.item.create","item":{"id":ident,"type":"message","role":"user",
                                    "content":[{"type":"input_text","text":text}]}})
                                await dispatcher.event({"type":"conversation.item.input_audio_transcription.completed",
                                    "item_id":ident,"transcript":text})
                        target=len(booking_inputs) if booking_inputs else (2 if barge else 1)
                        if not dispatcher.turns and sum(e["type"]=="dialog" for e in browser)>=target:
                            audio=sum(e["type"]=="audio" for e in browser)
                            if not audio: raise RuntimeError("No generated audio")
                            if barge and len({e["turn_id"] for e in browser if e["type"]=="audio"})!=2:
                                raise RuntimeError("Both voice turns must receive audio")
                            if args.booking:
                                if service.heard_offer is not None:
                                    raise RuntimeError("Booking probe unexpectedly completed proposal playback")
                                reservation=service.store.get(ctx,ctx.dialog_id)["reservation"]
                                expected={"name":"Константин","guests":3 if args.clarify_booking else (8 if args.burst_booking else 4),
                                    "start_hour":17 if args.burst_booking or args.change_booking or args.clarify_booking else 15,
                                    "end_hour":20 if args.clarify_booking else (19 if args.burst_booking or args.change_booking else 17),"weekday":0}
                                if not reservation or any(reservation[k]!=v for k,v in expected.items()):
                                    raise RuntimeError("Expected booking is missing from temporary database")
                                with db.connection(ctx) as conn:
                                    writes=db.execute(conn,ctx,"SELECT COUNT(*) AS n FROM processed_operations WHERE kind='create_reservation'")
                                    cancellations=db.execute(conn,ctx,"SELECT COUNT(*) AS n FROM processed_operations WHERE kind='cancel_reservation'")
                                expected_writes=2 if args.change_booking else 1
                                if writes!=[{"n":expected_writes}] or cancellations!=[{"n":int(args.change_booking)}] or str(reservation["reservation_id"]) not in last_result["reply"]:
                                    raise RuntimeError("Booking/lookup did not verify expected create/cancel counts")
                                print("REALTIME_BOOKING_OK writes="+str(expected_writes)+" cancellations="+str(int(args.change_booking))+" reservation_id="+str(reservation["reservation_id"])+
                                      " completed_playback=false guarded_speech="+str(guarded_speech))
                            else:
                                print("REALTIME_NATIVE_READ_ONLY_OK sample_rate="+str(rate)+" audio_chunks="+str(audio))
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
