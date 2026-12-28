#!/usr/bin/env python3
"""treesim.py <dump.lat> [--beta B] [--widths 2,3,...] [--depth D]
Reads the lattices that LLAMA_DFLASH2_DUMP wrote (one record per drafting round of a server that ran
--spec-type draft-dflash2 alone) and replays other ways to spend the checking pass on them.

A record holds, for each drafted slot i = 1..n, the selector's top-k candidate tokens and the score of each
candidate given each candidate of the slot before (slot 1: given the anchor). The tokens the main model went on to
write are rebuilt from the records themselves: a round's accepted tokens are a prefix of its chain, and the token
after them is the anchor of the next round. So for every round the true continuation is known, and any set of
drafted nodes can be scored against it: a tree keeps as many tokens as its deepest node whose path equals the
continuation.

Policies, for a checking pass of W rows (the anchor and W - 1 drafted nodes):
  chain   the best successor at each step, as common_speculative_impl_draft_dflash2::draft walks it
  tree    best-first: p(child | parent) = softmax(beta * score); the open child with the largest product of p
          along its path is added until W - 1 nodes are placed (Ember's gl_df_tree_kernel, greedy branch)
Prints, per W: mean tokens kept per round for chain and tree, and the share of rounds that kept j tokens."""
import argparse, struct, sys
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument('dump'); ap.add_argument('--beta', type=float, default=None)
ap.add_argument('--widths', default='2,3,4,5,6,7,8,10,12,16'); ap.add_argument('--depth', type=int, default=0)
ap.add_argument('--tsv', default=''); ap.add_argument('--label', default=''); ap.add_argument('--reqs', default='')
ap.add_argument('--ms', default='')   # W:ms,W:ms,... time of a checking pass of W rows, and d:ms for the drafter's pass
a = ap.parse_args()

def read(path):
    b = open(path, 'rb').read(); o = 0; recs = []
    while o + 24 <= len(b):
        magic, pos0, id_last, nblk, k, seq = struct.unpack_from('<6i', b, o); o += 24
        assert magic == 0x4C324644, hex(magic)
        n = nblk - 1; w = k + k * k
        if o + 4 * n * w > len(b): break
        rows = np.frombuffer(b, dtype='<f4', count=n * w, offset=o).reshape(n, w); o += 4 * n * w
        cand = rows[:, :k].astype(np.int64)                 # [slot, k]
        score = rows[:, k:].reshape(n, k, k)                # [slot, predecessor, k]
        recs.append((pos0, id_last, cand, score))
    return recs

def chain(cand, score):
    out = []; pred = 0
    for i in range(cand.shape[0]):
        pred = int(np.argmax(score[i, pred])); out.append((pred, int(cand[i, pred])))
    return out

recs = read(a.dump)
# split into requests (the position goes back) and rebuild the written tokens
reqs = []; cur = []
for r in recs:   # a round continues a request when it starts 1 to n + 1 tokens after the round before it
    if cur and not (1 <= r[0] - cur[-1][0] <= cur[-1][2].shape[0] + 1): reqs.append(cur); cur = []
    cur.append(r)
if cur: reqs.append(cur)
n_reqs_all = len(reqs)
if a.reqs:   # --reqs 0-7: only these requests, counted from 0 in the order they ran
    lo, _, hi = a.reqs.partition('-'); reqs = reqs[int(lo):int(hi or lo) + 1]
rounds = []   # (cand, score, truth tokens after the anchor)
bad = 0
for rq in reqs:
    toks = {}
    for j, (pos0, id_last, cand, score) in enumerate(rq):
        toks[pos0] = id_last
        if j + 1 < len(rq):
            acc = rq[j + 1][0] - pos0 - 1; ch = chain(cand, score)
            if acc < 0 or acc > len(ch): bad += 1; continue
            for d in range(acc): toks[pos0 + 1 + d] = ch[d][1]
    for pos0, id_last, cand, score in rq:
        n = cand.shape[0]; truth = [toks.get(pos0 + 1 + d) for d in range(n)]
        if truth[0] is None: continue          # the last round of a request
        rounds.append((cand, score, truth))
n_slots = rounds[0][0].shape[0]; K = rounds[0][0].shape[1]
D = min(a.depth or n_slots, n_slots)
print(f'{a.dump}: {len(recs)} rounds in {n_reqs_all} requests ({len(reqs)} used), {len(rounds)} usable, {n_slots} slots, top-{K}' + (f', {bad} rounds did not fit the chain' if bad else ''))

def softmax(x, beta):
    z = beta * (x - x.max()); e = np.exp(z); return e / e.sum()

