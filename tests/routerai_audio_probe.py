"""Exercise RouterAI audio input, a fixture tool, and streamed speech."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys
import wave

import httpx


URL = "https://routerai.ru/api/v1/chat/completions"
MODEL = "openai/gpt-audio-mini"
TOOL = "get_day_schedule"
MAX_BYTES = 2 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", type=Path, help="Short WAV recording asking for the Saturday schedule")
    parser.add_argument("answer", type=Path, help="New WAV file for the synthesized answer")
    args = parser.parse_args()
    key = os.environ.get("ROUTERAI_API_KEY")
    if not key:
        parser.error("ROUTERAI_API_KEY is missing from the current environment")
    if args.answer.exists():
        parser.error("answer file already exists")
    with args.question.open("rb") as source:
        audio = source.read(MAX_BYTES + 1)
    if len(audio) > MAX_BYTES or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        parser.error("question must be a WAV file of at most 2 MiB")
    messages = [
        {"role": "system", "content": "Answer in Russian using the schedule tool result. This is a read-only test."},
        {"role": "user", "content": [{"type": "input_audio", "input_audio": {
            "data": base64.b64encode(audio).decode("ascii"), "format": "wav"}}]},
    ]
    stage = "tool"
    try:
        with httpx.Client(timeout=40, headers={"Authorization": f"Bearer {key}"}) as client:
            response = client.post(URL, json={"model": MODEL, "messages": messages,
                "tools": [{"type": "function", "function": {"name": TOOL, "description": "Read the requested day",
                    "parameters": {"type": "object", "properties": {"day": {"type": "string"}}, "required": ["day"]}}}],
                "tool_choice": "required"})
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            call, = message["tool_calls"]
            function = call["function"]
            day = json.loads(function["arguments"])["day"].strip().casefold()
            if function["name"] != TOOL or day not in {"суббота", "субботу", "saturday"}:
                raise ValueError("unexpected tool or day")
            messages.extend([{"role": "assistant", "tool_calls": [call]},
                {"role": "tool", "tool_call_id": call["id"],
                 "content": "Тестовое расписание на субботу. Столик на четверых свободен с 15:00 до 17:00."}])
            stage = "speech"
            pcm = bytearray()
            with client.stream("POST", URL, json={"model": MODEL, "messages": messages,
                    "modalities": ["text", "audio"], "audio": {"voice": "alloy", "format": "pcm16"},
                    "stream": True}) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    event = json.loads(payload)
                    if event.get("error"):
                        raise ValueError("provider returned a stream error")
                    for choice in event.get("choices", []):
                        chunk = (choice.get("delta", {}).get("audio") or {}).get("data")
                        if chunk:
                            pcm.extend(base64.b64decode(chunk, validate=True))
                            if len(pcm) > MAX_BYTES:
                                raise ValueError("audio exceeded size limit")
            if not pcm or len(pcm) % 2:
                raise ValueError("missing or incomplete PCM16")
    except httpx.HTTPStatusError as exc:
        parser.exit(1, f"{stage}: RouterAI returned HTTP {exc.response.status_code}\n")
    except (httpx.RequestError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.exit(1, f"{stage}: {type(exc).__name__}\n")
    with args.answer.open("xb") as target, wave.open(target, "wb") as output:
        output.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        output.writeframes(pcm)
    print(f"Tool call verified. Wrote {len(pcm)} bytes of speech to {args.answer}.")


if __name__ == "__main__":
    sys.exit(main())
