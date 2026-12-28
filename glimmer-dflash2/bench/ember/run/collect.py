#!/usr/bin/env python3
"""collect.py <label> [--port 8091] [--chat-seeds 1,2] [--gen 500] [--only chat|code]
Requests on a running test server (srv.sh): the four chat prompts of ../../bench.py sampled at the server's defaults
(temperature 1.0, top-p 0.95, top-k 64) with each seed, then the two code prompts at temperature 0.
One row per request goes to requests.tsv: label, kind, prompt, seed, tokens written, tok/s, ms per pass,
tokens per pass, drafted tokens, drafted tokens kept. The texts go to logs/<label>.texts.json."""
import argparse, json, os, sys, urllib.request
ap = argparse.ArgumentParser(); ap.add_argument('label'); ap.add_argument('--port', type=int, default=8091)
ap.add_argument('--chat-seeds', default='1,2'); ap.add_argument('--gen', type=int, default=500); ap.add_argument('--only', default='')
a = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__))
U = lambda s: [{'role': 'user', 'content': s}]
CPP = open(os.path.join(HERE, '..', '..', 'vbench.cpp')).read()
CHAT = {
 'chat1': U("How does a heat pump heat a house when it is colder outside than inside, and at what point does it stop being worth running? Explain it to a curious adult."),
 'chat2': U("I have a free weekend, a bicycle, about 60 euros and no car. Suggest three quite different ways to spend it, with a rough schedule for each, and say which you would pick and why."),
 'chat3': U("A ferry leaves the north bank every 20 minutes starting at 07:00 and takes 35 minutes to cross; another leaves the south bank every 30 minutes starting at 07:10 and takes 35 minutes. Both run until 12:00. How many times do two ferries pass each other mid-river between 07:00 and 12:00? Show the reasoning."),
 'chat4': [{'role': 'user', 'content': "What is the difference between a mutex and a semaphore?"},
           {'role': 'assistant', 'content': "A mutex is a lock with an owner: only the thread that locked it may unlock it, and it protects one resource. A semaphore is a counter with no owner: any thread may release it, and it admits up to N holders."},
           {'role': 'user', 'content': "Then when would a binary semaphore behave differently from a mutex in practice? Give two concrete situations."}],
}
CODE = {
 'code1': U("Write a Python class for an LRU cache with a per-entry time-to-live. It needs get, put, delete and a method that removes expired entries, must be safe to use from several threads, and must not use functools. Include a short set of unittest tests."),
 'code2': U("Here is a C++ source file.\n\n```cpp\n" + CPP + "\n```\n\nExplain what this code does and how the pieces fit together."),
}
def post(body):
    return json.load(urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{a.port}/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=3600))
texts = {}
def run(kind, name, msgs, seed, temp):
    body = dict(messages=msgs, max_tokens=a.gen, seed=seed, cache_prompt=False)
    if temp is not None: body['temperature'] = temp
    r = post(body); t = r['timings']; m = r['choices'][0]['message']
    n = t['predicted_n']; ms = t['predicted_ms']; dn = t.get('draft_n', 0); da = t.get('draft_n_accepted', 0)
    # a pass = one run of the main model; passes = tokens written - drafted tokens kept
    passes = max(1, n - da)
    row = [a.label, kind, name, seed, n, f'{n / ms * 1000:.1f}', f'{ms / passes:.2f}', f'{n / passes:.2f}', dn, da]
    print('\t'.join(str(x) for x in row), flush=True)
    open(os.path.join(HERE, 'requests.tsv'), 'a').write('\t'.join(str(x) for x in row) + '\n')
    texts[f'{name}-{seed}'] = dict(reasoning=m.get('reasoning_content') or '', content=m.get('content') or '', timings=t)
if a.only in ('', 'chat'):
    for seed in [int(x) for x in a.chat_seeds.split(',')]:
        for name, msgs in CHAT.items(): run('chat', name, msgs, seed, None)
if a.only in ('', 'code'):
    for name, msgs in CODE.items(): run('code-t0', name, msgs, 1, 0)
json.dump(texts, open(os.path.join(HERE, 'logs', f'{a.label}.texts.json'), 'w'), indent=1)
