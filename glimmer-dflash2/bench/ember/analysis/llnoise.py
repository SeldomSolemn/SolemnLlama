#!/usr/bin/env python3
"""llnoise.py <ref> <run>...: over the steps where a run still has the reference's prefix, how far the gap between the
first and second choice (log-probability) moves between the two runs. A fault in the checking pass (a row that attends to
cells it must not see) moves it by much more than rounding does, and on every step, not only at near-ties."""
import json, sys, os
L = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'run', 'logs')
ld = lambda n: json.load(open(f'{L}/ll_{n}.json'))
ref = ld(sys.argv[1])
print(f"{'run':10s} {'steps':>6s} {'same top-2':>10s} {'median':>7s} {'p90':>7s} {'p99':>7s} {'max':>7s}   |gap change| over steps with the same two candidates; flips: first choice differs")
for name in sys.argv[2:]:
    run = ld(name); d = []; n = 0; flips = []
    for k in ref:
        if k not in run: continue
        sa, sb = ref[k]['steps'], run[k]['steps']
        for i in range(min(len(sa), len(sb))):
            a, b = sa[i][1], sb[i][1]
            if len(a) < 2 or len(b) < 2: continue
            n += 1
            if a[0][0] == b[0][0] and a[1][0] == b[1][0]:
                d.append(abs((a[0][1] - a[1][1]) - (b[0][1] - b[1][1])))
            if sa[i][0] != sb[i][0]:
                flips.append((k, i, round(a[0][1] - a[1][1], 4), round(b[0][1] - b[1][1], 4))); break
    d.sort(); q = lambda p: d[min(len(d) - 1, int(p * len(d)))]
    print(f"{name:10s} {n:6d} {len(d):10d} {q(.5):7.4f} {q(.9):7.4f} {q(.99):7.4f} {d[-1]:7.4f}   flips {flips}")
