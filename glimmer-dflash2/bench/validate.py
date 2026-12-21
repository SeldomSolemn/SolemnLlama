#!/usr/bin/env python3
"""validate.py run <label>   -> logs/val_<label>.json  (top-20 next-token logprobs at many context lengths, raw completion, one token)
   validate.py cmp <a> <b>   -> agreement between two runs
Compares what the model itself computes, which generated text cannot: two correct builds drift apart in greedy text after a few hundred characters."""
import json, sys, os, math, urllib.request
B = os.path.dirname(os.path.abspath(__file__)); URL = 'http://127.0.0.1:8091/completion'
SRC = (os.environ.get('LLAMA_CPP_SRC', os.path.expanduser('~/src/llama.cpp')).rstrip('/') + '/src/')
CODE = ''.join(open(SRC + f).read() for f in ('llama-graph.cpp', 'llama-context.cpp', 'llama-kv-cache.cpp'))
PROSE = ''.join(open('/usr/share/licenses/spdx/' + f).read() for f in ('GPL-3.0-only.txt', 'LGPL-2.1-only.txt', 'MPL-2.0.txt', 'Apache-2.0.txt'))
PY = open(__import__('argparse').__file__).read()
def prompts():
    out = []
    for name, text in (('code', CODE), ('prose', PROSE), ('py', PY)):
        for nch in (700, 1800, 3500, 7000, 14000, 28000):
            for off in (0, 5003, 11117):
                if off + nch <= len(text): out.append((f'{name}-{nch}-{off}', text[off:off + nch]))
    for nch in (56000, 105000):
        out.append((f'deep-{nch}', CODE[1000:1000 + nch]))
    return out
if sys.argv[1] == 'run':
    res = {}
    for name, text in prompts():
        body = dict(prompt=text, n_predict=1, n_probs=20, temperature=0, cache_prompt=False, seed=1)
        r = json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=900))
        cp = r['completion_probabilities'][0]; top = cp.get('top_logprobs') or cp.get('top_probs')
        res[name] = dict(n=r['tokens_evaluated'], top=[(t['id'], t.get('logprob', math.log(max(t.get('prob', 1e-30), 1e-30)))) for t in top])
    json.dump(res, open(f'{B}/logs/val_{sys.argv[2]}.json', 'w')); print(f"saved {len(res)} prompts, tokens {sum(v['n'] for v in res.values())}")
else:
    a = json.load(open(f'{B}/logs/val_{sys.argv[2]}.json')); b = json.load(open(f'{B}/logs/val_{sys.argv[3]}.json'))
    agree = 0; d1 = []; kls = []; worst = []; flips = []
    for k in a:
        if k not in b: continue
        ta = {int(i): v for i, v in a[k]['top']}; tb = {int(i): v for i, v in b[k]['top']}
        ia, ib = a[k]['top'][0][0], b[k]['top'][0][0]; agree += ia == ib
        if ia != ib: flips.append((k, round(a[k]['top'][0][1] - a[k]['top'][1][1], 4)))
        d1.append(abs(a[k]['top'][0][1] - tb.get(ia, -30)))
        kl = sum(math.exp(la) * (la - tb.get(i, la - 5)) for i, la in ta.items()); kls.append(kl); worst.append((kl, k, a[k]['n']))
    worst.sort(reverse=True)
    print(f"{sys.argv[2]} vs {sys.argv[3]}: top-1 agree {agree}/{len(d1)}; |dlogprob(top1)| mean {sum(d1)/len(d1):.5f} max {max(d1):.5f}; "
          f"KL(top20) mean {sum(kls)/len(kls):.6f} max {max(kls):.6f}; worst: " + ', '.join(f"{k}(n={n}) {kl:.5f}" for kl, k, n in worst[:3])
          + (f"; top-1 flips (gap between a's first and second choice): {flips}" if flips else ''))
