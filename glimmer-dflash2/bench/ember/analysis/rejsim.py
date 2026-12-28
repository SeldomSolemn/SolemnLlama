#!/usr/bin/env python3
"""rejsim.py <dump.lat> <dump.smp> [--reqs 0-7] [--betas 0.3,0.5,0.7,1] [--draws 200]
How often would a drafted token be kept at a sampled position: by matching (the main model samples its token, the
draft is kept when it is that token) or by rejection sampling against the selector's distribution q?

Input: the lattices of LLAMA_DFLASH2_DUMP and the distributions of LLAMA_SAMPLER_DUMP from the same server run
(--spec-type draft-dflash2 alone, greedy drafts, sampled requests). The sampler file holds, for every token written,
the distribution p it was drawn from (after temperature, top-k, top-p and min-p). The two are aligned by token ids.

For a round and a slot d that the true path reaches (the true token of every slot before d is among the candidates),
p is the main model's distribution at that position and q = softmax(beta * score) over the slot's 16 candidates given
the true predecessor. Per slot, the mean over rounds of:
  match m     p(the m candidates with the largest q): m siblings in a tree checked by sample-and-match
  reject m    the chance that one of m children drawn from q without replacement is kept by multi-round rejection
              (Ember's sample_child: keep x with min(1, p(x) z / (mass q(x))), else p <- max(0, p - mass q / z)),
              estimated with --draws draws per position. m = 1 is exactly sum_x min(p(x), q(x)).
The token that is finally written is distributed as p in every case; only how often a drafted node is kept differs."""
import argparse, struct, sys
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument('lat'); ap.add_argument('smp'); ap.add_argument('--reqs', default='')
ap.add_argument('--betas', default='0.3,0.5,0.7,1.0'); ap.add_argument('--draws', type=int, default=200); ap.add_argument('--slots', type=int, default=5)
a = ap.parse_args()

def read_lat(path):
    b = open(path, 'rb').read(); o = 0; recs = []
    while o + 24 <= len(b):
        magic, pos0, id_last, nblk, k, seq = struct.unpack_from('<6i', b, o); o += 24
        assert magic == 0x4C324644
        n = nblk - 1; w = k + k * k
        if o + 4 * n * w > len(b): break
        rows = np.frombuffer(b, dtype='<f4', count=n * w, offset=o).reshape(n, w); o += 4 * n * w
        recs.append((pos0, id_last, rows[:, :k].astype(np.int64), rows[:, k:].reshape(n, k, k)))
    return recs
def read_smp(path):
    b = open(path, 'rb').read(); o = 0; recs = []
    while o + 12 <= len(b):
        magic, tok, n = struct.unpack_from('<3i', b, o); o += 12
        assert magic == 0x4C534D50
        if o + 8 * n > len(b): break
        d = np.frombuffer(b, dtype=[('id', '<i4'), ('p', '<f4')], count=n, offset=o); o += 8 * n
        recs.append((tok, d))
    return recs

lat = read_lat(a.lat); smp = read_smp(a.smp)
reqs = []; cur = []
for r in lat:
    if cur and not (1 <= r[0] - cur[-1][0] <= cur[-1][2].shape[0] + 1): reqs.append(cur); cur = []
    cur.append(r)
if cur: reqs.append(cur)
sel = range(len(reqs))
if a.reqs: lo, _, hi = a.reqs.partition('-'); sel = range(int(lo), int(hi or lo) + 1)

def chain(cand, score):
    out = []; pred = 0
    for i in range(cand.shape[0]): pred = int(np.argmax(score[i, pred])); out.append(int(cand[i, pred]))
    return out

