#!/usr/bin/env python3
"""logitcmp.py <prefix a> <prefix b> <n_vocab> N,N,...   compare the logits two builds computed for the same tokens (vbench with VBENCH_DUMP)
Per batch width N: are the bytes identical, the largest and the mean absolute difference of a logit, how many of the N positions pick the
same top token, the smallest gap between first and second choice where they do not, and the largest KL divergence of the two distributions."""
import sys, numpy as np
a, b, nv = sys.argv[1], sys.argv[2], int(sys.argv[3])
def lsm(x):
    x = x - x.max(axis=1, keepdims=True); return x - np.log(np.exp(x).sum(axis=1, keepdims=True))
for N in sys.argv[4].split(','):
    A = np.fromfile(f'{a}.N{N}.bin', dtype=np.float32).reshape(-1, nv).astype(np.float64)
    Bm = np.fromfile(f'{b}.N{N}.bin', dtype=np.float32).reshape(-1, nv).astype(np.float64)
    same = np.array_equal(A, Bm); d = np.abs(A - Bm)
    la, lb = lsm(A), lsm(Bm); kl = (np.exp(la) * (la - lb)).sum(axis=1)
    ta, tb = A.argmax(axis=1), Bm.argmax(axis=1); agree = int((ta == tb).sum())
    gaps = [float(np.sort(la[i])[-1] - np.sort(la[i])[-2]) for i in range(len(ta)) if ta[i] != tb[i]]
    print(f'N={N:>2}  identical {str(same):5}  max |d| {d.max():.5f}  mean |d| {d.mean():.6f}  logit range {A.min():.1f}..{A.max():.1f}  '
          f'top token same {agree}/{len(ta)}' + (f' (gap where not: {min(gaps):.4f} nat)' if gaps else '') + f'  max KL {kl.max():.2e}')
