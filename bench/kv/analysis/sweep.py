#!/usr/bin/env python3
"""Runs the quantizer comparison over all layers of a dump and appends rows to a TSV.
   sweep.py <dump dir> <out.tsv> <experiment> [n_queries]
   columns: dump, layer, tensor (K or V), scheme, bits per value, relative MSE, attention output error, attention KL, top-1 flips, window, sinks"""
import sys, os, time, fcntl
import numpy as np
import kvsim

# CPU-heavy: each layer runs under the machine's GPU lock in shared mode, so that it never overlaps a timed run
_lock = open(f'/run/user/{os.getuid()}/solemnbox-gpu.lock', 'a')
def lock():   fcntl.flock(_lock, fcntl.LOCK_SH)
def unlock(): fcntl.flock(_lock, fcntl.LOCK_UN); time.sleep(3)

def schemes(exp):
    S = []
    if exp == 'grid':
        for rot in ('rotD',):
            S += [f'{rot}:f16', f'{rot}:q8_0', f'{rot}:q4_0']
            for bits in (2, 3, 4):
                for blk in (32, 64, 128, 256):
                    rules = (('absmax', 'none'), ('rms', 'none'), ('rms', 'ls'), ('rms', 'unb'), ('mse', 'ls')) if blk == 64 else (('rms', 'ls'),)
                    for rule, refit in rules:
                        S.append(f'{rot}:u{bits}b{blk}:{rule}:{refit}')
    elif exp == 'rot':
        for rot in ('rot0', 'rot64', 'rot128', 'rot256'):
            S.append(f'{rot}:q4_0')
            for bits in (2, 3, 4):
                for blk in (64, 128):
                    S.append(f'{rot}:u{bits}b{blk}:rms:ls')
    elif exp == 'kivi':
        for rot in ('rot0', 'rotD'):
            for bits in (2, 3, 4):
                S.append(f'{rot}:pc{bits}g128')
                S.append(f'{rot}:pc{bits}g32')
                S.append(f'{rot}:mm{bits}b32')
                S.append(f'{rot}:mm{bits}b64')
                S.append(f'{rot}:mm{bits}b256')
    elif exp == 'lloyd':
        for bits in (2, 3, 4):
            for blk in (64, 128):
                S.append(f'rotD:lm{bits}b{blk}')
                S.append(f'rotD:u{bits}b{blk}:rms:ls')
                S.append(f'rotD:u{bits}b{blk}:mse:ls')
    elif exp == 'cmul':
        for bits in (2, 3, 4):
            for c in (0.8, 0.9, 1.0, 1.1, 1.2, 1.35):
                S.append(f'rotD:u{bits}b64:rms:none:{c}')
                S.append(f'rotD:u{bits}b64:rms:ls:{c}')
    elif exp == 'rule':
        S.append('rotD:q4_0')
        for bits in (2, 3, 4):
            for rule in ('rms', 'mse', 'mse5', 'mse9', 'hyb', 'it1', 'it2', 'it4', 'ith2'):
                for refit in ('ls', 'unb'):
                    S.append(f'rotD:u{bits}b64:{rule}:{refit}')
    return S

def main():
    d, out, exp = sys.argv[1:4]
    nq = int(sys.argv[4]) if len(sys.argv) > 4 else 96
    name = os.path.basename(d.rstrip('/'))
    f = open(out, 'a')
    layers = [int(x) for x in os.environ['SWEEP_LAYERS'].split(',')] if os.environ.get('SWEEP_LAYERS') else kvsim.LAYERS
    for il in layers:
        if il != layers[0]:
            unlock()
        lock()
        t0 = time.time()
        ev = kvsim.LayerEval(d, il, nq)
        if exp == 'window':
            for kname, vname in (('rot256:u3b64:rms:ls', 'rot64:u2b64:rms:ls'), ('rot256:u2b64:rms:ls', 'rot64:u2b64:rms:ls'), ('rot256:q4_0', 'rot64:q4_0')):
                kq, _ = kvsim.apply_scheme(kname, ev.k); vq, _ = kvsim.apply_scheme(vname, ev.v)
                for window, sinks in ((0, 0), (0, 4), (16, 0), (64, 0), (128, 0), (512, 0), (2048, 0), (128, 4)):
                    for tensor, a, b, sname in (('K', kq, None, kname), ('V', None, vq, vname), ('KV', kq, vq, kname + '+' + vname)):
                        r = ev.eval(kq=a, vq=b, window=window, sinks=sinks)
                        f.write(f'{name}\t{il}\t{tensor}\t{sname}\t0\t0\t{r["out_err"]:.6g}\t{r["kl"]:.6g}\t{r["flip"]:.4f}\t{window}\t{sinks}\n')
            f.flush(); print(name, il, f'{time.time()-t0:.1f}s', flush=True)
            continue
        for s in schemes(exp):
            for tensor in ('K', 'V'):
                sn = s.replace('rotD', 'rot256' if tensor == 'K' else 'rot64')
                x = ev.k if tensor == 'K' else ev.v
                xq, bpv = kvsim.apply_scheme(sn, x)
                r = ev.eval(kq=xq) if tensor == 'K' else ev.eval(vq=xq)
                f.write(f'{name}\t{il}\t{tensor}\t{s}\t{bpv:.4f}\t{kvsim.rel_mse(x, xq):.6g}\t{r["out_err"]:.6g}\t{r["kl"]:.6g}\t{r["flip"]:.4f}\t0\t0\n')
        f.flush(); print(name, il, f'{time.time()-t0:.1f}s', flush=True)

main()
