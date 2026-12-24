#!/usr/bin/env python3
"""A fit check of a server that runs the way the launcher's everyday mode does, with an ear: the launcher's start
check, the speed of text replies, and a few turns by voice. Standard library only.

    EAR_URL=http://127.0.0.1:8097 fit_check.py [--audio DIR] [--json OUT.json] [--sleep-check SECONDS]

Exit 3: the start check failed (prompt speed under 400 tok/s: the server did not fit in VRAM).
--sleep-check N: the server runs with --sleep-idle-seconds N; wait for it to sleep, then wake it with a sound.
"""
import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_test as ct  # noqa: E402

OUT = {}
# The launcher starts the server with --reasoning-effort xhigh, and the model's chat template refuses
# enable_thinking=false next to an effort other than "off": a request that wants no thinking names both.
NO_THINKING = {"chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "off"}


def probe():
    """qwen-stack's start check: prompt speed on a prompt of about 1,300 tokens, best of two."""
    body = {"prompt": "The quick brown fox jumps over the lazy dog near the quiet river bank. " * 80, "n_predict": 4, "cache_prompt": False}
    best = 0
    for _ in range(2):
        _, r = ct.http("POST", "/completion", body)
        t = r.get("timings", {})
        if t.get("prompt_n", 0) >= 300:
            best = max(best, t.get("prompt_per_second", 0))
    return best


def text(name, prompt, n, think):
    body = {"messages": [{"role": "user", "content": f"(request {time.time():.3f}) {prompt}"}], "max_tokens": n, "cache_prompt": False}
    if not think:
        body.update(NO_THINKING)
    t0 = time.time()
    _, r = ct.http("POST", "/v1/chat/completions", body, timeout=900)
    t = r.get("timings", {})
    row = {"prompt_n": t.get("prompt_n"), "prompt_tps": round(t.get("prompt_per_second", 0)), "n": t.get("predicted_n"),
           "tps": round(t.get("predicted_per_second", 0), 1), "draft_n": t.get("draft_n"), "draft_accepted": t.get("draft_n_accepted"),
           "seconds": round(time.time() - t0, 2)}
    OUT.setdefault("text", {})[name] = row
    print(f"text, {name}: {row['n']} tokens at {row['tps']} tok/s (prompt {row['prompt_n']} at {row['prompt_tps']} tok/s; "
          f"drafted {row['draft_n']}, accepted {row['draft_accepted']})")


def live(name, path, question_check):
    """A sound sent as a microphone would send it, 320 ms at a time in real time, then the reply."""
    pcm = ct.pcm16(path)
    _, s = ct.http("POST", "/v1/audio/streams")
    sid = s["id"]
    push = []
    t_start = time.time()
    for k, i in enumerate(range(0, len(pcm), 10240)):
        t0 = time.time()
        ct.http("POST", f"/v1/audio/streams/{sid}", raw=pcm[i:i + 10240])
        push.append((time.time() - t0) * 1000)
        time.sleep(max(0, t_start + (k + 1) * 0.32 - time.time()))
    t0 = time.time()
    ct.http("POST", f"/v1/audio/streams/{sid}/end")
    t_end = (time.time() - t0) * 1000
    part = {"type": "audio_stream", "audio_stream": {"id": sid}}
    chunks, t_first, t_pause, reply = ct.sse({"messages": [ct.VOICE, {"role": "user", "content": [part]}], "temperature": 0, "max_tokens": 80,
                                              "audio_pause": True, **NO_THINKING})
    pause = next((c["audio_pause"] for c in chunks if "audio_pause" in c), None)
    tps = next((c["timings"].get("predicted_per_second") for c in reversed(chunks) if c.get("timings")), None)
    ct.http("DELETE", f"/v1/audio/streams/{sid}")
    row = {"seconds": round(len(pcm) / 32000, 2), "push_mean_ms": round(statistics.mean(push), 1), "push_worst_ms": round(max(push), 1),
           "end_ms": round(t_end, 1), "end_to_first_token_ms": round(t_end + (t_first or 0) * 1000), "pause": pause,
           "reply_tps": tps and round(tps, 1), "reply": reply, "ok": question_check(reply)}
    OUT.setdefault("voice", {})[name] = row
    print(f"voice, {name} ({row['seconds']} s, live): piece of 320 ms mean {row['push_mean_ms']} ms, worst {row['push_worst_ms']} ms; "
          f"end {row['end_ms']} ms; first token {row['end_to_first_token_ms']} ms after the last sample; pause {pause and round(pause, 3)}; "
          f"{'OK' if row['ok'] else 'WRONG'} {reply[:110]!r}")
    return row["ok"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", type=Path, default=Path.home() / "src/qwen4-ear/test_audio")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--sleep-check", type=int, default=0)
    args = ap.parse_args()

    _, st = ct.http("GET", "/v1/audio/status")
    OUT["ear"] = st
    print(f"ear: {json.dumps(st)}")
    speed = probe()
    OUT["start_check_prompt_tps"] = round(speed)
    print(f"start check: prompt speed {speed:.0f} tok/s ({'OK' if speed >= 400 else 'the server did not fit in VRAM'})")
    if speed < 400:
        if args.json:
            args.json.write_text(json.dumps(OUT, indent=1))
        return 3

    text("prose without thinking", "Write a paragraph of about 150 words about the sea at night.", 220, False)
    text("code with thinking", "Write a Python function that merges two sorted lists into one sorted list, with a short docstring.", 500, True)

    ok = True
    t0 = time.time()
    status, out, dt = ct.chat([ct.VOICE, {"role": "user", "content": [ct.audio_part(args.audio / "full_question.wav")]}], audio_pause=True, reasoning_effort="off")
    reply = ct.text_of(out)
    good = "paris" in reply.lower()
    ok &= good
    OUT.setdefault("voice", {})["question as a file"] = {"ms": round(dt * 1000), "pause": out.get("audio_pause"), "reply": reply, "ok": good}
    print(f"voice, question as a file: {dt * 1000:.0f} ms, pause {out.get('audio_pause')}, {'OK' if good else 'WRONG'} {reply[:110]!r}")
    ok &= live("command", args.audio / "full_command.wav", lambda r: "timer" in r.lower())
    ok &= live("market", args.audio / "full_market.wav", lambda r: sum(w in r.lower() for w in ("apple", "bread", "honey")) >= 2)
    ok &= live("math", args.audio / "full_math.wav", lambda r: "56" in r or "fifty" in r.lower())
    text("prose again, after the voice turns", "Write a paragraph of about 150 words about a walk in the hills.", 220, False)

    if args.sleep_check:
        print(f"waiting {args.sleep_check + 8} s for the server to sleep")
        time.sleep(args.sleep_check + 8)
        _, props = ct.http("GET", "/props")
        asleep = props.get("is_sleeping")
        t0 = time.time()
        status, out, dt = ct.chat([ct.VOICE, {"role": "user", "content": [ct.audio_part(args.audio / "full_math.wav")]}], reasoning_effort="off")
        reply = ct.text_of(out)
        _, st = ct.http("GET", "/v1/audio/status")
        good = status == 200 and ("56" in reply or "fifty" in reply.lower())
        ok &= good
        OUT["sleep"] = {"was_asleep": asleep, "wake_ms": round(dt * 1000), "reply": reply, "ok": good, "ear_after": st}
        print(f"sleep: asleep {asleep}; a sound woke it in {dt:.1f} s, {'OK' if good else 'WRONG'} {reply[:80]!r}; ear after: {json.dumps(st)}")

    if args.json:
        args.json.write_text(json.dumps(OUT, indent=1))
    print("voice turns as expected" if ok else "a voice turn was not as expected")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
