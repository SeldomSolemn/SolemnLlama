#!/usr/bin/env python3
"""report.py <name>=<label regex> ...   pooled speed per workload for groups of rounds in results.tsv.

Example: report.py base='base_fin_r\\d' final='final_r\\d'
For each group and workload: tokens per second pooled over all requests (total tokens / total time), the same per
round, milliseconds per pass, tokens per pass, acceptance, prompt tokens per second and the mean GPU clock.
Rows marked INVALID or FAILED and the rounds listed in spoiled.txt are left out."""
import collections, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
groups = [a.split('=', 1) for a in sys.argv[1:]]
D = collections.defaultdict(lambda: collections.defaultdict(list)); order = []
spoiled = {l.split('\t')[0] for l in open(f'{HERE}/spoiled.txt') if l.strip() and not l.startswith('#')} if os.path.exists(f'{HERE}/spoiled.txt') else set()
for line in open(f'{HERE}/results.tsv'):
    c = line.rstrip('\n').split('\t')
    if len(c) < 20 or c[4] == 'FAILED' or 'INVALID' in line or ':first' in c[1] or c[0] in spoiled: continue
    for name, rx in groups:
        if re.fullmatch(rx, c[0]):
            n, ms = int(c[8]), float(c[9]); passes = ms / float(c[5])
            clk = float(c[26]) if len(c) >= 30 else 0.0
            D[c[1]][name].append(dict(label=c[0], n=n, ms=ms, passes=passes, dn=int(c[10]), da=int(c[11]), pn=int(c[12]), pps=float(c[13]), clk=clk))
            if c[1] not in order: order.append(c[1])
print(f"{'workload':8s} {'build':10s} {'tok/s':>6s} {'vs first':>8s}  {'per round':30s} {'ms/pass':>7s} {'tok/pass':>8s} {'accept':>6s} {'prompt tok/s':>12s} {'clock MHz':>9s}")
for w in order:
    first = None
    for name, _ in groups:
        x = D[w].get(name)
        if not x: continue
        S = lambda k: sum(r[k] for r in x)
        t = S('n') / S('ms') * 1000; first = first or t
        rounds = collections.OrderedDict()
        for r in x: rounds.setdefault(r['label'], []).append(r)
        per = ' '.join(f"{sum(r['n'] for r in v) / sum(r['ms'] for r in v) * 1000:.0f}" for v in rounds.values())
        pps = sum(r['pps'] * r['pn'] for r in x) / S('pn')
        clk = [r['clk'] for r in x if r['clk']]
        print(f"{w:8s} {name:10s} {t:6.1f} {100 * (t / first - 1):+7.1f}%  {per:30s} {S('ms') / S('passes'):7.2f} {S('n') / S('passes'):8.2f} {S('da') / max(S('dn'), 1):6.2f} {pps:12.0f} {sum(clk) / len(clk) if clk else 0:9.0f}")
