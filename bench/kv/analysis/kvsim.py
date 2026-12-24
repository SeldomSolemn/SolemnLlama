#!/usr/bin/env python3
"""Offline comparison of K/V cache quantizers on tensors dumped by llama-kv-dump.

For every attention layer the script loads the queries, keys and values that enter attention, applies a quantizer to
K and/or V, recomputes the sparse attention of sampled query tokens (the model's own selection: the top 512 pools of
4 cells by indexer score plus the tail) and reports the error of the attention output against unquantized K/V.

    kvsim.py <dump dir> <experiment> [--layers 3,7,...] [--queries N]
"""
import sys, os, math, argparse, itertools, json
import numpy as np

HK = 256          # head dim
NKV = 2           # kv heads
NQ = 16           # query heads
KPOOL = 4
TOP_POOLS = 512
LAYERS = [3, 7, 11, 15, 19, 23, 27, 31, 35, 39]
SCALE = 1.0 / math.sqrt(HK)

# ---------------------------------------------------------------- data

def load_layer(d, il):
    k = np.fromfile(f'{d}/Kcur-{il}.f16', dtype=np.float16).reshape(-1, 2, 256, NKV, HK)[:, 1].reshape(-1, NKV, HK)
    v = np.fromfile(f'{d}/Vcur-{il}.f16', dtype=np.float16).reshape(-1, 2, 256, NKV, HK)[:, 1].reshape(-1, NKV, HK)
    q = np.memmap(f'{d}/Qcur-{il}.f16', dtype=np.float16, mode='r').reshape(-1, NQ, HK)
    iq = np.memmap(f'{d}/indexer_q-{il}.f16', dtype=np.float16, mode='r').reshape(-1, 4, 128)
    ik = np.fromfile(f'{d}/indexer_k-{il}.f16', dtype=np.float16).reshape(-1, 128).astype(np.float32)
    return q, k.astype(np.float32), v.astype(np.float32), iq, ik

# ---------------------------------------------------------------- rotation

_H = {}
def hadamard(n):
    if n not in _H:
        h = np.array([[1.0]], dtype=np.float64)
        while h.shape[0] < n:
            h = np.block([[h, h], [h, -h]])
        _H[n] = (h / math.sqrt(n)).astype(np.float32)
    return _H[n]

def rotate(x, n):
    """orthonormal Walsh-Hadamard over blocks of n along the last axis (its own inverse)"""
    if not n:
        return x
    s = x.shape
    return (x.reshape(-1, n) @ hadamard(n)).reshape(s)

# ---------------------------------------------------------------- quantizers
# every quantizer maps an array [..., D] to its dequantized values, working on blocks of `blk` along the last axis

def _blocks(x, blk):
    return x.reshape(-1, blk)

def q4_0(x):
    """ggml q4_0: blocks of 32, d = (value of largest magnitude)/-8, codes 0..15"""
    b = _blocks(x, 32)
    i = np.abs(b).argmax(axis=1)
    vmax = b[np.arange(b.shape[0]), i]
    d = vmax / -8.0
    d = d.astype(np.float16).astype(np.float32)
    idv = np.where(d != 0, 1.0 / np.where(d != 0, d, 1), 0.0)
    c = np.minimum(15, np.floor(b * idv[:, None] + 8.5)).clip(0, 15)
    return ((c - 8.0) * d[:, None]).reshape(x.shape)

def q8_0(x):
    b = _blocks(x, 32)
    d = (np.abs(b).max(axis=1) / 127.0).astype(np.float16).astype(np.float32)
    idv = np.where(d != 0, 1.0 / np.where(d != 0, d, 1), 0.0)
    c = np.round(b * idv[:, None])
    return (c * d[:, None]).reshape(x.shape)

# optimal step of a uniform mid-rise quantizer for a unit Gaussian, in units of sigma
GAUSS_STEP = {1: 1.5958, 2: 0.9957, 3: 0.5860, 4: 0.3352, 5: 0.1881}

