#!/usr/bin/env python3
"""Compares llama-kv-eval files of one set against a reference run.
   kvcmp.py <eval/set dir> <reference name> [names...]      (default: every other .kve in the directory)
   ppl      perplexity over the scored tokens
   dNLL     mean difference of the negative log-likelihood of the true token (test - reference), +- its standard error
   KL       KL(reference || test) over the reference's top-K tokens plus one tail term, mean and 99th percentile
   top1     share of positions where both runs pick the same most likely token
   flipHC   share of positions where the reference is confident (p >= 0.9) and the test picks another token"""
import sys, os, glob
import numpy as np

def load(path):
    h = np.fromfile(path, dtype=np.int32, count=5)
    assert h[0] == 0x3145564b, path
    n_chunks, n_score, K, n_ctx = (int(x) for x in h[1:])
    rec = np.dtype([('true_id', '<i4'), ('lp_true', '<f4'), ('top1', '<i4'), ('top', [('id', '<i4'), ('lp', '<f4')], (K,))])
    d = np.fromfile(path, dtype=rec, offset=20)
    return d, (n_chunks, n_score, K, n_ctx)

def main():
    d = sys.argv[1].rstrip('/'); refn = sys.argv[2]
    names = sys.argv[3:] or sorted(os.path.basename(p)[:-4] for p in glob.glob(f'{d}/*.kve') if os.path.basename(p)[:-4] != refn)
    ref, meta = load(f'{d}/{refn}.kve')
    n = len(ref)
    print(f'# {d}: reference {refn}, {meta[0]} chunk(s) of {meta[3]}, {n} scored tokens, ppl {np.exp(-ref["lp_true"].astype(np.float64).mean()):.4f}')
    print(f'{"run":<16} {"ppl":>8} {"dNLL":>9} {"+-":>7} {"KL mean":>9} {"KL p99":>8} {"top1":>7} {"flipHC":>8}')
    p_ref = np.exp(ref['top']['lp'].astype(np.float64))
    tail_ref = np.clip(1.0 - p_ref.sum(axis=1), 1e-12, 1.0)
    conf = np.exp(ref['top']['lp'][:, 0].astype(np.float64)) >= 0.9
    for name in names:
        t, m2 = load(f'{d}/{name}.kve')
        if len(t) != n or not np.array_equal(t['top']['id'], ref['top']['id']):
            # a run that was not given the reference: only the true-token numbers are comparable
            m = min(len(t), n)
            dn = -(t['lp_true'][:m].astype(np.float64) - ref['lp_true'][:m].astype(np.float64))
            print(f'{name:<16} {np.exp(-t["lp_true"].astype(np.float64).mean()):8.4f} {dn.mean():9.5f} {dn.std() / np.sqrt(m):7.5f} {"-":>9} {"-":>8} {(t["top1"][:m] == ref["top1"][:m]).mean():7.4f}')
            continue
        dn = -(t['lp_true'].astype(np.float64) - ref['lp_true'].astype(np.float64))
        p_t = np.exp(t['top']['lp'].astype(np.float64))
        tail_t = np.clip(1.0 - p_t.sum(axis=1), 1e-12, 1.0)
        kl = (p_ref * (ref['top']['lp'].astype(np.float64) - t['top']['lp'].astype(np.float64))).sum(axis=1) + tail_ref * (np.log(tail_ref) - np.log(tail_t))
        same = t['top1'] == ref['top1']
        print(f'{name:<16} {np.exp(-t["lp_true"].astype(np.float64).mean()):8.4f} {dn.mean():9.5f} {dn.std() / np.sqrt(n):7.5f} {kl.mean():9.5f} {np.percentile(kl, 99):8.4f} {same.mean():7.4f} {(conf & ~same).sum() / max(conf.sum(), 1):8.5f}')
main()