def tree(cand, score, W, beta, D):
    """best-first tree of W - 1 drafted nodes: list of (depth, slot candidate index, parent node index)"""
    nodes = [(0, 0, -1, 1.0)]                      # anchor: depth 0, predecessor index 0
    opened = {}                                    # node -> (probs, order, next rank)
    def open_node(m):
        d, j, _, npm = nodes[m]
        if d >= D: opened[m] = None; return
        p = softmax(score[d, j], beta); opened[m] = [p, np.argsort(-p, kind='stable'), 0]
    open_node(0)
    while len(nodes) < W:
        best = None
        for m, st in opened.items():
            if st is None or st[2] >= K: continue
            p, order, r = st; v = nodes[m][3] * p[order[r]]
            if best is None or v > best[0]: best = (v, m)
        if best is None: break
        v, m = best; p, order, r = opened[m]; opened[m][2] += 1
        nodes.append((nodes[m][0] + 1, int(order[r]), m, v)); open_node(len(nodes) - 1)
    return nodes

def kept(nodes, cand, truth):
    """tokens kept: the depth of the deepest node whose path equals the continuation"""
    ok = [True] + [False] * (len(nodes) - 1); best = 0
    for m in range(1, len(nodes)):
        d, j, par, _ = nodes[m]
        if ok[par] and truth[d - 1] is not None and int(cand[d - 1, j]) == truth[d - 1]: ok[m] = True; best = max(best, d)
    return best

def chain_nodes(cand, score, W, D):
    nodes = [(0, 0, -1, 1.0)]; pred = 0
    for i in range(min(W - 1, D)):
        pred = int(np.argmax(score[i, pred])); nodes.append((i + 1, pred, i, 1.0))
    return nodes

# how good are the selector's ranks: is the true token the rank-r candidate given the true predecessor
rank_hit = np.zeros((D, K + 1)); rank_n = np.zeros(D)
for cand, score, truth in rounds:
    pred = 0
    for d in range(D):
        if truth[d] is None: break
        order = np.argsort(-score[d, pred], kind='stable'); toks = cand[d, order]
        w = np.nonzero(toks == truth[d])[0]; rank_n[d] += 1
        if len(w) == 0: rank_hit[d, K] += 1; break
        rank_hit[d, w[0]] += 1; pred = int(order[w[0]])
print('true token at rank r of the slot, given the true path so far (rounds that reach the slot):')
for d in range(D):
    if rank_n[d] == 0: continue
    h = rank_hit[d] / rank_n[d]
    print(f'  slot {d + 1:2d} (n={int(rank_n[d]):5d}): r1 {h[0]:.3f}  r2 {h[1]:.3f}  r3 {h[2]:.3f}  r4 {h[3]:.3f}  r5-{K} {h[4:K].sum():.3f}  not in top-{K} {h[K]:.3f}')

widths = [int(x) for x in a.widths.split(',')]
betas = [a.beta] if a.beta else [0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 1.5, 2.0, 4.0]
# beta by the mean tokens kept at W = 8 on the even rounds; the figures below are from the odd rounds
def mean_kept(rs, W, beta, D): return float(np.mean([kept(tree(c, s, W, beta, D), c, t) for c, s, t in rs]))
fit = rounds[0::2]; test = rounds[1::2] if not a.beta else rounds
if len(betas) > 1:
    sc = [(mean_kept(fit, 8, b, D), b) for b in betas]; beta = max(sc)[1]
    print('beta fit on the even rounds, W=8: ' + '  '.join(f'{b:g}: {v:.3f}' for v, b in sc) + f'  -> beta {beta:g}')
else: beta = betas[0]
print(f'tokens kept per round (the token the main model adds itself is not counted), depth limit {D}, beta {beta:g}, {len(test)} rounds:')
ms = dict((k, float(v)) for k, v in (x.split(':') for x in a.ms.split(',') if x))
print('   W  chain   tree   gain' + ('  tok/s chain  tree' if ms else '') + ' | tree: share of rounds keeping 0,1,2,... tokens')
out = []
for W in widths:
    kc = [kept(chain_nodes(c, s, W, D), c, t) for c, s, t in test]
    kt = [kept(tree(c, s, W, beta, D), c, t) for c, s, t in test]
    mc, mt = float(np.mean(kc)), float(np.mean(kt)); hist = np.bincount(kt, minlength=min(W, D + 1)) / len(kt)
    sp = ''
    if ms and str(W) in ms: t = ms[str(W)] + ms.get('d', 0); sp = f'  {(1 + mc) / t * 1000:11.1f} {(1 + mt) / t * 1000:5.1f}'
    print(f'  {W:2d}  {mc:.3f}  {mt:.3f}  {mt - mc:+.3f}{sp} | ' + ' '.join(f'{h:.2f}' for h in hist[:9]))
    out.append((W, mc, mt))
if a.tsv:
    with open(a.tsv, 'a') as f:
        for W, mc, mt in out: f.write(f'{a.label}\t{n_slots}\t{D}\t{beta:g}\t{len(test)}\t{W}\t{mc:.4f}\t{mt:.4f}\n')