def _codes(b, d, L):
    idv = np.where(d > 0, 1.0 / np.where(d > 0, d, 1), 0.0)
    return np.clip(np.floor(b * idv[:, None]) + L / 2, 0, L - 1) - (L - 1) / 2   # level values in units of d

def uniform(x, bits, blk, rule='rms', refit=None, cmul=1.0):
    """symmetric mid-rise uniform quantizer, one f16 step per block.
       rule: 'absmax' top level centre at the largest magnitude, 'rms' step = GAUSS_STEP*rms,
             'mse' best of a grid of steps around the rms rule
       refit: None, 'ls' (least squares step for the chosen codes), 'unb' (step that keeps <x, xq> = <x, x>)"""
    L = 1 << bits
    b = _blocks(x, blk)
    rms = np.sqrt((b * b).mean(axis=1))
    if rule == 'absmax':
        d = np.abs(b).max(axis=1) / (L / 2 - 0.5)
    elif rule == 'rms':
        d = GAUSS_STEP[bits] * cmul * rms
    elif rule == 'mse':
        best = None
        for c in np.linspace(0.6, 1.5, 13):
            dc = GAUSS_STEP[bits] * c * rms
            lv = _codes(b, dc, L)
            # least squares step for these codes
            num = (b * lv).sum(axis=1); den = (lv * lv).sum(axis=1)
            dls = np.where(den > 0, num / np.where(den > 0, den, 1), 0)
            err = ((b - lv * dls[:, None]) ** 2).sum(axis=1)
            if best is None:
                best = (err, dc)
            else:
                m = err < best[0]
                best = (np.where(m, err, best[0]), np.where(m, dc, best[1]))
        d = best[1]
    elif rule == 'hyb':
        # the Gaussian step, but never a range wider than the block's own largest magnitude
        d = np.minimum(GAUSS_STEP[bits] * cmul * rms, np.abs(b).max(axis=1) / (L / 2))
    elif rule.startswith('mse') and rule[3:].isdigit():
        # best of n candidates spread over +-15% of the Gaussian step
        best = None
        for c in np.linspace(0.85, 1.15, int(rule[3:])):
            dc = GAUSS_STEP[bits] * c * rms
            lv = _codes(b, dc, L)
            num = (b * lv).sum(axis=1); den = (lv * lv).sum(axis=1)
            err = (b * b).sum(axis=1) - num * num / np.where(den > 0, den, 1)
            if best is None:
                best = (err, dc)
            else:
                m = err < best[0]
                best = (np.where(m, err, best[0]), np.where(m, dc, best[1]))
        d = best[1]
    elif rule.startswith('it'):
        # start from the Gaussian step (or the hybrid one), then alternate: codes for the step, least squares step for the codes
        d = GAUSS_STEP[bits] * cmul * rms
        if rule.startswith('ith'):
            d = np.minimum(d, np.abs(b).max(axis=1) / (L / 2))
        for _ in range(int(rule.lstrip('ith'))):
            lv = _codes(b, d, L)
            num = (b * lv).sum(axis=1); den = (lv * lv).sum(axis=1)
            d = np.where(den > 0, num / np.where(den > 0, den, 1), 0)
    else:
        raise ValueError(rule)
    lv = _codes(b, d, L)
    if refit == 'ls':
        num = (b * lv).sum(axis=1); den = (lv * lv).sum(axis=1)
        d = np.where(den > 0, num / np.where(den > 0, den, 1), 0)
    elif refit == 'unb':
        num = (b * b).sum(axis=1); den = (b * lv).sum(axis=1)
        d = np.where(den > 0, num / np.where(den > 0, den, 1), 0)
    d = d.astype(np.float16).astype(np.float32)
    return (lv * d[:, None]).reshape(x.shape)

