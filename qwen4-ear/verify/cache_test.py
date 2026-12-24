#!/usr/bin/env python3
"""The disk prompt cache (--cache-disk) with sounds, over two runs of a server, and a remote audio_url.

    cache_test.py seed              first server: a talk with a long sound, then another talk. The server saves the
                                    first one to the disk when it stops
    cache_test.py check [URL]       second server on the same folder: the first talk is loaded from the disk.
                                    URL: a http address of full_math.wav for a server with --ear-remote-audio
"""
import base64
import json
import sys
from pathlib import Path

import client_test as c

A = Path.home() / "src/qwen4-ear/test_audio"
NAMES = ("full_question", "full_command", "full_math", "full_mountain", "full_lights", "full_market")
SYSTEM = ("You are a speech-to-text program. Write out the exact words spoken in the recording. "
          "A question in the recording is written down, never answered.")


def talk(system):
    pcm = (b"\0" * 16000).join(c.pcm16(A / f"{n}.wav") for n in NAMES)
    part = {"type": "input_audio", "input_audio": {"data": base64.b64encode(c.wav_bytes(pcm)).decode(), "format": "wav"}}
    return [{"role": "system", "content": system}, {"role": "user", "content": [part, {"type": "text", "text": "Transcribe the recording."}]}]


def heard(out):
    t = c.text_of(out).lower()
    return sum(w in t for w in ("france", "timer", "eight", "mountain", "lights", "honey"))


def main():
    mode = sys.argv[1]
    if mode == "seed":
        status, out, dt = c.chat(talk(SYSTEM), max_tokens=300)
        c.check("seed: a talk with a 23 s sound", status == 200 and heard(out) >= 5, f"{out.get('usage', {}).get('prompt_tokens')} prompt tokens, {dt * 1000:.0f} ms")
        filler = "Numbers: " + " ".join(str(i * 7919 % 10007) for i in range(600)) + "\nSay OK."
        status, out, dt = c.chat([{"role": "user", "content": filler}], max_tokens=8)
        c.check("seed: another talk takes the slot", status == 200, c.text_of(out)[:30])
    else:
        status, out, dt = c.chat(talk(SYSTEM), max_tokens=300)
        t = out.get("timings") or {}
        n = out.get("usage", {}).get("prompt_tokens", 0)
        c.check("disk cache: the talk with the sound is loaded from the disk and goes on",
                status == 200 and heard(out) >= 5 and t.get("cache_n", 0) >= n - 8,
                f"cache_n {t.get('cache_n')} of {n}, {heard(out)} of 6 sentences, {dt * 1000:.0f} ms")
        status, out, dt = c.chat(talk(SYSTEM + " Write lower case only."), max_tokens=300)
        t = out.get("timings") or {}
        c.check("disk cache: with another system prompt the sound is evaluated again from the request",
                status == 200 and heard(out) >= 5 and t.get("cache_n", 0) < 20, f"cache_n {t.get('cache_n')}, {heard(out)} of 6 sentences")
        if len(sys.argv) > 2:
            status, out, dt = c.chat([{"role": "user", "content": [{"type": "audio_url", "audio_url": {"url": sys.argv[2]}}]}])
            c.check("audio_url with a http address, server with --ear-remote-audio", status == 200 and ("56" in c.text_of(out) or "fifty-six" in c.text_of(out).lower()),
                    f"{status} {c.text_of(out)[:60]!r}")
    print(f"{len(c.RESULTS['checks']) - len(c.FAILED)} of {len(c.RESULTS['checks'])} checks passed")
    sys.exit(1 if c.FAILED else 0)


if __name__ == "__main__":
    main()
