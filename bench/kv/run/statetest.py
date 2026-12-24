#!/usr/bin/env python3
"""statetest.py <label> [--port N] [--tokens 6000]
Checks that the K/V cache survives a save and a restore of the slot (llama-server started with --slot-save-path).
  1. a prompt of about <tokens> tokens, 40 tokens generated at temperature 0            -> text 1
  2. the slot is saved
  3. the prompt plus text 1 as tokens, 40 more tokens with the top-5 log-probabilities  -> run A (live cache)
  4. the slot is erased and restored from the file, then the request of step 3 again    -> run B (restored cache)
B must reuse the cache (only the last token evaluated). The verdict is IDENTICAL if B gives the same tokens and
log-probabilities as A, CLOSE if the mean log-probability difference stays below 0.05, FAIL otherwise.
Two things make a restored run differ a little from the live one without the cache being wrong:
- this model rebuilds the pooled indexer keys of the whole sequence after a restore, and with the fused Vulkan kernels
  a few of them come out one rounding step away from the ones built token by token (none with GGML_VK_DISABLE_FUSION=1);
- with an F16 window (LLAMA_KV_WINDOW, --window) a state file holds the quantized cache alone, so the restored run
  reads the last cells at the cache's precision."""
import argparse, json, os, sys, urllib.request
ap = argparse.ArgumentParser(); ap.add_argument('label'); ap.add_argument('--port', type=int, default=8095); ap.add_argument('--tokens', type=int, default=6000); ap.add_argument('--window', action='store_true')
a = ap.parse_args(); BASE = f'http://127.0.0.1:{a.port}'; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def post(path, body): return json.load(urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=1800))
text = open(f'{ROOT}/data/prose.txt', errors='replace').read()[300000:300000 + a.tokens * 5]
toks = post('/tokenize', {'content': text, 'add_special': True})['tokens'][:a.tokens]
gen = dict(n_predict=40, temperature=0, seed=1, cache_prompt=True, return_tokens=True, n_probs=5, post_sampling_probs=False)
r1 = post('/completion', dict(gen, prompt=toks))
p2 = toks + r1['tokens']
sv = post('/slots/0?action=save', {'filename': f'{a.label}.bin'})
ra = post('/completion', dict(gen, prompt=p2))
post('/slots/0?action=erase', {})
rs = post('/slots/0?action=restore', {'filename': f'{a.label}.bin'})
rb = post('/completion', dict(gen, prompt=p2))
def lps(r): return [(c['id'], c['logprob'], tuple((t['id'], t['logprob']) for t in c['top_logprobs'])) for c in r['completion_probabilities']]
la, lb = lps(ra), lps(rb)
same_tok = ra['tokens'] == rb['tokens']
maxd = max((abs(x[1] - y[1]) for x, y in zip(la, lb)), default=0.0)
exact = la == lb
n_same = sum(1 for x, y in zip(ra['tokens'], rb['tokens']) if x == y)
meand = sum(abs(x[1] - y[1]) for x, y in zip(la, lb) if x[0] == y[0]) / max(sum(1 for x, y in zip(la, lb) if x[0] == y[0]), 1)
print(f"{a.label}: saved {sv.get('n_saved')} tokens, {sv.get('n_written', 0) / 1048576:.1f} MiB ({sv.get('n_written', 0) / max(sv.get('n_saved', 1), 1):.0f} bytes per token); restored {rs.get('n_restored')} tokens")
print(f"{a.label}: live run evaluated {ra['timings']['prompt_n']} prompt tokens, restored run {rb['timings']['prompt_n']}")
print(f"{a.label}: tokens equal: {same_tok} ({n_same}/{len(ra['tokens'])} the same); log-probabilities identical: {exact}; largest difference {maxd:.3g}, mean {meand:.3g}")
reused = rb['timings']['prompt_n'] <= 2 and rs.get('n_restored') == sv.get('n_saved')
verdict = 'FAIL' if not reused or meand >= 0.05 else 'IDENTICAL' if same_tok and maxd < 1e-4 else 'CLOSE'
print(f"{a.label}: {verdict}"); sys.exit(0 if verdict != 'FAIL' else 1)