_LM = {}
def lloyd_max_levels(bits):
    """Lloyd-Max reconstruction levels and thresholds for a unit Gaussian"""
    if bits not in _LM:
        L = 1 << bits
        g = np.random.default_rng(0).standard_normal(4_000_000).astype(np.float64)
        g.sort()
        lv = np.quantile(g, (np.arange(L) + 0.5) / L)
        for _ in range(200):
            th = (lv[1:] + lv[:-1]) / 2
            idx = np.searchsorted(th, g)
            lv = np.array([g[idx == i].mean() for i in range(L)])
        lv = (lv - lv[::-1]) / 2     # symmetrize
        _LM[bits] = (lv.astype(np.float32), ((lv[1:] + lv[:-1]) / 2).astype(np.float32))
    return _LM[bits]

def lloyd(x, bits, blk, refit='ls'):
    """non-uniform levels (Lloyd-Max for a Gaussian), scaled by the block rms, least squares gain"""
    lv, th = lloyd_max_levels(bits)
    b = _blocks(x, blk)
    rms = np.sqrt((b * b).mean(axis=1))
    ir = np.where(rms > 0, 1.0 / np.where(rms > 0, rms, 1), 0.0)
    val = lv[np.searchsorted(th, b * ir[:, None])]
    if refit == 'ls':
        num = (b * val).sum(axis=1); den = (val * val).sum(axis=1)
        d = np.where(den > 0, num / np.where(den > 0, den, 1), 0)
    else:
        d = rms
    d = d.astype(np.float16).astype(np.float32)
    return (val * d[:, None]).reshape(x.shape)

def per_channel(x, bits, group):
    """KIVI style: x is [T, C]; per channel min/max over groups of `group` tokens, asymmetric uniform"""
    T, C = x.shape
    out = np.empty_like(x)
    L = (1 << bits) - 1
    for s in range(0, T, group):
        g = x[s:s + group]
        lo = g.min(axis=0); hi = g.max(axis=0)
        d = (hi - lo) / L
        idv = np.where(d > 0, 1.0 / np.where(d > 0, d, 1), 0.0)
        out[s:s + group] = np.round((g - lo) * idv) * d + lo
    return out

def per_token_minmax(x, bits, blk):
    """KIVI style per-token: asymmetric min/max per block (as q4_1 does)"""
    L = (1 << bits) - 1
    b = _blocks(x, blk)
    lo = b.min(axis=1); hi = b.max(axis=1)
    d = (hi - lo) / L
    idv = np.where(d > 0, 1.0 / np.where(d > 0, d, 1), 0.0)
    return (np.round((b - lo[:, None]) * idv[:, None]) * d[:, None] + lo[:, None]).reshape(x.shape)

# a scheme is (name, bits per value, rotation size, function on the rotated [T, NKV, HK] array)
def scheme(name):
    """parse names like  rot256:u3b64:rms:ls   rot64:q4_0   rot0:pc2g128   rot256:lm3b64   rot64:mm2b32"""
    parts = name.split(':')
    rot = int(parts[0][3:])
    kind = parts[1]
    if kind == 'f16':
        return rot, 16.0, lambda x: x.astype(np.float16).astype(np.float32)
    if kind == 'q4_0':
        return rot, 4.5, q4_0
    if kind == 'q8_0':
        return rot, 8.5, q8_0
    if kind.startswith('u'):
        bits, blk = kind[1:].split('b'); bits = int(bits); blk = int(blk)
        rule = parts[2] if len(parts) > 2 else 'rms'
        refit = parts[3] if len(parts) > 3 and parts[3] != 'none' else None
        cmul = float(parts[4]) if len(parts) > 4 else 1.0
        return rot, bits + 16.0 / blk, lambda x: uniform(x, bits, blk, rule, refit, cmul)
    if kind.startswith('lm'):
        bits, blk = kind[2:].split('b'); bits = int(bits); blk = int(blk)
        return rot, bits + 16.0 / blk, lambda x: lloyd(x, bits, blk)
    if kind.startswith('mm'):
        bits, blk = kind[2:].split('b'); bits = int(bits); blk = int(blk)
        return rot, bits + 32.0 / blk, lambda x: per_token_minmax(x, bits, blk)
    if kind.startswith('pc'):
        bits, group = kind[2:].split('g'); bits = int(bits); group = int(group)
        return rot, bits + 32.0 / group, lambda x: per_channel(x.reshape(x.shape[0], -1), bits, group).reshape(x.shape)
    raise ValueError(name)

