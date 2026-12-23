#!/usr/bin/env python3
"""perfsum.py <log> : group the Vulkan perf logger blocks of a server log by graph kind and print the median block of each kind."""
import sys, re, statistics, collections
L = open(sys.argv[1], errors='replace').read().split('\n')
blocks = []; cur = None
for l in L:
    if 'Vulkan Timings:' in l: cur = []; continue
    if cur is not None:
        if l.startswith('Total time:'): blocks.append((float(l.split()[2]), cur)); cur = None
        elif l.strip(): cur.append(l)
def kind(ls):
    t = ' '.join(ls)
    n = re.search(r'RMS_NORM\(6656,(\d+),1,1\)', t)
    n = n.group(1) if n else '?'
    if 'TOP_K' in t or 'ARGSORT' in t: return f'drafter n={n}'
    if 'q6_K m=202048' in t: return f'target n={n}'
    return f'inject/other n={n}'
groups = collections.defaultdict(list)
for t, ls in blocks: groups[kind(ls)].append((t, ls))
for k, v in sorted(groups.items(), key=lambda kv: -sum(x[0] for x in kv[1])):
    ts = sorted(x[0] for x in v); med = ts[len(ts)//2]
    print(f'##### {k}: {len(v)} graphs, median {med/1000:.2f} ms, total {sum(ts)/1000:.0f} ms')
    if len(sys.argv) > 2 and sys.argv[2] in k:
        t, ls = min(v, key=lambda x: abs(x[0]-med))
        rows = []
        for l in ls:
            m = re.search(r'=\s*([\d.]+) us', l)
            rows.append((float(m.group(1)) if m else 0, l.strip()))
        for us, l in sorted(rows, reverse=True)[:int(sys.argv[3]) if len(sys.argv) > 3 else 18]: print(f'   {l[:175]}')
