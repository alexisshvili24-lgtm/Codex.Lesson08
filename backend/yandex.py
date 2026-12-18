"""HTTP and tariff helpers for the sequential Yandex provider."""
from contextlib import asynccontextmanager
from decimal import Decimal
from io import BytesIO
from urllib.parse import urlencode
import wave

import httpx

from .contracts import Cost

LLM_URL = "https://ai.api.cloud.yandex.net/v1/chat/completions"
STT_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"
TTS_URL = "https://tts.api.cloud.yandex.net/speech/v1/tts:synthesize"
SPEECH_TARIFF = "https://aistudio.yandex.ru/ru/docs/speechkit/pricing"
MODEL_TARIFF = "https://aistudio.yandex.ru/ru/docs/ai-studio/pricing"


@asynccontextmanager
async def request(url, key, *, headers=None, **options):
    async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=10), follow_redirects=False) as client:
        async with client.stream("POST", url, headers={**(headers or {}), "Authorization":"Api-Key "+key}, **options) as response:
            yield response


def speech_url():
    return STT_URL + "?" + urlencode({"lang":"ru-RU","topic":"general","format":"lpcm","sampleRateHertz":16000})


def pcm_from_wav(audio):
    try:
        with wave.open(BytesIO(audio), "rb") as wav:
            if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate()) != (1,2,16000):
                raise ValueError("Unsupported WAV")
            frames=wav.getnframes()
            if not 0 < frames <= 30*16000:
                raise ValueError("Unsupported duration")
            pcm=wav.readframes(frames)
            if len(pcm)!=frames*2:
                raise ValueError("Truncated WAV")
            return pcm
    except (wave.Error,EOFError):
        raise ValueError("Invalid WAV") from None


def stt_cost(pcm):
    seconds=Decimal(len(pcm))/32000
    blocks=(len(pcm)+480000-1)//480000
    return Cost("estimated",Decimal(blocks)*Decimal("0.1626"),"yandex_speechkit_v1",
                seconds,"seconds",SPEECH_TARIFF)


def tts_cost(text):
    return Cost("estimated",Decimal(len(text))*Decimal("0.001342"),"yandex_speechkit_v1",
                Decimal(len(text)),"characters",SPEECH_TARIFF)


def llm_cost(usage):
    unknown=Cost("unknown",None,"yandex_usage_missing")
    if not isinstance(usage,dict):
        return unknown
    prompt=usage.get("prompt_tokens")
    completion=usage.get("completion_tokens")
    details=usage.get("prompt_tokens_details")
    cached=details.get("cached_tokens",0) if isinstance(details,dict) else 0
    if any(type(value) is not int or not 0 <= value <= 10_000_000 for value in (prompt,completion,cached)) or cached>prompt:
        return unknown
    # Tool-token discounts may not be represented in the OpenAI usage envelope.
    amount=(Decimal(prompt-cached)*Decimal("0.30")+Decimal(cached)*Decimal("0.075")
            +Decimal(completion)*Decimal("0.50"))/1000
    return Cost("estimated",amount,"yandex_model_gallery_usage",Decimal(prompt+completion),"tokens",MODEL_TARIFF)
