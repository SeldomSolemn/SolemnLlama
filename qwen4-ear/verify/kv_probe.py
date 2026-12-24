#!/usr/bin/env python3
"""How the model reads one spoken command, by the way the sound reached it: as a file in one request, as a live
stream that was asked about three times while it came in, and the same stream once more after the talk was cleared.
For each: the five likeliest first tokens of the reply (temperature 0), the reply, and the words the model heard.
Used to tell a change of the K/V cache type that moves a near tie from one that harms the hearing.

    EAR_URL=http://127.0.0.1:8097 kv_probe.py [--audio DIR]
"""
import argparse
import math
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_test as ct  # noqa: E402


def ask(name, part, cache=True):
    msgs = [ct.VOICE, {"role": "user", "content": [part]}]
    status, out, _ = ct.chat(msgs, max_tokens=40, logprobs=True, top_logprobs=5, cache_prompt=cache)
    reply = ct.text_of(out)
    try:
        top = out["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        first = ", ".join(f"{t['token']!r} {math.exp(t['logprob']):.3f}" for t in top)
    except (KeyError, IndexError, TypeError):
        first = "?"
    status, out, _ = ct.chat(msgs + [{"role": "assistant", "content": reply},
                                     {"role": "user", "content": "Repeat my first request word for word, and nothing else."}], max_tokens=40)
    print(f"{name}\n    first token: {first}\n    reply: {reply!r}\n    heard: {ct.text_of(out)!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", type=Path, default=Path.home() / "src/qwen4-ear/test_audio")
    args = ap.parse_args()
    wav = args.audio / "full_command.wav"
    ask("as a file, one request", ct.audio_part(wav), cache=False)

    pcm = ct.pcm16(wav)
    _, s = ct.http("POST", "/v1/audio/streams")
    part = {"type": "audio_stream", "audio_stream": {"id": s["id"]}}
    polls = []
    for i, at in enumerate(range(0, len(pcm), 10240)):
        ct.http("POST", f"/v1/audio/streams/{s['id']}", raw=pcm[at:at + 10240])
        if i % 3 == 2:
            _, o, _ = ct.chat([ct.VOICE, {"role": "user", "content": [part]}], audio_pause=True, max_tokens=1)
            polls.append(round(o.get("audio_pause", -1), 3))
    ct.http("POST", f"/v1/audio/streams/{s['id']}/end")
    print(f"pause scores while the stream came in: {polls}")
    ask("as a live stream, asked about while it came in", part)
    # another talk in between, so that nothing of the stream's prompt is left in the slot
    ct.chat([{"role": "user", "content": f"({time.time():.3f}) Say the word green."}], max_tokens=8, cache_prompt=False)
    ask("the same stream, evaluated again in one request", part, cache=False)
    ct.http("DELETE", f"/v1/audio/streams/{s['id']}")


if __name__ == "__main__":
    main()
