#!/usr/bin/env python3
"""Smoke and speed check of a running llama-server. Usage: gate.py <port>. Prints one JSON line.
Standard library only. Fixed prompts and seeds, so two builds are compared on the same work."""
import json, sys, urllib.request

PORT = int(sys.argv[1])
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"

def call(body, timeout=600):
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))

def module():
    out = ['"""Order bookkeeping helpers."""', "", "import math", ""]
    for i in range(24):
        out += [f"def total_{i}(items, rate={i + 1}):",
                f'    """Sum the items and apply rate {i + 1}."""',
                "    cur = 0",
                "    for item in items:",
                f"        cur += item * rate + {i}",
                "    if cur < 0:",
                "        cur = 0",
                "    return math.floor(cur)", ""]
    return "\n".join(out)

PROMPTS = [
    ("think", "Three friends split a bill of 187.50 so that Ana pays twice what Ben pays and Cy pays 12.50 more than Ben. "
              "Work out what each pays, then check the result.", 400),
    ("code", "Write a Python function that parses an ISO 8601 duration such as P3DT4H5M into seconds, with tests.", 400),
    ("edit", "Reply with this module unchanged except that every variable `cur` is renamed to `acc`, in one code block.\n\n"
             "```python\n" + module() + "\n```", 500),
]

res = {"sanity": "fail", "tool": "fail", "speed": 0.0, "prefill": 0.0, "detail": {}}
try:
    r = call(dict(messages=[{"role": "user", "content": "What is 17 * 23? Answer with just the number."}],
                  max_tokens=1500, seed=1, stream=False, reasoning_effort="low"))
    if "391" in (r["choices"][0]["message"].get("content") or ""):
        res["sanity"] = "ok"

    tools = [{"type": "function", "function": {"name": "read_file", "description": "Read a file from disk",
              "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]
    r = call(dict(messages=[{"role": "user", "content": "Use the read_file tool to read /etc/hostname."}],
                  tools=tools, max_tokens=800, seed=1, stream=False, reasoning_effort="low"))
    tc = r["choices"][0]["message"].get("tool_calls") or []
    if tc and tc[0]["function"]["name"] == "read_file" and json.loads(tc[0]["function"]["arguments"]).get("path") == "/etc/hostname":
        res["tool"] = "ok"

    n_tok = ms = 0.0
    for name, text, n in PROMPTS:
        per = []
        for seed in (1, 2):
            r = call(dict(messages=[{"role": "user", "content": text}], max_tokens=n, seed=seed, stream=False, cache_prompt=False))
            t = r["timings"]
            n_tok += t["predicted_n"]; ms += t["predicted_ms"]
            per.append(round(t["predicted_per_second"], 1))
            if name == "edit" and t.get("prompt_n", 0) >= 300:
                res["prefill"] = max(res["prefill"], round(t["prompt_per_second"], 0))
        res["detail"][name] = per
    res["speed"] = round(n_tok / (ms / 1000.0), 1) if ms else 0.0
except Exception as err:  # the caller treats a missing field as a failed gate
    res["error"] = str(err)[:200]
print(json.dumps(res))
