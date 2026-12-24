#!/usr/bin/env python3
"""Exercise the audio API of a llama-server with an ear (--ear). Standard library only.

    EAR_URL=http://127.0.0.1:8097 client_test.py [--audio DIR] [--json OUT.json] [--skip-unload] [--slots] [--media-file NAME]

--slots: the server runs with --slot-save-path, check saved slots with sounds.
--media-file NAME: the folder of --media-path holds full_math.wav under this name, check a file:// audio_url.

DIR holds the test clips (default: ~/src/qwen4-ear/test_audio): full_question.wav, full_command.wav, ...
Prints one line per check and exits 1 if a check failed.
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

URL = os.environ.get("EAR_URL", "http://127.0.0.1:8097")
RESULTS = {"checks": [], "timings": {}}
FAILED = []


def check(name, ok, detail=""):
    RESULTS["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        FAILED.append(name)


def http(method, path, body=None, raw=None, timeout=300):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    headers = {"Content-Type": "application/octet-stream" if raw is not None else "application/json"}
    req = urllib.request.Request(URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        text = e.read()
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, {"raw": text.decode(errors="replace")}


def sse(body, timeout=300):
    """streamed chat -> (chunks, seconds to the first content token, seconds to the pause chunk, text)"""
    body = dict(body, stream=True)
    req = urllib.request.Request(URL + "/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    chunks, t_first, t_pause, text = [], None, None, ""
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            c = json.loads(line[5:])
            chunks.append(c)
            if "audio_pause" in c and t_pause is None:
                t_pause = time.time() - t0
            for ch in c.get("choices", []):
                piece = ch.get("delta", {}).get("content") or ""
                if piece and t_first is None:
                    t_first = time.time() - t0
                text += piece
    return chunks, t_first, t_pause, text


def b64(path):
    return base64.b64encode(Path(path).read_bytes()).decode()


def pcm16(path):
    w = wave.open(str(path))
    assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2, path
    return w.readframes(w.getnframes())


def wav_bytes(pcm):
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    return buf.getvalue()


def audio_part(path):
    return {"type": "input_audio", "input_audio": {"data": b64(path), "format": "wav"}}


# the system prompt of ear.py
VOICE = {"role": "system", "content": "You are a helpful voice assistant. Reply briefly."}


def chat(messages, **kw):
    body = {"messages": messages, "temperature": 0, "max_tokens": 80, "chat_template_kwargs": {"enable_thinking": False},
            "timings_per_token": False}
    body.update(kw)
    t0 = time.time()
    status, out = http("POST", "/v1/chat/completions", body)
    return status, out, time.time() - t0


def text_of(out):
    try:
        return out["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return json.dumps(out)[:300]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", type=Path, default=Path.home() / "src/qwen4-ear/test_audio")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--skip-unload", action="store_true")
    ap.add_argument("--slots", action="store_true")
    ap.add_argument("--media-file")
    args = ap.parse_args()
    A = args.audio
    T = RESULTS["timings"]

    # --- what the server says about itself
    status, models = http("GET", "/v1/models")
    mods = json.dumps(models)
    check("models list audio as an input", status == 200 and '"audio"' in mods)
    status, st = http("GET", "/v1/audio/status")
    check("status: the ear is loaded after the start", status == 200 and st.get("loaded") is True, json.dumps(st))
    RESULTS["status"] = st

    # --- a sound in a message
    q = [{"role": "user", "content": [audio_part(A / "full_question.wav")]}]
    status, out, dt = chat(q, audio_pause=True)
    check("input_audio: capital of France -> Paris", status == 200 and "Paris" in text_of(out), f"{text_of(out)!r} in {dt*1000:.0f} ms")
    check("audio_pause is in the reply", isinstance(out.get("audio_pause"), float) and 0 <= out["audio_pause"] <= 1, f"{out.get('audio_pause')}")
    T["clip_first_request_ms"] = dt * 1000
    T["clip_first_request_timings"] = out.get("timings")
    RESULTS["pause_question"] = out.get("audio_pause")
    n_prompt = out.get("usage", {}).get("prompt_tokens")

    status, out2, dt = chat(q, audio_pause=True)
    cached = (out2.get("timings") or {}).get("cache_n")
    check("the same request again comes from the cache, with the same pause score",
          status == 200 and "Paris" in text_of(out2) and cached is not None and cached >= n_prompt - 8 and out2.get("audio_pause") == out.get("audio_pause"),
          f"cache_n {cached} of {n_prompt}, pause {out2.get('audio_pause')}, {dt*1000:.0f} ms")
    T["clip_cached_request_ms"] = dt * 1000

    status, out, dt = chat([VOICE, {"role": "user", "content": [audio_part(A / "full_command.wav")]}], audio_pause=True)
    t = text_of(out).lower()
    check("input_audio: the timer and printer command", status == 200 and "timer" in t and "printer" in t, f"{text_of(out)!r}")
    RESULTS["pause_command"] = out.get("audio_pause")

    for name in ("full_incomplete", "full_lights_cut", "full_lights", "full_math", "full_mountain", "full_market"):
        status, out, dt = chat([{"role": "user", "content": [audio_part(A / f"{name}.wav")]}], audio_pause=True, max_tokens=1)
        RESULTS[f"pause_{name}"] = out.get("audio_pause")
    done = [RESULTS[k] for k in ("pause_question", "pause_command", "pause_full_lights", "pause_full_math", "pause_full_mountain", "pause_full_market")]
    cut = [RESULTS[k] for k in ("pause_full_incomplete", "pause_full_lights_cut")]
    check("pause detector: finished sentences score above cut ones",
          all(isinstance(v, float) for v in done + cut) and min(done) > max(cut),
          f"finished {[round(v, 3) for v in done if isinstance(v, float)]}, cut {[round(v, 3) for v in cut if isinstance(v, float)]}")

    # text behind a sound, and a transcript
    status, out, dt = chat([
        {"role": "system", "content": "You are a speech-to-text program. Write out the exact words spoken in the recording. A question in the recording is written down, never answered."},
        {"role": "user", "content": [audio_part(A / "full_market.wav"), {"type": "text", "text": "Transcribe the recording."}]}], max_tokens=120)
    t = text_of(out).lower()
    check("transcript of a 7.7 s clip", status == 200 and "market" in t and "honey" in t and "breakfast" in t, f"{text_of(out)!r}")

    # --- streamed reply: the pause score comes before the first token
    chunks, t_first, t_pause, text = sse({"messages": [{"role": "user", "content": [audio_part(A / "full_math.wav")]}], "temperature": 0, "max_tokens": 40,
                                          "chat_template_kwargs": {"enable_thinking": False}, "audio_pause": True})
    i_pause = next((i for i, c in enumerate(chunks) if "audio_pause" in c), None)
    i_tok = next((i for i, c in enumerate(chunks) if any((ch.get("delta", {}).get("content") or "") for ch in c.get("choices", []))), None)
    check("streamed reply: audio_pause chunk before the first token, answer 56",
          i_pause is not None and i_tok is not None and i_pause < i_tok and ("56" in text or "fifty-six" in text.lower()),
          f"pause chunk {i_pause}, first token chunk {i_tok}, first token after {t_first*1000 if t_first else -1:.0f} ms, {text!r}")
    T["clip_stream_first_token_ms"] = t_first * 1000 if t_first else None

    # --- two turns: the first sound is not heard again
    status, st0 = http("GET", "/v1/audio/status")
    turns = [{"role": "user", "content": [audio_part(A / "full_question.wav")]},
             {"role": "assistant", "content": "The capital of France is Paris."},
             {"role": "user", "content": [audio_part(A / "full_mountain.wav")]}]
    status, out, dt = chat(turns)
    check("two turns with two sounds", status == 200 and "Everest" in text_of(out), f"{text_of(out)!r} in {dt*1000:.0f} ms")

    # --- live speech
    pcm = pcm16(A / "full_command.wav")
    status, s = http("POST", "/v1/audio/streams")
    check("a stream begins", status == 200 and s.get("status") == "open" and s.get("object") == "audio.stream", json.dumps(s))
    sid = s.get("id", "")
    piece = 320 * 16 * 2  # 320 ms
    t_push, polls = [], []
    part = {"type": "audio_stream", "audio_stream": {"id": sid}}
    for i, at in enumerate(range(0, len(pcm), piece)):
        t0 = time.time()
        status, s = http("POST", f"/v1/audio/streams/{sid}", raw=pcm[at:at + piece])
        t_push.append((time.time() - t0) * 1000)
        if status != 200:
            check("samples are added", False, json.dumps(s))
            break
        if i % 3 == 2:  # ask about the pause while the speaker goes on
            t0 = time.time()
            st_, o, _ = chat([VOICE, {"role": "user", "content": [part]}], audio_pause=True, max_tokens=1)
            polls.append((round(s["seconds"], 2), o.get("audio_pause"), round((time.time() - t0) * 1000)))
    check("samples are added in 320 ms pieces", status == 200 and abs(s.get("seconds", 0) - len(pcm) / 32000) < 0.01,
          f"{s.get('seconds')} s, push median {sorted(t_push)[len(t_push)//2]:.1f} ms, max {max(t_push):.1f} ms")
    T["push_ms"] = t_push
    RESULTS["pause_polls"] = polls
    print(f"      pause while speaking (seconds heard, score, ms): {polls}")
    t0 = time.time()
    status, s = http("POST", f"/v1/audio/streams/{sid}/end")
    t_end = (time.time() - t0) * 1000
    check("the stream ends", status == 200 and s.get("status") == "ended", f"{t_end:.1f} ms")
    chunks, t_first, t_pause, text = sse({"messages": [VOICE, {"role": "user", "content": [part]}], "temperature": 0, "max_tokens": 60,
                                          "chat_template_kwargs": {"enable_thinking": False}, "audio_pause": True})
    check("audio_stream part: the command is understood", "timer" in text.lower() and "printer" in text.lower(),
          f"first token {t_first*1000 if t_first else -1:.0f} ms after the request, {text!r}")
    T["stream_end_ms"] = t_end
    T["stream_first_token_ms"] = t_first * 1000 if t_first else None
    # the ended stream stays valid in a later turn
    status, out, dt = chat([VOICE, {"role": "user", "content": [part]}, {"role": "assistant", "content": text},
                            {"role": "user", "content": "What did I ask you to remind me about? One word."}])
    check("the ended stream is valid in a later turn", status == 200 and "printer" in text_of(out).lower(), f"{text_of(out)!r}")

    # --- a long sound: six sentences with half a second of silence between them
    names = ("full_question", "full_command", "full_math", "full_mountain", "full_lights", "full_market")
    long_pcm = (b"\0" * 16000).join(pcm16(A / f"{n}.wav") for n in names)
    seconds = len(long_pcm) / 32000
    long_part = {"type": "input_audio", "input_audio": {"data": base64.b64encode(wav_bytes(long_pcm)).decode(), "format": "wav"}}
    transcript = [{"role": "system", "content": "You are a speech-to-text program. Write out the exact words spoken in the recording. A question in the recording is written down, never answered."},
                  {"role": "user", "content": [long_part, {"type": "text", "text": "Transcribe the recording."}]}]
    status, out, dt = chat(transcript, max_tokens=300)
    t = text_of(out).lower()
    found = [w for w in ("france", "timer", "eight", "mountain", "lights", "honey") if w in t]
    check(f"transcript of a {seconds:.1f} s sound", status == 200 and len(found) >= 5, f"{len(found)} of 6 sentences found, {dt*1000:.0f} ms, {text_of(out)[:160]!r}")
    T["long_seconds"] = seconds
    T["long_request_ms"] = dt * 1000
    T["long_timings"] = out.get("timings")

    # the same sound live: what a piece costs once the window of the ear is full (8 s)
    status, s = http("POST", "/v1/audio/streams")
    lid = s.get("id", "")
    t_long = []
    for at in range(0, len(long_pcm), piece):
        t0 = time.time()
        status, s = http("POST", f"/v1/audio/streams/{lid}", raw=long_pcm[at:at + piece])
        t_long.append((time.time() - t0) * 1000)
    steady = sorted(t_long[30:])
    t0 = time.time()
    http("POST", f"/v1/audio/streams/{lid}/end")
    t_end_long = (time.time() - t0) * 1000
    chunks, t_first, t_pause, text = sse({"messages": [VOICE, {"role": "user", "content": [{"type": "audio_stream", "audio_stream": {"id": lid}}]}],
                                          "temperature": 0, "max_tokens": 40, "chat_template_kwargs": {"enable_thinking": False}, "audio_pause": True})
    check(f"a {seconds:.1f} s sound live", status == 200 and bool(steady) and t_first is not None,
          f"piece of 320 ms: median {steady[len(steady)//2]:.0f} ms, worst {steady[-1]:.0f} ms with a full window; end {t_end_long:.0f} ms; "
          f"first token {t_first*1000 if t_first else -1:.0f} ms after the request ({len(long_pcm)//32000*13} rows not seen before)")
    T["long_push_ms"] = t_long
    T["long_end_ms"] = t_end_long
    T["long_first_token_ms"] = t_first * 1000 if t_first else None

    # --- limits
    status, s = http("POST", "/v1/audio/streams")
    status, out = http("POST", f"/v1/audio/streams/{s.get('id')}", raw=b"\0" * (301 * 32000))
    check("a stream over 5 minutes is refused", status == 400, f"{status} {json.dumps(out)[:100]}")
    http("POST", f"/v1/audio/streams/{s.get('id')}/end")
    opened, refused = [], None
    for _ in range(40):
        status, s = http("POST", "/v1/audio/streams")
        if status != 200:
            refused = (status, json.dumps(s)[:100])
            break
        opened.append(s["id"])
    status, st_n = http("GET", "/v1/audio/status")
    check("the server keeps 16 streams", refused is not None and st_n.get("streams") == 16, f"{len(opened)} more begun, then {refused}; status says {st_n.get('streams')} streams")
    for i in opened:
        http("POST", f"/v1/audio/streams/{i}/end")
    status, s = http("POST", "/v1/audio/streams")
    check("an ended stream makes room for a new one", status == 200, json.dumps(s)[:100])
    http("POST", f"/v1/audio/streams/{s.get('id')}/end")

    # --- a stream is forgotten on request
    status, s = http("POST", "/v1/audio/streams")
    did = s.get("id", "")
    http("POST", f"/v1/audio/streams/{did}/end", raw=pcm16(A / "full_math.wav"))
    status, n0 = http("GET", "/v1/audio/status")
    status, out = http("DELETE", f"/v1/audio/streams/{did}")
    status_n, n1 = http("GET", "/v1/audio/status")
    check("DELETE forgets a stream", status == 200 and out.get("deleted") is True and n1.get("streams") == n0.get("streams") - 1,
          f"{json.dumps(out)}, streams {n0.get('streams')} -> {n1.get('streams')}")
    status, out, _ = chat([{"role": "user", "content": [{"type": "audio_stream", "audio_stream": {"id": did}}]}])
    status2, out2 = http("DELETE", f"/v1/audio/streams/{did}")
    check("a forgotten stream is refused by name", status == 400 and "no such stream" in json.dumps(out) and status2 == 400, f"{status} {json.dumps(out)[:110]}")

    # --- half a sample
    status, s = http("POST", "/v1/audio/streams")
    status, out = http("POST", f"/v1/audio/streams/{s.get('id')}", raw=b"\0\0\0")
    status2, s2 = http("POST", f"/v1/audio/streams/{s.get('id')}", raw=b"\0\0")
    check("a body with an odd count of bytes is refused", status == 400 and status2 == 200 and abs(s2.get("seconds", 1) - 1 / 16000) < 1e-9,
          f"{status} {json.dumps(out)[:110]}; then 2 bytes: {s2.get('seconds')} s")
    http("DELETE", f"/v1/audio/streams/{s.get('id')}")

    # --- where a sound may come from
    data_url = "data:audio/wav;base64," + b64(A / "full_question.wav")
    status, out, _ = chat([{"role": "user", "content": [{"type": "audio_url", "audio_url": {"url": data_url}}]}])
    check("audio_url with the sound in the request (data:)", status == 200 and "Paris" in text_of(out), f"{text_of(out)[:60]!r}")
    if not os.environ.get("EAR_REMOTE"):
        for kind, part in (("audio_url", {"type": "audio_url", "audio_url": {"url": "http://127.0.0.1:9/nothing.wav"}}),
                           ("input_audio", {"type": "input_audio", "input_audio": {"data": "https://127.0.0.1:9/nothing.wav", "format": "wav"}})):
            t0 = time.time()
            status, out, _ = chat([{"role": "user", "content": [part]}])
            check(f"{kind} with a http(s) address is refused without --ear-remote-audio",
                  status == 400 and "--ear-remote-audio" in json.dumps(out), f"{status} in {(time.time() - t0) * 1000:.0f} ms {json.dumps(out)[:120]}")
    if args.media_file:
        status, out, _ = chat([{"role": "user", "content": [{"type": "audio_url", "audio_url": {"url": "file://" + args.media_file}}]}])
        check("audio_url with a file:// under --media-path", status == 200 and ("56" in text_of(out) or "fifty-six" in text_of(out).lower()), f"{text_of(out)[:60]!r}")
        status, out, _ = chat([{"role": "user", "content": [{"type": "audio_url", "audio_url": {"url": "file://../" + args.media_file}}]}])
        check("a file:// that leaves --media-path is refused", status == 400, f"{status} {json.dumps(out)[:100]}")

    # --- saved slots: the file holds the state of the model and the keys of the rows, a request brings its sounds
    if args.slots:
        first = [VOICE, {"role": "user", "content": [audio_part(A / "full_question.wav")]}]
        status, out, _ = chat(first, audio_pause=True)
        n_first, pause_first = out.get("usage", {}).get("prompt_tokens", 0), out.get("audio_pause")
        status, sv = http("POST", "/slots/0?action=save", {"filename": "ear-test.bin"})
        check("a slot with a sound is saved", status == 200 and sv.get("n_saved", 0) >= n_first, json.dumps(sv)[:120])

        def restore():
            chat([{"role": "user", "content": "What is two plus two? One number."}], max_tokens=8)  # the slot holds something else
            return http("POST", "/slots/0?action=restore", {"filename": "ear-test.bin"})

        status, rs = restore()
        status2, out, dt = chat(first, audio_pause=True)
        cached = (out.get("timings") or {}).get("cache_n", 0)
        check("restored slot: the same request uses it, with the pause score that was read",
              status == 200 and status2 == 200 and "Paris" in text_of(out) and cached >= n_first - 8 and out.get("audio_pause") == pause_first,
              f"restore {json.dumps(rs)[:80]}, cache_n {cached} of {n_first}, pause {out.get('audio_pause')}, {text_of(out)[:40]!r}")

        restore()
        other = [{"role": "system", "content": "You answer in one short sentence."}, first[1]]
        status, out, dt = chat(other)
        cached = (out.get("timings") or {}).get("cache_n", 0)
        check("restored slot: the sound is evaluated again from the request when the prompt before it changes",
              status == 200 and "Paris" in text_of(out) and cached < 14, f"cache_n {cached}, {text_of(out)[:60]!r}")

        restore()
        status, out, dt = chat(first + [{"role": "assistant", "content": "The capital of France is Paris."},
                                        {"role": "user", "content": [audio_part(A / "full_mountain.wav")]}])
        cached = (out.get("timings") or {}).get("cache_n", 0)
        check("restored slot: the talk goes on with a second sound", status == 200 and "Everest" in text_of(out) and cached >= 30,
              f"cache_n {cached}, {text_of(out)[:60]!r}")

        # a live stream that the server forgot after the slot was saved
        status, s = http("POST", "/v1/audio/streams")
        gone = s.get("id", "")
        http("POST", f"/v1/audio/streams/{gone}/end", raw=pcm16(A / "full_command.wav"))
        gone_part = {"type": "audio_stream", "audio_stream": {"id": gone}}
        status, out, _ = chat([VOICE, {"role": "user", "content": [gone_part]}])
        heard = "timer" in text_of(out).lower()
        http("POST", "/slots/0?action=save", {"filename": "ear-test.bin"})
        http("DELETE", f"/v1/audio/streams/{gone}")
        restore()
        status, out, _ = chat([VOICE, {"role": "user", "content": [gone_part]}])
        status2, out2, _ = chat([VOICE, {"role": "user", "content": [audio_part(A / "full_command.wav")]}])
        check("restored slot: a stream that is gone gives a clear error, the sound itself is heard again",
              heard and status == 400 and "no such stream" in json.dumps(out) and status2 == 200 and "timer" in text_of(out2).lower(),
              f"{status} {json.dumps(out)[:90]}; as a file: {text_of(out2)[:50]!r}")
        status, er = http("POST", "/slots/0?action=erase")
        status2, out, _ = chat(first)
        check("an erased slot hears the sound again", status == 200 and status2 == 200 and "Paris" in text_of(out), f"{text_of(out)[:40]!r}")

    # --- errors
    status, out, _ = chat([{"role": "user", "content": "Hello."}], audio_pause=True)
    check("audio_pause without a sound is refused", status == 400, f"{status} {json.dumps(out)[:120]}")
    status, out = http("POST", "/v1/audio/streams/aud_nope", raw=b"\0\0")
    check("an unknown stream is refused", status == 400 and "no such stream" in json.dumps(out), f"{status} {json.dumps(out)[:120]}")
    status, out, _ = chat([{"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": base64.b64encode(b'not audio at all').decode(), "format": "wav"}}]}])
    check("a file that is no sound is refused", status == 400, f"{status} {json.dumps(out)[:120]}")

    # --- switching the ear off and on
    if not args.skip_unload:
        t0 = time.time()
        status, st1 = http("POST", "/v1/audio/unload", {})
        T["unload_ms"] = (time.time() - t0) * 1000
        check("unload", status == 200 and st1.get("loaded") is False, f"{T['unload_ms']:.0f} ms")
        status, out, dt = chat([{"role": "user", "content": "What is two plus two? Answer with one number."}])
        check("text chat goes on without the ear", status == 200 and "4" in text_of(out), f"{text_of(out)!r}")
        status, out, dt = chat(q)
        status2, st2 = http("GET", "/v1/audio/status")
        check("a sound it has heard before needs no ear", status == 200 and "Paris" in text_of(out) and st2.get("loaded") is False, f"{text_of(out)!r}")
        t0 = time.time()
        # a sound that was not heard in this run: complete sentences with silence before them
        fresh = {"type": "input_audio", "input_audio": {"data": base64.b64encode(wav_bytes(b"\0" * 9600 + pcm16(A / "full_market.wav"))).decode(), "format": "wav"}}
        status, out, dt = chat([VOICE, {"role": "user", "content": [fresh]}])
        status2, st3 = http("GET", "/v1/audio/status")
        bought = [w for w in ("apple", "bread", "honey") if w in text_of(out).lower()]
        check("a new sound loads the ear again by itself", status == 200 and st3.get("loaded") is True and len(bought) >= 2,
              f"{dt*1000:.0f} ms with the load, {text_of(out)[:80]!r}")
        T["reload_request_ms"] = dt * 1000
        T["reload_ms"] = st3.get("load_ms")

    if args.json:
        args.json.write_text(json.dumps(RESULTS, indent=1))
    print(f"{len(RESULTS['checks']) - len(FAILED)} of {len(RESULTS['checks'])} checks passed")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
