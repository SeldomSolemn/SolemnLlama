#!/usr/bin/env python3
"""lossless.py run <label> [n_predict]  -> logs/ll_<label>.json   greedy (temperature 0) token streams with the top-2 probabilities at every step
   lossless.py cmp <a> <b>              -> where two runs part, and how close the two candidates were at that step in each run
Drafting is lossless when the main model decides every token. Two correct runs can still part where the first and second choice
are almost equally likely (the check of several tokens at once rounds differently from one token at a time), so the comparison
reports the probability gap at the first difference: a real fault shows as a large gap, a rounding tie as a small one."""
import json, sys, os, math, urllib.request
B = os.path.dirname(os.path.abspath(__file__)); BASE = 'http://127.0.0.1:8091'
def post(path, body):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=1800))
SRC = (os.environ.get('LLAMA_CPP_SRC', os.path.expanduser('~/src/llama.cpp')).rstrip('/') + '/src/')
PY = open(__import__('colorsys').__file__).read()
CPP = open(SRC + 'llama-kv-cache.cpp').read()
U = lambda t: [{'role': 'user', 'content': t}]
CHATS = {
 'prose':   (U("Why do we have leap years, and why is the rule for century years different? Explain briefly."), 'low'),
 'reason':  (U("A tank is filled by two pipes: one alone takes 6 hours, the other alone takes 9 hours. A drain empties the full tank in 12 hours. With all three open, how long does it take to fill the tank? Show the steps."), 'medium'),
 'list':    (U("Give me a packing list for a three-day winter hike with one night in a hut, grouped by purpose."), 'low'),
 'code':    (U("Write a Python function that merges overlapping intervals and returns them sorted, with a docstring and three asserts."), 'low'),
 'explain': (U("Here is part of a C++ source file.\n\n```cpp\n" + CPP[3000:9000] + "\n```\n\nSummarise what it does in five bullet points."), 'low'),
 'edit':    (U("Here is a Python module. Add full type hints to every function and reply with the complete updated file in one code block.\n\n```python\n" + PY[:5200] + "\n```"), 'low'),
}
if sys.argv[1] == 'run':
    n_predict = int(sys.argv[3]) if len(sys.argv) > 3 else 500
    res = {}
    for name, (msgs, effort) in CHATS.items():
        prompt = post('/apply-template', {'messages': msgs, 'reasoning_effort': effort})['prompt']
        r = post('/completion', {'prompt': prompt, 'n_predict': n_predict, 'temperature': 0, 'n_probs': 2, 'cache_prompt': False, 'seed': 1})
        steps = []
        for cp in r['completion_probabilities']:
            top = cp.get('top_logprobs') or cp.get('top_probs') or []
            lp = [(t['id'], t.get('logprob', math.log(max(t.get('prob', 1e-30), 1e-30)))) for t in top]
            steps.append((cp['id'], lp))
        t = r['timings']
        res[name] = dict(steps=steps, text=r['content'], n=t['predicted_n'], tps=t['predicted_per_second'], dn=t.get('draft_n', 0), da=t.get('draft_n_accepted', 0))
        print(f"{sys.argv[2]:20s} {name:8s} {t['predicted_n']:4d} tokens at {t['predicted_per_second']:6.1f} tok/s, drafted {t.get('draft_n', 0)}, accepted {t.get('draft_n_accepted', 0)}", flush=True)
    json.dump(res, open(f'{B}/logs/ll_{sys.argv[2]}.json', 'w'))
else:
    a = json.load(open(f'{B}/logs/ll_{sys.argv[2]}.json')); b = json.load(open(f'{B}/logs/ll_{sys.argv[3]}.json'))
    same = 0; tot = 0
    for name in a:
        if name not in b: continue
        sa, sb = a[name]['steps'], b[name]['steps']; n = min(len(sa), len(sb)); tot += 1
        i = next((k for k in range(n) if sa[k][0] != sb[k][0]), None)
        if i is None:
            same += 1; print(f"{name:8s} identical for all {n} tokens"); continue
        def gap(steps):
            lp = steps[i][1]
            return (lp[0][1] - lp[1][1]) if len(lp) > 1 else float('nan')
        def p_of(steps, tok):
            d = dict((int(t), l) for t, l in steps[i][1]); return d.get(tok)
        pa_b = p_of(sa, sb[i][0]); pb_a = p_of(sb, sa[i][0])
        print(f"{name:8s} same for {i} of {n} tokens, then part: gap between first and second choice {gap(sa):.4f} in {sys.argv[2]} and {gap(sb):.4f} in {sys.argv[3]} (log-probability); "
              f"each run's token is the other's {'second choice' if pa_b is not None and pb_a is not None else 'NOT in the top two'}")
    print(f"{same}/{tot} identical")
