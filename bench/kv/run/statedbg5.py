#!/usr/bin/env python3
"""statedbg5.py <label>: save (a), restore, decode one token, save (d). The caller compares the indexer rows."""
import json, os, sys, urllib.request
label = sys.argv[1]; BASE = 'http://127.0.0.1:8095'; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def post(path, body): return json.load(urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=1800))
text = open(f'{ROOT}/data/prose.txt', errors='replace').read()[300000:300000 + 6000 * 5]
toks = post('/tokenize', {'content': text, 'add_special': True})['tokens'][:6000]
gen = dict(n_predict=40, temperature=0, seed=1, cache_prompt=True, return_tokens=True, n_probs=5, post_sampling_probs=False)
r1 = post('/completion', dict(gen, prompt=toks)); p2 = toks + r1['tokens']
post('/slots/0?action=save', {'filename': f'{label}-a.bin'})
# live: decode the last prompt token and one more, then save
post('/completion', dict(gen, prompt=p2, n_predict=1)); print(post('/slots/0?action=save', {'filename': f'{label}-l.bin'}))
post('/slots/0?action=erase', {}); post('/slots/0?action=restore', {'filename': f'{label}-a.bin'})
post('/completion', dict(gen, prompt=p2, n_predict=1)); print(post('/slots/0?action=save', {'filename': f'{label}-d.bin'}))
