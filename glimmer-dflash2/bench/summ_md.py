#!/usr/bin/env python3
"""summ_md.py   markdown before/after tables from the F<rep>-{base,new}-{64k,128k}-{chat,work} rows of results.tsv"""
import csv, collections
rows = [r for r in csv.reader(open('results.tsv'), delimiter='\t') if r and r[0].startswith('F') and r[0][1].isdigit() and r[0].count('-') == 3]
d = collections.defaultdict(lambda: collections.defaultdict(list))
for r in rows:
    rep, build, ctx, part = r[0][1:].split('-')
    d[(ctx, r[2])][build].append(dict(rep=int(rep), tps=float(r[3]), msp=float(r[5]), tpp=float(r[6]), pn=int(r[10]), pps=float(r[11]), peak=int(r[14]), left=int(r[15])))
m = lambda v: sum(v) / len(v)
def rng(v, f='%.1f'): return f % v[0] if max(v) - min(v) < 0.05 else (f + '-' + f) % (min(v), max(v))
NAMES = dict(chat1='Chat 1 (heat pump)', chat2='Chat 2 (weekend plan)', chat3='Chat 3 (ferry puzzle)', chat4='Chat 4 (follow-up turn)', code1='Code 1 (write a class)',
             code2='Code 2 (explain 6.4K tokens of C++)', edit1='Edit 1 (file given back, 1.8K tokens)', edit2='Edit 2 (file given back, 2.7K tokens)',
             deep58='Long context (57K tokens read)', deep110='Long context (102K tokens read)')
for ctx in ('64k', '128k'):
    print(f'\n| {ctx.upper()} context | Before, tok/s | After, tok/s | Change | ms per pass | Tokens per pass |\n|---|---|---|---|---|---|')
    groups = collections.defaultdict(lambda: dict(base=[], new=[]))
    for w in NAMES:
        b = d.get((ctx, w))
        if not b: continue
        B, N = b['base'], b['new']
        bt, nt = [x['tps'] for x in B], [x['tps'] for x in N]
        groups[w[:4]]['base'] += bt; groups[w[:4]]['new'] += nt
        print(f"| {NAMES[w]} | {m(bt):.1f} ({rng(bt)}) | {m(nt):.1f} ({rng(nt)}) | {100 * (m(nt) / m(bt) - 1):+.0f}% | {m([x['msp'] for x in B]):.1f} -> {m([x['msp'] for x in N]):.1f} | {m([x['tpp'] for x in B]):.2f} -> {m([x['tpp'] for x in N]):.2f} |")
    print()
    for g, name in (('chat', 'chat (4 prompts, temperature 1.0)'), ('code', 'code (2 prompts, temperature 0)'), ('edit', 'edits (2 prompts, temperature 0)'), ('deep', 'long context')):
        if groups[g]['base']: print(f"- {ctx} {name}: {m(groups[g]['base']):.1f} -> {m(groups[g]['new']):.1f} tok/s ({100 * (m(groups[g]['new']) / m(groups[g]['base']) - 1):+.0f}%)")
    for w in ('code2', 'edit2', 'deep58', 'deep110'):
        b = d.get((ctx, w))
        if b: print(f"- {ctx} prompt reading, {b['base'][0]['pn']:,} tokens: {m([x['pps'] for x in b['base']]):.0f} -> {m([x['pps'] for x in b['new']]):.0f} tok/s")
    for build in ('base', 'new'):
        pk = [x['peak'] for (c, w), b in d.items() if c == ctx for x in b.get(build, [])]; lf = [x['left'] for (c, w), b in d.items() if c == ctx for x in b.get(build, [])]
        if pk: print(f'- {ctx} {build}: highest VRAM in use on the card {max(pk):,} MiB, least left {min(lf):,} MiB')
print('\nrepetitions per cell:', sorted(set(len(b[k]) for b in d.values() for k in b)))
