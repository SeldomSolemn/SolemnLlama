#!/usr/bin/env python3
"""summarize.py <results.tsv> [K|V|KV]: mean over layers and dumps per scheme"""
import sys, collections, math
rows = collections.defaultdict(list)
for line in open(sys.argv[1]):
    d, il, tensor, s, bpv, mse, oerr, kl, flip, window, sinks = line.rstrip('\n').split('\t')
    rows[(tensor, s, window, sinks)].append((d, int(il), float(bpv), float(mse), float(oerr), float(kl), float(flip)))
want = sys.argv[2] if len(sys.argv) > 2 else None
print(f'{"tensor":3s} {"scheme":34s} {"win":>5s} {"snk":>3s} {"bpv":>6s} {"n":>3s} {"relMSE":>8s} {"out_err":>9s} {"max":>9s} {"attKL":>8s} {"flip":>6s}')
for (tensor, s, window, sinks), v in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[1][0][2], kv[0][1], int(kv[0][2]), int(kv[0][3]))):
    if want and tensor != want:
        continue
    n = len(v)
    print(f'{tensor:3s} {s:34s} {window:>5s} {sinks:>3s} {v[0][2]:6.3f} {n:3d} {sum(x[3] for x in v)/n:8.5f} {sum(x[4] for x in v)/n:9.6f} {max(x[4] for x in v):9.6f} {sum(x[5] for x in v)/n:8.5f} {sum(x[6] for x in v)/n:6.3f}')
