#!/usr/bin/env python3
"""A text-only request against EAR_URL, to fill the buffers of a test server and read its speed. Standard library only."""
import json
import os
import time
import urllib.request

URL = os.environ.get("EAR_URL", "http://127.0.0.1:8097")


def chat(prompt, max_tokens):
    body = {"messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time()
    out = json.load(urllib.request.urlopen(req, timeout=600))
    return out, time.time() - t0


long_prompt = "Here is a list of numbers to keep in mind: " + " ".join(str(i * 7919 % 10007) for i in range(1500)) + "\nNow write a short paragraph about lighthouses."
for name, prompt, n in (("short", "Write three sentences about the sea.", 120), ("long prompt", long_prompt, 200)):
    out, dt = chat(f"(request {time.time():.3f}) " + prompt, n)  # the number keeps the prompt cache out of the reading
    t = out.get("timings", {})
    print(f"text {name}: prompt {t.get('prompt_n')} tok at {t.get('prompt_per_second', 0):.0f} tok/s, "
          f"{t.get('predicted_n')} tok at {t.get('predicted_per_second', 0):.1f} tok/s, {dt:.2f} s")
