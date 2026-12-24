#!/usr/bin/env python3
"""statecmp.py <file 1> <file 2> <cells> <k type id> <k row> <v type id> <v row> <idx type id> <idx row>: per tensor section, the rows that differ"""
import struct, sys, numpy as np
f1, f2 = sys.argv[1:3]; N = int(sys.argv[3]); specs = [int(x) for x in sys.argv[4:]]
def secs(path):
    d = np.fromfile(path, dtype=np.uint8); b = d.tobytes(); out = {}
    for name, tid, row in (('K', specs[0], specs[1]), ('V', specs[2], specs[3]), ('I', specs[4], specs[5])):
        pat = struct.pack('<iQ', tid, row); offs = []; i = b.find(pat)
        while i >= 0: offs.append(i); i = b.find(pat, i + 1)
        out[name] = (row, offs)
    return d, out
d1, s1 = secs(f1); d2, s2 = secs(f2)
for name in 'KVI':
    row, o1 = s1[name]; _, o2 = s2[name]
    print(name, 'row', row, 'sections', len(o1), len(o2))
    for li, (a, b) in enumerate(zip(o1, o2)):
        x = d1[a + 12: a + 12 + N * row].reshape(N, row); y = d2[b + 12: b + 12 + N * row].reshape(N, row)
        if x.shape != y.shape: print('  shape mismatch', li); continue
        diff = np.where((x != y).any(axis=1))[0]
        if len(diff):
            half = row // 2
            first = int((x[diff, :half] != y[diff, :half]).any(axis=1).sum()); second = int((x[diff, half:] != y[diff, half:]).any(axis=1).sum())
            print(f'  section {li}: {len(diff)} of {N} rows differ (first half of the row: {first}, second half: {second}); rows {diff[:12].tolist()} ... {diff[-4:].tolist()}; bytes differing {int((x != y).sum())}')
