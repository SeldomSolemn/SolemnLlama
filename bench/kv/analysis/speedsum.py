#!/usr/bin/env python3
"""speedsum.py <speed.tsv> <label prefix>...: pooled numbers per configuration and workload from qbench rows.
A configuration is the label without its trailing -<round number>. Columns of speed.tsv: label, workload, request,
seed, tok/s, ms per pass, tokens per pass, draft acceptance, tokens, ms, drafted, accepted, prompt tokens, prompt
tok/s, GPU busy %, CPU %, major faults, VRAM left, other VRAM, finish, reasoning chars, content chars, tool calls,
other CPU %, disk MiB, minor faults, clock MHz, min clock, watts, time."""
import sys, collections, re
rows = collections.defaultdict(list)
for line in open(sys.argv[1]):
    p = line.rstrip('\n').split('\t')
    if len(p) < 20 or p[4] == 'FAILED': continue
    if not any(p[0].startswith(x) for x in sys.argv[2:]): continue
    cfg = re.sub(r'-\d+$', '', p[0])
    rows[(cfg, p[1])].append(p)
print(f'{"configuration":18s} {"workload":8s} {"n":>2s} {"tok/s":>7s} {"ms/pass":>8s} {"tok/pass":>8s} {"accept":>6s} {"prompt tok/s":>12s} {"per round tok/s"}')
for (cfg, wl), v in sorted(rows.items(), key=lambda kv: (kv[0][1], kv[0][0])):
    n = sum(int(p[8]) for p in v); ms = sum(float(p[9]) for p in v); dn = sum(int(p[10]) for p in v); da = sum(int(p[11]) for p in v)
    passes = sum(max(int(p[8]) - int(p[11]), 1) for p in v)
    pn = sum(int(p[12]) for p in v); pms = sum(int(p[12]) / max(float(p[13]), 1e-9) * 1000 for p in v)
    per = collections.defaultdict(lambda: [0, 0.0])
    for p in v: per[p[0]][0] += int(p[8]); per[p[0]][1] += float(p[9])
    print(f'{cfg:18s} {wl:8s} {len(v):2d} {n / ms * 1000:7.1f} {ms / passes:8.2f} {n / passes:8.2f} {da / max(dn, 1):6.2f} {pn / pms * 1000:12.0f} {" ".join(f"{a / b * 1000:.0f}" for a, b in per.values())}')
