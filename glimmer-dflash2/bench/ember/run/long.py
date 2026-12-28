#!/usr/bin/env python3
"""long.py <label> [n_predict] [--port N]: one request at temperature 0 that writes past the sliding window of the
39 windowed layers (2,048 tokens) and past the size of their cache (4,096 cells), every round a drafted one.
Prints the tokens written, the speed, the share of drafted tokens kept in each third of the text, and the end of it."""
import json, sys, urllib.request
label = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 6000
port = int(sys.argv[sys.argv.index('--port') + 1]) if '--port' in sys.argv else 8091
B = f'http://127.0.0.1:{port}'
def post(path, body):
    return json.load(urllib.request.urlopen(urllib.request.Request(B + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=3600))
msg = [{'role': 'user', 'content': 'Write a complete beginner\'s handbook for keeping a vegetable garden through one full year, month by month. '
        'For every month give the tasks, what to sow, what to harvest, common mistakes and a short checklist. Be thorough and do not stop early; '
        'after December add an appendix on soil, compost, watering, tools and pests, one section each.'}]
prompt = post('/apply-template', {'messages': msg, 'reasoning_effort': 'low'})['prompt']
parts = []; text = ''; prev = None
for k in range(3):   # three requests that each continue the text: the statistics of each third
    r = post('/completion', {'prompt': prompt + text, 'n_predict': n // 3, 'temperature': 0, 'cache_prompt': True, 'seed': 1})
    t = r['timings']; text += r['content']
    parts.append((t['predicted_n'], t['predicted_per_second'], t.get('draft_n', 0), t.get('draft_n_accepted', 0), r.get('stop_type', ''), r.get('tokens_evaluated', 0)))
    if r.get('stop_type') == 'eos': break
for k, (pn, tps, dn, da, st, pe) in enumerate(parts):
    print(f"{label}: part {k + 1}: prompt {pe} tokens, wrote {pn} at {tps:.1f} tok/s, drafted {dn}, kept {da} ({da / max(dn, 1):.3f}), stop {st}", flush=True)
print(f"{label}: end of the text: {text[-240:]!r}")
json.dump({'text': text, 'parts': parts}, open(__file__.rsplit('/', 1)[0] + f'/logs/{label}.long.json', 'w'))