# rebuild each request's tokens by position and find it in the sampler stream
ptr = 0; items = []   # (cand, score, [p dict per slot along the true path], truth)
for ri, rq in enumerate(reqs):
    toks = {}
    for j, (pos0, id_last, cand, score) in enumerate(rq):
        toks[pos0] = id_last
        if j + 1 < len(rq):
            acc = rq[j + 1][0] - pos0 - 1; ch = chain(cand, score)
            if 0 <= acc <= len(ch):
                for d in range(acc): toks[pos0 + 1 + d] = ch[d]
    P = rq[0][0]; seq = []
    while P + len(seq) in toks: seq.append(toks[P + len(seq)])
    key = seq[:12]; off = None
    for j in range(ptr, len(smp) - len(key)):
        if all(smp[j + i][0] == key[i] for i in range(len(key))): off = j; break
    if off is None: print(f'request {ri}: not found in the sampler file', file=sys.stderr); continue
    n_ok = 0
    while n_ok < len(seq) and off + n_ok < len(smp) and smp[off + n_ok][0] == seq[n_ok]: n_ok += 1
    ptr = off + n_ok
    if ri not in sel: continue
    for pos0, id_last, cand, score in rq:
        k0 = pos0 - P
        ps = []; truth = []
        for d in range(1, cand.shape[0] + 1):
            if k0 + d >= n_ok: break
            tok, dist = smp[off + k0 + d]; ps.append(dict(zip(dist['id'].tolist(), dist['p'].tolist()))); truth.append(tok)
        if ps: items.append((cand, score, ps, truth))
print(f'{a.lat}: {len(lat)} rounds, {len(reqs)} requests, {len(items)} rounds aligned with the sampler file')
n_cand = [len(ps[0]) for _, _, ps, _ in items]
print(f'tokens with p > 0 at slot 1: median {int(np.median(n_cand))}, mean {np.mean(n_cand):.1f}; p of the most likely token: mean {np.mean([max(ps[0].values()) for _, _, ps, _ in items]):.3f}')

rng = np.random.default_rng(7)
def reject_m(p, q, m, draws):
    """chance that one of m children drawn from q without replacement is kept (multi-round rejection)"""
    K = len(q); kept = 0
    for _ in range(draws):
        pr = p.copy(); qq = q.copy(); mass = 1.0; rest = 1.0   # rest: p mass outside the candidates stays untouched
        for _ in range(m):
            z = qq.sum()
            if z <= 0: break
            x = rng.choice(K, p=qq / z)
            # keep x with probability min(1, p(x) z / (mass q(x)))
            if rng.random() * mass * qq[x] < pr[x] * z: kept += 1; break
            pr = np.maximum(0.0, pr - mass * qq / z)
            mass = pr.sum() + p_out_cur[0]
            qq[x] = 0.0
            if mass <= 0: kept += 1; break
    return kept / draws
p_out_cur = [0.0]

betas = [float(x) for x in a.betas.split(',')]
S = min(a.slots, max(len(ps) for _, _, ps, _ in items))
for beta in betas:
    acc = {('match', m): np.zeros(S) for m in (1, 2, 3)}; acc.update({('reject', m): np.zeros(S) for m in (1, 2, 3)})
    cnt = np.zeros(S)
    for cand, score, ps, truth in items:
        pred = 0
        for d in range(min(S, len(ps))):
            s = score[d, pred]; z = beta * (s - s.max()); q = np.exp(z); q /= q.sum()
            p = np.array([ps[d].get(int(t), 0.0) for t in cand[d]], dtype=np.float64)
            # the same token can be a candidate once only; p outside the candidates is never proposed
            p_out_cur[0] = max(0.0, 1.0 - p.sum())
            order = np.argsort(-q, kind='stable'); cnt[d] += 1
            for m in (1, 2, 3): acc[('match', m)][d] += p[order[:m]].sum()
            acc[('reject', 1)][d] += np.minimum(p, q).sum()
            for m in (2, 3): acc[('reject', m)][d] += reject_m(p, q.astype(np.float64), m, a.draws)
            w = np.nonzero(cand[d] == truth[d])[0]
            if len(w) == 0: break
            pred = int(w[0])
    print(f'beta {beta:g}: chance that a drafted node of the slot is kept (rounds that reach the slot: ' + ' '.join(str(int(c)) for c in cnt) + ')')
    for kind in ('match', 'reject'):
        for m in (1, 2, 3):
            v = acc[(kind, m)] / np.maximum(cnt, 1)
            print(f'   {kind:6s} {m}: ' + '  '.join(f'{x:.3f}' for x in v))
