import asyncio
from contextlib import asynccontextmanager
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from backend.yandex_live import run, session_config, audio_configuration, validate_audio_clock
from backend.settings import YANDEX_LLM
from test_backend import bounded_async


class LiveTest(unittest.TestCase):
    @bounded_async
    async def test_transport_streams_pcm_and_initializes_capture_only_once(self):
        events=asyncio.Queue()
        incoming=asyncio.Queue()
        messages=[]
        sent=[]
        class Browser:
            client=SimpleNamespace(host="127.0.0.1")
            headers={"host":"localhost:8768","origin":"http://localhost:8768"}
            async def accept(self): pass
            async def close(self,**kwargs): pass
            async def receive(self): return await incoming.get()
            async def send_json(self,event):
                messages.append(event)
        class Upstream:
            def __aiter__(self): return self
            async def __anext__(self): return json.dumps(await events.get())
            async def send(self,data):
                event=json.loads(data)
                sent.append(event)
                if event["type"]=="session.update":
                    await events.put({"type":"session.updated","session":event["session"]})
                    await events.put({"type":"session.updated","session":event["session"]})
                if event["type"]=="input_audio_buffer.append":
                    # Wait for the two configuration acknowledgements to pass
                    # through the dispatcher before disconnecting the browser.
                    while not messages: await asyncio.sleep(0)
                    await asyncio.sleep(0.01)
                    await incoming.put({"type":"websocket.disconnect"})
        @asynccontextmanager
        async def connect(*args,**kwargs):
            self.assertEqual(kwargs["additional_headers"]["Authorization"],"Api-Key test-key")
            yield Upstream()
        settings=Mock()
        settings.llm_identity.return_value=("key-id",YANDEX_LLM)
        settings.llm_key.return_value="test-key"
        settings.yandex_folder.return_value="folder"
        settings.tts_assignment.return_value=("key-id","yandex","filipp")
        await incoming.put({"type":"websocket.receive","text":json.dumps({"type":"audio_config","sample_rate":24000,"native_rate":48000})})
        await incoming.put({"type":"websocket.receive","bytes":bytes(8192)})
        with patch("backend.yandex_live.connect",connect), patch("backend.yandex_live.RealtimeRestaurant"):
            await run(Browser(),"a"*32,settings,Mock(),Mock(),asyncio.Lock())
        self.assertEqual(sum(e["type"]=="ready" for e in messages),1)
        self.assertEqual(next(e for e in messages if e["type"]=="ready")["sample_rate"],24000)
        self.assertTrue(any(e["type"]=="input_audio_buffer.append" for e in sent))
        self.assertEqual(session_config("filipp")["session"]["audio"]["input"]["format"]["rate"],24000)

    @bounded_async
    async def test_foreign_origin_never_opens_upstream(self):
        socket=SimpleNamespace(headers={"host":"localhost:8768","origin":"https://other.invalid"},
                               client=SimpleNamespace(host="127.0.0.1"),close=AsyncMock(),accept=AsyncMock())
        with patch("backend.yandex_live.connect") as connect:
            await run(socket,"a"*32,Mock(),Mock(),Mock(),asyncio.Lock())
        connect.assert_not_called()
        socket.accept.assert_not_awaited()

    @bounded_async
    async def test_busy_sequential_pipeline_cannot_be_overwritten(self):
        socket=SimpleNamespace(headers={"host":"localhost:8768","origin":"http://localhost:8768"},
                               client=SimpleNamespace(host="127.0.0.1"),close=AsyncMock(),
                               accept=AsyncMock(),send_json=AsyncMock())
        lock=asyncio.Lock()
        async with lock:
            with patch("backend.yandex_live.connect") as connect:
                await run(socket,"a"*32,Mock(),Mock(),Mock(),lock)
                connect.assert_not_called()
        self.assertEqual(socket.send_json.call_args.args[0]["type"],"error")

    def test_native_clock_configuration_and_provider_ack_must_match(self):
        for rate in (24000,44100):
            config=session_config("filipp",rate)
            self.assertEqual(config["session"]["audio"]["input"]["turn_detection"]["silence_duration_ms"],2000)
            validate_audio_clock(config,rate)
            parsed=audio_configuration({"text":json.dumps({"type":"audio_config","sample_rate":rate,"echo_cancellation":True})})
            self.assertEqual(parsed["sample_rate"],rate)
            config["session"]["audio"]["input"]["format"]["rate"]=None
            config["session"]["audio"]["output"]["format"]["rate"]=None
            validate_audio_clock(config,rate)
        with self.assertRaises(ValueError):
            validate_audio_clock(session_config("filipp",44100),24000)
        parsed=audio_configuration({"text":json.dumps({"type":"audio_config","sample_rate":24000,"native_rate":48000})})
        self.assertEqual(parsed["native_rate"],48000)
        for event in ({"type":"audio_config","sample_rate":96000},
                      {"type":"audio_config","sample_rate":48000},
                      {"type":"audio_config","sample_rate":44100,"native_rate":48000},
                      {"type":"audio_config","sample_rate":True},
                      {"type":"audio_config","sample_rate":24000,"deviceId":"private"}):
            with self.assertRaises(ValueError): audio_configuration({"text":json.dumps(event)})
