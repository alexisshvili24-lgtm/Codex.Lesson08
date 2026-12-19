import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from zoneinfo import ZoneInfo

from backend.contracts import Operation
from backend.realtime_session import RealtimeSession
from backend.realtime_restaurant import RealtimeRestaurant, tools
from backend.config import Config
from backend.database import Database
from backend.journal import Journal
from backend.restaurant_mcp import RestaurantMCP
from backend.settings import SettingsService
from backend.llm_stream import LLMError
from test_backend import bounded_async
from test_settings import MemorySource, SyntheticKeyMetadata


class RealtimeQueueTests(unittest.TestCase):
    def session(self):
        self.sent=[]
        self.browser=[]
        self.auto_ack=True
        async def send(event):
            self.sent.append(event)
            if self.auto_ack and event["type"]=="session.update":
                await self.session_.event({"type":"session.updated","session":event["session"]})
            elif self.auto_ack and event["type"]=="conversation.item.create":
                await self.session_.event({"type":"conversation.item.created","item":event["item"]})
            elif self.auto_ack and event["type"]=="conversation.item.delete":
                await self.session_.event({"type":"conversation.item.deleted","item_id":event["item_id"]})
        async def browser(event): self.browser.append(event)
        self.service=Mock()
        self.service.snapshot.return_value={"reservation":None,"proposal":None}
        self.service.protect_text.side_effect=lambda ctx,text:text
        self.session_=RealtimeSession(Operation.new(dialog_id="a"*32),self.service,
                                      Mock(),send,browser)
        return self.session_

    async def utterance(self,s,ident,text=None):
        await s.event({"type":"input_audio_buffer.speech_started","item_id":ident})
        await s.event({"type":"input_audio_buffer.speech_stopped","item_id":ident})
        await s.event({"type":"input_audio_buffer.committed","item_id":ident})
        if text:
            await s.event({"type":"conversation.item.input_audio_transcription.completed",
                           "item_id":ident,"transcript":text})

    async def auto_done(self,s,ident):
        await s.event({"type":"response.created","response":{"id":ident}})
        await s.event({"type":"response.done","response":{"id":ident,"status":"cancelled"}})

    @bounded_async
    async def test_vad_silence_already_elapsed_and_later_answer_is_separate(self):
        from unittest.mock import patch
        s=self.session()
        s.pause=2
        with patch("backend.realtime_session.time",Mock()) as clock:
            clock.monotonic.return_value=1
            await s.event({"type":"input_audio_buffer.speech_started","item_id":"a"})
            s.last_voice=2
            clock.monotonic.return_value=4.05
            await s.event({"type":"input_audio_buffer.speech_stopped","item_id":"a"})
            await s.event({"type":"conversation.item.input_audio_transcription.completed","item_id":"a","transcript":"На завтра"})
            await self.auto_done(s,"auto")
            self.assertEqual(s.current.text,"На завтра")
            await self.utterance(s,"b","На троих")
            self.assertEqual(len(s.turns),2)

    @bounded_async
    async def test_short_fragments_wait_and_merge_before_one_plan(self):
        from unittest.mock import patch
        s=self.session()
        s.pause=2
        with patch("backend.realtime_session.time",Mock()) as clock:
            clock.monotonic.return_value=10
            for i,text in enumerate(["привет","мне нужен столик на двенадцать человек на","вторник на","вечера","пять вечера до конца рабочего дня"]):
                clock.monotonic.return_value+=1
                await self.utterance(s,str(i),text)
                await self.auto_done(s,"auto"+str(i))
            self.assertFalse(any(e["type"]=="response.create" for e in self.sent))
            clock.monotonic.return_value+=2.1
            await s.pump()
            self.assertEqual(len(s.turns),1)
            self.assertEqual(s.current.text,"привет мне нужен столик на двенадцать человек на вторник на пять вечера до конца рабочего дня")
            self.assertEqual(sum(e["type"]=="response.create" for e in self.sent),1)

    @bounded_async
    async def test_delayed_transcripts_keep_input_order_and_cancel_automatic_responses(self):
        s=self.session()
        await self.utterance(s,"u1")
        await self.utterance(s,"u2","С трёх до пяти")
        await self.auto_done(s,"auto1")
        await self.auto_done(s,"auto2")
        self.assertFalse(any(e["type"]=="response.create" for e in self.sent))
        await s.event({"type":"conversation.item.input_audio_transcription.completed",
                       "item_id":"u1","transcript":"На четверых в пятницу"})
        self.assertEqual(s.current.text,"На четверых в пятницу")
        self.assertEqual(s.turns[1].text,"С трёх до пяти")
        self.assertEqual(sum(e["type"]=="response.create" for e in self.sent),1)
        self.assertEqual(sum(e["type"]=="response.cancel" for e in self.sent),2)

    @bounded_async
    async def test_duplicate_final_transcript_does_not_delete_input_twice(self):
        s=self.session()
        await self.utterance(s,"u1","На два часа")
        await s.event({"type":"conversation.item.input_audio_transcription.completed",
                       "item_id":"u1","transcript":"На два часа"})
        self.assertEqual(sum(e["type"]=="conversation.item.delete" for e in self.sent),1)
        self.assertEqual(len(s.turns),1)

    @bounded_async
    async def test_real_vad_order_without_committed_event_waits_for_automatic_response(self):
        s=self.session()
        await s.event({"type":"input_audio_buffer.speech_started","item_id":"u1"})
        await s.event({"type":"input_audio_buffer.speech_stopped","item_id":"u1"})
        await s.event({"type":"conversation.item.input_audio_transcription.completed",
                       "item_id":"u1","transcript":"Свободные столы завтра?"})
        self.assertFalse(any(e["type"]=="response.create" for e in self.sent))
        await self.auto_done(s,"auto1")
        self.assertEqual(sum(e["type"]=="response.create" for e in self.sent),1)

    @bounded_async
    async def test_generation_waits_for_config_and_exact_input_acknowledgements(self):
        s=self.session()
        self.auto_ack=False
        await self.utterance(s,"u1","Столы на завтра")
        await self.auto_done(s,"auto1")
        self.assertFalse(any(e["type"]=="response.create" for e in self.sent))
        self.assertIn("u1",s.input_deletions)
        await s.event({"type":"conversation.item.deleted","item_id":"unrelated"})
        self.assertIn("u1",s.input_deletions)
        await s.event({"type":"conversation.item.deleted","item_id":"u1"})
        config=self.sent[-1]
        await s.event({"type":"session.updated","session":config["session"]})
        item=self.sent[-1]["item"]
        self.assertFalse(any(e["type"]=="response.create" for e in self.sent))
        await s.event({"type":"conversation.item.created","item":{"id":"unrelated"}})
        self.assertFalse(any(e["type"]=="response.create" for e in self.sent))
        await s.event({"type":"conversation.item.created","item":item})
        self.assertEqual(sum(e["type"]=="response.create" for e in self.sent),1)

    @bounded_async
    async def test_tool_waits_for_response_done_and_never_uses_another_transcript(self):
        s=self.session()
        await self.utterance(s,"u1","Столы на пятницу")
        await self.auto_done(s,"auto1")
        await s.event({"type":"response.created","response":{"id":"plan1"}})
        self.service.execute=AsyncMock(return_value={"reply":"Есть свободные столы","dialog":{}})
        item={"type":"function_call","name":"get_day_schedule","call_id":"c1","arguments":"{}"}
        await s.event({"type":"response.output_item.done","response_id":"plan1","item":item})
        self.service.execute.assert_not_awaited()
        await s.event({"type":"response.done","response":{"id":"plan1","status":"completed"}})
        await s.tool_task
        self.assertEqual(self.service.execute.call_args.args[1],"Столы на пятницу")
        await s.tool_completed(s.tool_task.result())
        self.assertEqual(sum(e["type"]=="response.create" for e in self.sent),2)
        await s.event({"type":"response.created","response":{"id":"speak1"}})
        await s.event({"type":"response.output_audio.delta","response_id":"speak1","item_id":"audio1","delta":"AAAAAA=="})
        await self.utterance(s,"u2","Лучше на субботу")
        await s.event({"type":"response.output_audio.delta","response_id":"speak1","item_id":"audio1","delta":"BBBB"})
        self.assertEqual([e["audio"] for e in self.browser if e["type"]=="audio"],[],"unverified/cancelled speech must never reach speaker")
        self.assertEqual(sum(e["type"]=="response.create" for e in self.sent),2)

    @bounded_async
    async def test_interruption_during_write_keeps_write_running_and_suppresses_old_audio(self):
        s=self.session()
        await self.utterance(s,"u1","Подтверждаю")
        await self.auto_done(s,"auto1")
        await s.event({"type":"response.created","response":{"id":"plan1"}})
        gate=asyncio.Event()
        async def write(*args):
            await gate.wait()
            return {"reply":"Бронь создана","dialog":{"reservation":{"reservation_id":22}}}
        self.service.execute=AsyncMock(side_effect=write)
        await s.event({"type":"response.output_item.done","response_id":"plan1","item":{
            "type":"function_call","name":"create_reservation","call_id":"c1","arguments":"{}"}})
        await s.event({"type":"response.done","response":{"id":"plan1","status":"completed"}})
        await self.utterance(s,"u2","Стоп, лучше на шестерых")
        self.assertFalse(s.tool_task.cancelled())
        gate.set()
        await s.tool_task
        await s.tool_completed(s.tool_task.result())
        self.service.execute.assert_awaited_once()
        self.assertEqual(sum(e["type"]=="response.create" for e in self.sent),1)
        self.assertTrue(any(e.get("data",{}).get("reservation") for e in self.browser))

    @bounded_async
    async def test_cancelled_response_cannot_authorize_unheard_offer(self):
        s=self.session()
        await self.utterance(s,"u1","На четверых")
        await self.auto_done(s,"auto1")
        turn=s.current
        turn.stage="ready_to_speak"
        turn.reply="Предлагаю бронь"
        self.service.snapshot.return_value={"proposal":{"id":"offer-1"}}
        # Complete the synthetic planning response before speech.
        s.requested=None
        await s.pump()
        await s.event({"type":"response.created","response":{"id":"speak1"}})
        await s.event({"type":"response.output_audio.delta","response_id":"speak1","item_id":"audio1","delta":"AAAAAA=="})
        await s.event({"type":"input_audio_buffer.speech_started","item_id":"u2"})
        await s.playback({"type":"playback_interrupted","item_id":"audio1",
                          "turn_id":turn.ctx.turn_id,"audio_end_ms":9999})
        await s.event({"type":"response.done","response":{"id":"speak1","status":"cancelled"}})
        await s.playback({"type":"playback_completed","item_id":"audio1","turn_id":turn.ctx.turn_id})
        self.assertNotEqual(self.service.heard_offer,"offer-1")
        truncated=[e for e in self.sent if e["type"]=="conversation.item.truncate"]
        self.assertEqual(len(truncated),1)
        self.assertLessEqual(truncated[0]["audio_end_ms"],1)

    @bounded_async
    async def test_completed_playback_authorizes_only_matching_offer(self):
        s=self.session()
        await self.utterance(s,"u1","На четверых")
        await self.auto_done(s,"auto1")
        turn=s.current
        turn.stage="ready_to_speak"
        turn.reply="Предлагаю бронь"
        self.service.snapshot.return_value={"proposal":{"id":"offer-1"}}
        s.requested=None
        await s.pump()
        await s.event({"type":"response.created","response":{"id":"speak1"}})
        await s.event({"type":"response.output_audio.delta","response_id":"speak1","item_id":"audio1","delta":"AAAAAA=="})
        await s.playback({"type":"playback_completed","item_id":"audio1","turn_id":turn.ctx.turn_id})
        self.assertNotEqual(self.service.heard_offer,"offer-1")
        await s.event({"type":"response.done","response":{"id":"speak1","status":"completed",
            "output":[{"type":"message","content":[{"type":"output_audio","transcript":turn.reply}]}]}})
        await s.playback({"type":"playback_completed","item_id":"audio1","turn_id":turn.ctx.turn_id})
        self.assertEqual(self.service.heard_offer,"offer-1")

    @bounded_async
    async def test_malformed_capacity_call_and_empty_audio_recover(self):
        s=self.session()
        await self.utterance(s,"u1","На воскресенье на пятнадцать человек")
        await self.auto_done(s,"auto1")
        self.service.execute=AsyncMock(return_value={"reply":"Максимум 10 гостей.","dialog":{}})
        await s.event({"type":"response.created","response":{"id":"plan"}})
        slots={"guests":15,"date":"2026-12-13","name":None,"start_hour":None,"end_hour":None,"duration_hours":None}
        markup=('<｜DSML｜ calls>\n<｜DSML｜ invoke name="respond">\n'
                '<｜DSML｜ parameter name="slots" string="false">'+json.dumps(slots)+
                '</｜DSML｜ parameter>\n</｜DSML｜ invoke>\n</｜DSML｜ calls>')
        await s.event({"type":"response.done","response":{"id":"plan","status":"completed","output":[
            {"type":"message","id":"bad","content":[{"transcript":markup}]}]}})
        await s.tool_task
        self.assertEqual(json.loads(self.service.execute.call_args.args[-1]),{"capacity_slots":slots})
        self.assertIn({"type":"conversation.item.delete","item_id":"bad"},self.sent)
        await s.tool_completed(s.tool_task.result())
        await s.event({"type":"response.created","response":{"id":"voice"}})
        await s.event({"type":"response.done","response":{"id":"voice","status":"completed","output":[]}})
        self.assertTrue(any(e.get("fallback_text")=="Максимум 10 гостей." for e in self.browser))
        self.assertIsNone(s.current)

    @bounded_async
    async def test_false_spoken_confirmation_is_never_played(self):
        s=self.session()
        await self.utterance(s,"u1","Какая у меня бронь?")
        await self.auto_done(s,"auto1")
        s.current.stage="ready_to_speak"
        s.current.reply="Активная бронь текущего диалога не найдена."
        s.requested=None
        await s.pump()
        await s.event({"type":"response.created","response":{"id":"speech"}})
        await s.event({"type":"response.output_audio.delta","response_id":"speech","item_id":"audio1","delta":"AAAAAA=="})
        self.assertFalse(any(e["type"]=="audio" for e in self.browser))
        await s.event({"type":"response.done","response":{"id":"speech","status":"completed",
            "output":[{"type":"message","id":"false-confirmation","content":[{"transcript":"Бронь подтверждена"}]}]}})
        self.assertFalse(any(e["type"]=="audio" for e in self.browser))
        self.assertTrue(any(e["type"]=="notice" for e in self.browser))
        self.assertIn({"type":"conversation.item.delete","item_id":"false-confirmation"},self.sent)

    def test_write_tools_require_real_state_but_read_booking_stays_available(self):
        names=lambda state:{t["name"] for t in tools(state)}
        self.assertNotIn("create_reservation",names({"proposal":None,"reservation":None}))
        offered={"proposal":{"id":"offer"},"proposal_heard":True,"reservation":None}
        self.assertIn("create_reservation",names(offered))
        self.assertIn("get_current_booking",names(offered))
        self.assertNotIn("cancel_reservation",names(offered))

    @bounded_async
    async def test_queued_confirmation_menu_waits_for_display_ack(self):
        s=self.session()
        first=s.input("offer-input")
        first.text="На два часа"
        s.current=first
        second=s.input("confirmation")
        second.text="Подтверждаю"
        self.service.presented_offer=None
        self.service.heard_offer=None
        proposal={"id":"offer-1"}
        self.service.snapshot.side_effect=lambda ctx:{"proposal":proposal,
            "proposal_presented":self.service.presented_offer=="offer-1"}
        await s.tool_completed({"reply":"Предлагаю бронь","dialog":{"proposal":proposal}})
        self.assertIs(s.current,second)
        self.assertFalse(any(e["type"]=="session.update" for e in self.sent))
        await s.playback({"type":"proposal_presented","proposal_id":"offer-1","turn_id":first.ctx.turn_id})
        config=next(e for e in self.sent if e["type"]=="session.update")
        self.assertIn("create_reservation",{t["name"] for t in config["session"]["tools"]})
        self.assertIn("Подтверждаю",config["session"]["instructions"])

    @bounded_async
    async def test_displayed_offer_can_be_confirmed_while_speech_is_interrupted(self):
        s=self.session()
        await self.utterance(s,"u1","Нужен столик")
        await self.auto_done(s,"auto1")
        turn=s.current
        proposal={"id":"offer-1"}
        self.service.snapshot.return_value={"proposal":proposal}
        self.service.presented_offer=None
        # An unsolicited or stale display acknowledgement authorizes nothing.
        await s.playback({"type":"proposal_presented","proposal_id":"offer-1","turn_id":turn.ctx.turn_id})
        self.assertIsNone(self.service.presented_offer)
        s.requested=None
        await s.tool_completed({"reply":"Предлагаю бронь","dialog":{"proposal":proposal}})
        shown=next(e for e in self.browser if e["type"]=="dialog")
        self.assertEqual(shown["turn_id"],turn.ctx.turn_id)
        await s.playback({"type":"proposal_presented","proposal_id":"old","turn_id":turn.ctx.turn_id})
        self.assertIsNone(self.service.presented_offer)
        await s.playback({"type":"proposal_presented","proposal_id":"offer-1","turn_id":"old-turn"})
        self.assertIsNone(self.service.presented_offer)
        await s.playback({"type":"proposal_presented","proposal_id":"offer-1","turn_id":turn.ctx.turn_id})
        self.assertEqual(self.service.presented_offer,"offer-1")
        await s.event({"type":"response.created","response":{"id":"offer-speech"}})
        await s.event({"type":"input_audio_buffer.speech_started","item_id":"confirmation"})
        self.assertIn("offer-speech",s.cancelled)
        self.assertEqual(self.service.presented_offer,"offer-1")
        self.assertIn("create_reservation",{t["name"] for t in tools({
            "proposal":proposal,"proposal_presented":True,"proposal_heard":False})})

    @bounded_async
    async def test_unverified_audio_limit_cancels_without_partial_playback(self):
        import base64
        s=self.session()
        await self.utterance(s,"u1","Расписание")
        await self.auto_done(s,"auto1")
        s.current.stage="ready_to_speak"
        s.current.reply="Расписание"
        s.requested=None
        await s.pump()
        await s.event({"type":"response.created","response":{"id":"speech"}})
        event={"type":"response.output_audio.delta","response_id":"speech","item_id":"audio1",
               "delta":base64.b64encode(bytes(1000000)).decode()}
        with self.assertRaises(ValueError):
            for _ in range(6): await s.event(event)
        self.assertFalse(any(e["type"]=="audio" for e in self.browser))
        self.assertEqual(self.sent[-1]["type"],"response.cancel")


