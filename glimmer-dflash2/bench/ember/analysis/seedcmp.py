#!/usr/bin/env python3
"""seedcmp.py <ref> <run>...: the sampled chat texts of collect.py, request by request (same prompt, same seed).
Checking drafted tokens by matching draws every token from the main model's distribution with the request's own
random stream, so a drafted run writes the text of plain sampling until rounding moves one draw (the same near-ties
that part two temperature 0 runs). Prints, per request, the characters in common out of the reference's length."""
import json, os, sys
L = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'run', 'logs')
ld = lambda n: json.load(open(f'{L}/{n}.texts.json'))
txt = lambda v: (v.get('reasoning') or '') + '\x00' + (v.get('content') or '')
ref = ld(sys.argv[1])
for name in sys.argv[2:]:
    run = ld(name); out = []; tot = 0; n = 0
    for k in ref:
        if k not in run or not k.startswith('chat'): continue
        a, b = txt(ref[k]), txt(run[k]); m = min(len(a), len(b))
        c = next((i for i in range(m) if a[i] != b[i]), m)
        out.append(f'{k} {c}/{len(a)}'); tot += c; n += 1
    print(f'{name:10s} mean {tot / max(n, 1):6.0f} chars | ' + ', '.join(out))