def apply_scheme(name, x):
    """returns the dequantized tensor in the original (unrotated) basis and the bits per value"""
    rot, bpv, fn = scheme(name)
    xr = rotate(x, rot)
    return rotate(fn(xr), rot), bpv

# ---------------------------------------------------------------- attention

def select_cells(t, iq_t, ik):
    """cells query token t attends to: the top pools by indexer score among the complete pools before it, and the tail"""
    n_vis = t // KPOOL
    tail = np.arange(n_vis * KPOOL, t + 1)
    if n_vis <= TOP_POOLS:
        return np.arange(0, t + 1), None
    s = np.maximum(ik[:n_vis] @ iq_t.T, 0.0).sum(axis=1)      # the common 1/sqrt(d) factor does not change the order
    top = np.argpartition(-s, TOP_POOLS - 1)[:TOP_POOLS]
    cells = (top[:, None] * KPOOL + np.arange(KPOOL)[None, :]).reshape(-1)
    return np.concatenate([np.sort(cells), tail]), s

def attend(qt, K, V):
    """qt [NQ, HK], K/V [n, NKV, HK] -> output [NQ, HK], probabilities [NQ, n]"""
    out = np.empty((NQ, HK), dtype=np.float32)
    probs = np.empty((NQ, K.shape[0]), dtype=np.float32)
    r = NQ // NKV
    for g in range(NKV):
        lg = (qt[g * r:(g + 1) * r] @ K[:, g].T) * SCALE
        lg -= lg.max(axis=1, keepdims=True)
        p = np.exp(lg); p /= p.sum(axis=1, keepdims=True)
        probs[g * r:(g + 1) * r] = p
        out[g * r:(g + 1) * r] = p @ V[:, g]
    return out, probs

def sample_queries(T, n, lo=2560, seed=1):
    rng = np.random.default_rng(seed)
    return np.sort(rng.choice(np.arange(lo, T), size=n, replace=False))

class LayerEval:
    def __init__(self, d, il, n_queries, lo=2560):
        self.il = il
        self.q, self.k, self.v, self.iq, self.ik = load_layer(d, il)
        self.T = self.k.shape[0]
        self.ts = sample_queries(self.T, n_queries, lo)
        self.sel = []
        self.ref = []
        for t in self.ts:
            cells, _ = select_cells(int(t), self.iq[t].astype(np.float32), self.ik)
            qt = self.q[t].astype(np.float32)
            o, p = attend(qt, self.k[cells], self.v[cells])
            self.sel.append(cells); self.ref.append((qt, o, p))
        self.ref_energy = sum(float((o * o).sum()) for _, o, _ in self.ref)

    def eval(self, kq=None, vq=None, window=0, sinks=0):
        """attention output error with quantized K and/or V. window: the newest `window` cells before a query stay exact.
           sinks: the first `sinks` cells stay exact."""
        err = 0.0; kl = 0.0; flips = 0; n = 0
        for t, cells, (qt, o, p) in zip(self.ts, self.sel, self.ref):
            K = self.k[cells] if kq is None else kq[cells]
            V = self.v[cells] if vq is None else vq[cells]
            if window or sinks:
                exact = (cells > t - window) if window else np.zeros(len(cells), bool)
                if sinks:
                    exact |= cells < sinks
                if exact.any():
                    K = K.copy(); V = V.copy()
                    K[exact] = self.k[cells[exact]]; V[exact] = self.v[cells[exact]]
            o2, p2 = attend(qt, K, V)
            err += float(((o2 - o) ** 2).sum())
            if kq is not None:
                kl += float((p * (np.log(p + 1e-30) - np.log(p2 + 1e-30))).sum())
                flips += int((p.argmax(axis=1) != p2.argmax(axis=1)).sum())
            n += NQ
        return {'out_err': err / self.ref_energy, 'kl': kl / n, 'flip': flips / n}

def rel_mse(x, xq):
    return float(((x - xq) ** 2).sum() / (x * x).sum())