class RealtimeMCPTests(unittest.TestCase):
    def test_realtime_costs_survive_reload_and_do_not_double_count(self):
        from backend.realtime_cost import RealtimeMeter, MODEL
        from backend.contracts import Cost
        from decimal import Decimal
        call=replace(self.ctx,call_id=uuid4().hex)
        key=self.settings.llm_identity(call)[0]
        self.settings.record_usage(call,key_id=key,role="llm",model="yandex/"+MODEL,provider="yandex",
            cost=Cost("unknown",None,"attempt_started"),status="unknown")
        meter=RealtimeMeter(self.settings,call,key,24000)
        meter.sent=48000
        meter.received=96000
        response={"id":"one","usage":{"input_tokens":1000,"output_tokens":500,
            "input_token_details":{"cached_tokens":400,"tool_tokens":100},
            "output_token_details":{"text_tokens":200,"audio_tokens":300}}}
        self.assertTrue(meter.finish_response(response))
        self.assertFalse(meter.finish_response(response))
        meter.finish_response({"id":"two","status":"cancelled","usage":None})
        live=self.service.store.costs(call,call.dialog_id,meter.audio_cost())
        meter.close()
        saved=self.service.store.get(call,call.dialog_id)["costs"]
        self.assertEqual(Decimal(saved["total_rub"]),Decimal("0.3545"))
        self.assertEqual(live["total_rub"],saved["total_rub"])
        self.assertEqual(saved["realtime"]["missing"],1)
        self.assertEqual(saved["unknown_count"],1)

    @bounded_async
    async def test_oversized_party_with_and_without_existing_reservation(self):
        slots=self.plan("other",guests=15,date="2026-12-13")["slots"]
        result=await self.execute("missing_tool",{"capacity_slots":slots},"На воскресенье на пятнадцать человек")
        self.assertIn("10 человек",result["reply"])
        self.assertEqual(result["dialog"]["slots"]["weekday"],6)
        self.assertEqual(result["dialog"]["slots"]["guests"],15)
        offer=await self.offer()
        self.service.heard_offer=offer["dialog"]["proposal"]["id"]
        booked=await self.execute("create_reservation",{"proposal_id":self.service.heard_offer,"user_text":"Да"},"Да")
        self.assertIsNotNone(booked["dialog"]["reservation"])
        for name,args in [("respond",self.plan("other",guests=15)),("missing_tool",{"capacity_slots":slots})]:
            result=await self.execute(name,args,"Ещё бронь на пятнадцать человек")
            self.assertIn("10 человек",result["reply"])
            self.assertEqual(result["dialog"]["reservation"],booked["dialog"]["reservation"])
            self.assertEqual(result["dialog"]["slots"],booked["dialog"]["slots"])

    @bounded_async
    async def test_plain_greeting_without_tool_uses_safe_local_reply(self):
        result=await self.execute("missing_tool",{},"Привет!")
        self.assertIn("Здравствуйте",result["reply"])
        self.assertEqual(result["dialog"]["turns"][-1]["state"],"completed")
        self.assertIsNone(result["dialog"]["reservation"])
        follow=await self.execute("respond",self.plan("other",date="2026-12-11"),"На пятницу")
        self.assertIn("Сколько будет гостей",follow["reply"])

    @bounded_async
    async def test_partial_slots_preserve_guests_day_and_closing_time(self):
        await self.execute("respond",{**self.plan("other",guests=12),"reply_text":"Уточните день"},"На двенадцать")
        await self.execute("respond",{**self.plan("other",date="2026-12-11"),"reply_text":"Уточните время"},"На пятницу")
        result=await self.execute("respond",{**self.plan("other",start_hour=17),"reply_text":"Хорошо"},"С пяти до закрытия")
        slots=result["dialog"]["slots"]
        self.assertEqual((slots["guests"],slots["weekday"],slots["start_hour"],slots["end_hour"]),(12,4,17,24))
        self.assertIn("10",result["reply"])
        self.assertIsNone(result["dialog"]["reservation"])

    @bounded_async
    async def test_declining_proposal_finishes_normally_and_invalidates_old_confirmation(self):
        offered=await self.offer()
        ident=offered["dialog"]["proposal"]["id"]
        self.service.presented_offer=ident
        declined=await self.execute("decline_proposal",{"proposal_id":ident,"user_text":"Нет"},"Нет")
        self.assertEqual(declined["dialog"]["turns"][-1]["state"],"completed",declined)
        self.assertIsNone(declined["dialog"]["proposal"])
        self.assertIsNone(declined["dialog"]["reservation"])
        self.assertIsNone(declined["dialog"]["slots"]["start_hour"])
        self.assertIn("не бронирую",declined["reply"])
        refused=await self.execute("create_reservation",{"proposal_id":ident,"user_text":"Бронируй"},"Бронируй")
        self.assertIsNone(refused["dialog"]["reservation"])

    @bounded_async
    async def test_acceptance_without_name_asks_normally_then_allows_name_and_confirmation(self):
        offered=await self.execute("check_availability",self.plan("visit",guests=4,
            date="2026-12-11",start_hour=21,end_hour=22),"Завтра на четверых с 21 до 22")
        ident=offered["dialog"]["proposal"]["id"]
        self.service.presented_offer=ident
        ask=await self.execute("create_reservation",{"proposal_id":ident,"user_text":"Да создавай"},"Да создавай")
        self.assertEqual(ask["dialog"]["turns"][-1]["state"],"completed",ask)
        self.assertIn("На какое имя",ask["reply"])
        self.assertIsNotNone(ask["dialog"]["proposal"])
        self.assertIsNone(ask["dialog"]["reservation"])
        self.assertNotIn("CONFIRMATION_NAME_REQUIRED",ask["reply"])
        self.service.presented_offer=ask["dialog"]["proposal"]["id"]
        text="Константин, да бронируй"
        booked=await self.execute("create_reservation",{"proposal_id":self.service.presented_offer,
            "user_text":text,"name":"Константин"},text)
        self.assertIsNotNone(booked["dialog"]["reservation"],booked)

    async def booked_offer(self):
        offered=await self.offer()
        ident=offered["dialog"]["proposal"]["id"]
        self.service.presented_offer=ident
        return await self.execute("create_reservation",{"proposal_id":ident,"user_text":"Бронируй"},"Бронируй")

    @bounded_async
    async def test_cancel_old_booking_prepares_new_time_but_requires_new_confirmation(self):
        booked=await self.booked_offer()
        old=booked["dialog"]["reservation"]
        change=await self.execute("respond",{**self.plan("other",name="Анна",guests=4,
            date="2026-12-11",start_hour=22,end_hour=23),"reply_text":"Перенёс"},"Нет, надо с 22 до 23")
        self.assertEqual(change["dialog"]["reservation"],old)
        self.assertIn("Текущая бронь сохранена",change["reply"])
        text="Отмени предыдущую бронь и сделай с 22 до 23"
        changed=await self.execute("cancel_and_prepare",{"reservation_id":old["reservation_id"],
            "user_text":text,"date":None,"start_hour":None,"end_hour":None,
            "replacement":self.plan("visit",name="Анна",guests=4,date="2026-12-11",start_hour=22,end_hour=23)},text)
        self.assertIsNone(changed["dialog"]["reservation"],changed)
        self.assertIn("отменена",changed["reply"])
        self.assertIn("Бронь ещё не создана",changed["reply"])
        proposal=changed["dialog"]["proposal"]
        self.assertEqual(proposal["arguments"]["start_hour"],22)
        self.service.presented_offer=proposal["id"]
        again=await self.execute("create_reservation",{"proposal_id":proposal["id"],"user_text":"Да"},"Да")
        self.assertEqual(again["dialog"]["reservation"]["start_hour"],22)
        self.assertNotEqual(again["dialog"]["reservation"]["reservation_id"],old["reservation_id"])

    @bounded_async
    async def test_cancel_and_prepare_does_not_ignore_mismatched_old_qualifiers(self):
        booked=await self.booked_offer()
        old=booked["dialog"]["reservation"]
        text="Отмени бронь с 22 до 23 и подбери другую"
        result=await self.execute("cancel_and_prepare",{"reservation_id":old["reservation_id"],
            "user_text":text,"date":"2026-12-11","start_hour":22,"end_hour":23,
            "replacement":self.plan("visit",name="Анна",guests=4,date="2026-12-11",start_hour=22,end_hour=23)},text)
        self.assertEqual(result["dialog"]["reservation"],old)
        self.assertIsNone(result["dialog"]["proposal"])

    @bounded_async
    async def test_failed_replacement_read_keeps_cancellation_fact(self):
        booked=await self.booked_offer()
        original=self.mcp.connect
        calls=0
        @asynccontextmanager
        async def connect(ctx,grant=None):
            nonlocal calls
            calls+=1
            if calls==2: raise OSError("read unavailable")
            async with original(ctx,grant) as session: yield session
        self.mcp.connect=connect
        text="Отмени старую и подбери с 22 до 23"
        result=await self.execute("cancel_and_prepare",{"reservation_id":booked["dialog"]["reservation"]["reservation_id"],
            "user_text":text,"date":None,"start_hour":None,"end_hour":None,
            "replacement":self.plan("visit",name="Анна",guests=4,date="2026-12-11",start_hour=22,end_hour=23)},text)
        self.assertIsNone(result["dialog"]["reservation"])
        self.assertIsNone(result["dialog"]["proposal"])
        self.assertIn("Новый интервал пока не проверен",result["reply"])

    @bounded_async
    async def test_future_confirmation_cannot_write_or_destroy_current_offer(self):
        offered=await self.offer()
        offer=offered["dialog"]["proposal"]
        self.service.presented_offer=offer["id"]
        rejected=await self.execute("create_reservation",{
            "proposal_id":offer["id"],"user_text":"Подтверждаю бронируй"},"На два")
        self.assertIsNone(rejected["dialog"]["reservation"])
        self.assertEqual(rejected["dialog"]["proposal"],offer)
        booked=await self.execute("create_reservation",{
            "proposal_id":offer["id"],"user_text":"Подтверждаю бронируй"},"Подтверждаю бронируй")
        self.assertIsNotNone(booked["dialog"]["reservation"],booked)

    @bounded_async
    async def test_complete_unchanged_slots_without_offer_recheck_availability(self):
        offered=await self.offer()
        # Reproduce a previous turn whose safe failure consumed the proposal.
        await self.execute("create_reservation",{"proposal_id":"old","user_text":"Да"},"Да")
        result=await self.execute("respond",{**self.plan("other",name="Анна",guests=4,
            date="2026-12-11",start_hour=21,end_hour=22),"reply_text":"Бронирую"},"На два часа")
        self.assertIsNotNone(result["dialog"]["proposal"],result)
        self.assertIn("Бронь ещё не создана",result["reply"])

    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        cfg=Config(db_path=root/"data.sqlite3",log_path=root/"events.jsonl")
        self.journal=Journal(cfg)
        self.db=Database(cfg,self.journal)
        self.ctx=Operation.new()
        self.db.initialize(self.ctx)
        self.settings=SettingsService(self.db,MemorySource(),SyntheticKeyMetadata())
        self.settings.save_key(self.ctx,"pza_test_realtime_dummy_key")
        self.now=datetime(2026,12,10,10,tzinfo=ZoneInfo("Asia/Yekaterinburg"))
        self.mcp=RestaurantMCP(self.db,lambda:self.now)
        self.settings.live_credentials=Mock(return_value=("test-key-id","dummy","folder","filipp"))
        self.service=RealtimeRestaurant(self.settings,self.mcp)
        self.service.store.now=lambda:self.now
        dialog=self.service.store.create(self.ctx)
        self.ctx=replace(self.ctx,dialog_id=dialog["id"])

    async def execute(self,name,args,text="Нужен столик"):
        turn=uuid4().hex
        ctx=replace(self.ctx,operation_id=turn,turn_id=turn)
        return await self.service.execute(ctx,text,name,json.dumps(args,ensure_ascii=False))

    def plan(self,action,**updates):
        return {"action":action,"slots":{"name":None,"guests":None,"date":None,
                "start_hour":None,"end_hour":None,"duration_hours":None,**updates}}

    async def offer(self):
        return await self.execute("check_availability",self.plan("visit",name="Анна",guests=4,
            date="2026-12-11",start_hour=21,end_hour=22),"На четверых завтра с 21 до 22, Анна")

    @bounded_async
    async def test_availability_then_name_and_confirmation_creates_exactly_one_real_booking(self):
        available=await self.execute("check_availability",self.plan("availability",guests=4,
            date="2026-12-11",start_hour=21,end_hour=22),"Завтра на четверых с 21 до 22")
        self.assertIsNotNone(available["dialog"]["proposal"],available)
        named=await self.execute("respond",{**self.plan("other",name="Константин",guests=4,
            date="2026-12-11",start_hour=21,end_hour=22),"reply_text":"Бронь подтверждена"},"Константин")
        self.assertIsNone(named["dialog"]["reservation"])
        self.assertIn("Бронь ещё не создана",named["reply"])
        self.assertEqual(named["dialog"]["proposal"]["arguments"]["name"],"Константин")
        self.service.heard_offer=named["dialog"]["proposal"]["id"]
        booked=await self.execute("create_reservation",{
            "proposal_id":self.service.heard_offer,"user_text":"Да всё верно да бронируй"},"Да всё верно да бронируй")
        self.assertIsNotNone(booked["dialog"]["reservation"],booked)
        self.assertEqual(booked["dialog"]["reservation"]["name"],"Константин")
        duplicate=await self.execute("create_reservation",{
            "proposal_id":self.service.heard_offer,"user_text":"Да всё верно да бронируй"},"Да всё верно да бронируй")
        self.assertEqual(duplicate["dialog"]["reservation"]["reservation_id"],booked["dialog"]["reservation"]["reservation_id"])
        with self.db.connection(self.ctx) as conn:
            writes=self.db.execute(conn,self.ctx,"SELECT COUNT(*) AS n FROM processed_operations WHERE kind='create_reservation'")
        self.assertEqual(writes,[{"n":1}])

    @bounded_async
    async def test_topic_redirect_preserves_offer(self):
        offered=await self.offer()
        result=await self.execute("respond",{**self.plan("other",guests=9),"reply_text":"[[REDIRECT]]"},"Сколько будет девять в квадрате?")
        self.assertIn("бронированием",result["reply"])
        self.assertEqual(result["dialog"]["proposal"],offered["dialog"]["proposal"])
        self.assertEqual(result["dialog"]["slots"],offered["dialog"]["slots"])
        self.assertIsNone(result["dialog"]["reservation"])

    @bounded_async
    async def test_respond_cannot_invent_booking_and_complete_new_slots_prepare_offer(self):
        greeting=await self.execute("respond",{**self.plan("other"),"reply_text":"Бронь создана"},"Привет")
        self.assertNotIn("Бронь создана",greeting["reply"])
        offered=await self.execute("respond",{**self.plan("other",guests=4,date="2026-12-11",
            start_hour=21,end_hour=22),"reply_text":"Стол №1 забронирован"},"Завтра на четверых с 21 до 22")
        self.assertIsNotNone(offered["dialog"]["proposal"],offered)
        self.assertIsNone(offered["dialog"]["reservation"])
        self.assertIn("Бронь ещё не создана",offered["reply"])

    @bounded_async
    async def test_changed_guest_count_requires_new_offer_and_invalidates_old_confirmation(self):
        offered=await self.offer()
        old=offered["dialog"]["proposal"]["id"]
        self.service.heard_offer=old
        self.service.presented_offer=old
        changed=await self.execute("respond",{**self.plan("other",name="Анна",guests=2,
            date="2026-12-11",start_hour=21,end_hour=22),"reply_text":"Бронирую"},"Лучше на двоих")
        self.assertIsNotNone(changed["dialog"]["proposal"],changed)
        self.assertNotEqual(changed["dialog"]["proposal"]["id"],old)
        self.assertEqual(changed["dialog"]["proposal"]["arguments"]["guests"],2)
        self.assertFalse(self.service.snapshot(self.ctx)["proposal_presented"])
        denied=await self.execute("create_reservation",{"proposal_id":old,"user_text":"Да бронируй"},"Да бронируй")
        self.assertIsNone(denied["dialog"]["reservation"])

    @bounded_async
    async def test_name_and_explicit_acceptance_can_create_unnamed_offer_without_extra_confirmation(self):
        offered=await self.execute("check_availability",self.plan("availability",guests=4,
            date="2026-12-11",start_hour=21,end_hour=22),"Завтра на четверых с 21 до 22")
        self.service.heard_offer=offered["dialog"]["proposal"]["id"]
        text="Константин да бронируй я подтверждаю"
        booked=await self.execute("create_reservation",{"proposal_id":self.service.heard_offer,
            "user_text":text,"name":"Константин"},text)
        self.assertIsNotNone(booked["dialog"]["reservation"],booked)
        self.assertIn("создана",booked["reply"])

    @bounded_async
    async def test_visible_offer_confirmation_creates_without_completed_audio(self):
        offered=await self.offer()
        offer=offered["dialog"]["proposal"]
        self.service.presented_offer=offer["id"]
        snapshot=self.service.snapshot(self.ctx)
        self.assertTrue(snapshot["proposal_presented"])
        self.assertFalse(snapshot["proposal_heard"])
        booked=await self.execute("create_reservation",{
            "proposal_id":offer["id"],"user_text":"Бронируй"},"Бронируй")
        self.assertIsNotNone(booked["dialog"]["reservation"],booked)
        self.assertIn("создана",booked["reply"])

    @bounded_async
    async def test_actual_mcp_schedule_booking_lookup_and_cancel_without_sequential_agent(self):
        # If live accidentally calls the sequential pipeline this test fails.
        from unittest.mock import patch
        with patch("backend.dialog_agent.DialogAgent.run",side_effect=AssertionError("sequential pipeline called")):
            schedule=await self.execute("get_day_schedule",self.plan("schedule",date="2026-12-11"))
            self.assertIn("Свободные интервалы",schedule["reply"])
            offered=await self.offer()
            self.assertIsNone(offered["dialog"]["reservation"])
            self.service.heard_offer=offered["dialog"]["proposal"]["id"]
            booked=await self.execute("create_reservation",{
                "proposal_id":self.service.heard_offer,"user_text":"Подтверждаю"},"Подтверждаю")
            self.assertIsNotNone(booked["dialog"]["reservation"],booked)
            found=await self.execute("get_current_booking",{},"Какая у меня бронь?")
            reservation=found["dialog"]["reservation"]
            self.assertIn(str(reservation["reservation_id"]),found["reply"])
            cancelled=await self.execute("cancel_reservation",{
                "reservation_id":reservation["reservation_id"],"user_text":"Отмени бронь",
                "date":None,"start_hour":None,"end_hour":None},"Отмени бронь")
            self.assertIn("отменена",cancelled["reply"])
            self.assertIsNone(cancelled["dialog"]["reservation"])

    @bounded_async
    async def test_unheard_offer_and_changed_confirmation_cannot_write(self):
        offered=await self.offer()
        offer=offered["dialog"]["proposal"]
        denied=await self.execute("create_reservation",{
            "proposal_id":offer["id"],"user_text":"Подтверждаю"},"Подтверждаю")
        self.assertIsNone(denied["dialog"]["reservation"])
        self.assertEqual(denied["dialog"]["turns"][-1]["error_code"],"CONFIRMATION_CHANGED")
        offered=await self.offer()
        self.service.heard_offer=offered["dialog"]["proposal"]["id"]
        denied=await self.execute("create_reservation",{
            "proposal_id":self.service.heard_offer,"user_text":"Подтверждаю"},"Лучше на шестерых")
        self.assertIsNone(denied["dialog"]["reservation"])

    @bounded_async
    async def test_empty_arguments_are_saved_as_error_without_guessing_or_writing(self):
        result=await self.execute("respond",{},"Плохо распознанная речь")
        self.assertIsNone(result["dialog"]["reservation"])
        self.assertEqual(result["dialog"]["turns"][-1]["error_code"],"LLM_JSON_CONTRACT")

    @bounded_async
    async def test_lost_write_result_is_unknown_never_automatically_retried(self):
        offered=await self.offer()
        self.service.heard_offer=offered["dialog"]["proposal"]["id"]
        original=self.mcp.connect
        calls=[]
        @asynccontextmanager
        async def lost(ctx,grant):
            async with original(ctx,grant) as session:
                async def call(name,args):
                    calls.append(name)
                    await session.call_tool(name,args)
                    raise OSError("synthetic receipt loss")
                yield type("Session",(),{"call_tool":staticmethod(call)})()
        self.mcp.connect=lost
        with self.assertRaises(LLMError) as error:
            await self.execute("create_reservation",{
                "proposal_id":self.service.heard_offer,"user_text":"Подтверждаю"},"Подтверждаю")
        self.assertEqual(error.exception.code,"MCP_WRITE_UNKNOWN")
        self.assertEqual(calls,["create_reservation"])
        self.assertIsNotNone(self.service.store.get(self.ctx,self.ctx.dialog_id)["reservation"])

    def test_disconnect_saves_queued_utterance_as_unexecuted_without_replaying(self):
        turn=uuid4().hex
        ctx=replace(self.ctx,operation_id=turn,turn_id=turn)
        self.service.abandon(ctx,"Ещё не обработанная реплика")
        self.service.abandon(ctx,"Ещё не обработанная реплика")
        dialog=self.service.store.get(ctx,ctx.dialog_id)
        self.assertEqual(len(dialog["turns"]),1)
        self.assertEqual(dialog["turns"][0]["user_text"],"Ещё не обработанная реплика")
        self.assertEqual(dialog["turns"][0]["error_code"],"LIVE_SESSION_ENDED")
        self.assertIsNone(dialog["reservation"])

    @bounded_async
    async def test_real_usage_storage_settles_on_disconnect(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from backend.yandex_live import run
        from backend.settings import YANDEX_LLM
        class Browser:
            client=SimpleNamespace(host="127.0.0.1")
            headers={"host":"localhost:8768","origin":"http://localhost:8768"}
            async def accept(self): pass
            async def close(self,**kwargs): pass
            received_config=False
            async def receive(self):
                if not self.received_config:
                    self.received_config=True
                    return {"type":"websocket.receive","text":json.dumps({"type":"audio_config","sample_rate":24000,"native_rate":48000})}
                return {"type":"websocket.disconnect"}
            async def send_json(self,event): pass
        class Upstream:
            async def send(self,data): pass
            def __aiter__(self): return self
            async def __anext__(self): await asyncio.Event().wait()
        @asynccontextmanager
        async def connect(*args,**kwargs): yield Upstream()
        with patch("backend.yandex_live.connect",connect), \
             patch.object(self.settings,"live_credentials",return_value=("test-key-id","dummy","folder","filipp")):
            await run(Browser(),self.ctx.dialog_id,self.settings,self.mcp,self.journal,asyncio.Lock())
        with self.db.connection(self.ctx) as conn:
            rows=self.db.execute(conn,self.ctx,"SELECT source,status FROM usage_events WHERE provider='yandex'")
        self.assertEqual(rows,[{"source":"realtime_usage_unpriced","status":"unknown"}])
