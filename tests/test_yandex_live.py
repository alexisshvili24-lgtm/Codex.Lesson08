import asyncio
from contextlib import asynccontextmanager
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import WebSocketDisconnect
from backend.yandex_live import run, session_config
from backend.settings import YANDEX_LLM
from test_backend import bounded_async


class LiveTest(unittest.TestCase):
    @bounded_async
    async def test_bidirectional_audio_interrupt_and_tool_use_last_transcript_once(self):
        events=asyncio.Queue()
        incoming=asyncio.Queue()
        messages=[]
        sent=[]
        transcript="Забронируй на четверых"
        dialog={"id":"a"*32,"proposal":None,"turns":[]}
        called=[]

        class Browser:
            client=SimpleNamespace(host="127.0.0.1")
            headers={"host":"localhost:8768","origin":"http://localhost:8768"}
            async def accept(self): pass
            async def close(self,**kwargs): pass
            async def receive_bytes(self):
                result=await incoming.get()
                if result is None: raise WebSocketDisconnect()
                return result
            async def send_json(self,event):
                messages.append(event)
                if event["type"]=="dialog":
                    # The tool must finish and send its result before ending the session.
                    await events.put({"type":"response.done","response":{"usage":{"input_tokens":10}}})

        class Upstream:
            def __aiter__(self): return self
            async def __anext__(self):
                return json.dumps(await events.get())
            async def send(self,data):
                event=json.loads(data)
                sent.append(event)
                if event["type"]=="conversation.item.create":
                    await incoming.put(None)

        @asynccontextmanager
        async def connect(*args,**kwargs):
            self.assertEqual(kwargs["additional_headers"]["Authorization"],"Api-Key test-key")
            yield Upstream()

        async def agent_run(ctx,inp):
            called.append(inp.text)
            reply={"turn_id":inp.turn_id,"reply_text":"На какой день?"}
            yield json.dumps({"type":"result","dialog":{**dialog,"turns":[reply]}}).encode()

        settings=Mock()
        settings.llm_identity.return_value=("key-id",YANDEX_LLM)
        settings.llm_key.return_value="test-key"
        settings.yandex_folder.return_value="folder"
        settings.tts_assignment.return_value=("key-id","yandex","filipp")
        agent=Mock()
        agent.protect_text.side_effect=lambda ctx,text:text
        agent.store.get.return_value=dialog
        agent.run=agent_run
        for event in (
            {"type":"session.updated"},
            {"type":"response.created"},
            {"type":"response.output_audio.delta","delta":"AAAA"},
            {"type":"input_audio_buffer.speech_started","item_id":"input-1"},
            {"type":"response.output_audio.delta","delta":"BBBB"},
            {"type":"conversation.item.input_audio_transcription.completed",
             "item_id":"input-1","transcript":transcript},
            {"type":"response.output_item.done","item":{"type":"function_call","name":"restaurant_request",
             "call_id":"call-1","arguments":"{}"}},
        ):
            await events.put(event)
        await incoming.put(bytes(8192))
        journal=Mock()
        with patch("backend.yandex_live.connect",connect):
            await run(Browser(),dialog["id"],settings,agent,journal,asyncio.Lock())
        self.assertEqual(called,[transcript],(messages,journal.write.call_args_list))
        self.assertEqual([x["audio"] for x in messages if x["type"]=="audio"],["AAAA"])
        self.assertTrue(any(x["type"]=="input_audio_buffer.append" for x in sent))
        self.assertTrue(any(x["type"]=="interrupted" for x in messages))
        self.assertEqual(sum(x["type"]=="conversation.item.create" for x in sent),1)
        self.assertEqual(session_config("filipp")["session"]["audio"]["input"]["format"]["rate"],24000)

    @bounded_async
    async def test_foreign_origin_never_opens_upstream(self):
        from unittest.mock import AsyncMock
        socket=SimpleNamespace(headers={"host":"localhost:8768","origin":"https://other.invalid"},
                               client=SimpleNamespace(host="127.0.0.1"),close=AsyncMock(),accept=AsyncMock())
        with patch("backend.yandex_live.connect") as connect:
            await run(socket,"a"*32,Mock(),Mock(),Mock(),asyncio.Lock())
        connect.assert_not_called()
        socket.accept.assert_not_awaited()
