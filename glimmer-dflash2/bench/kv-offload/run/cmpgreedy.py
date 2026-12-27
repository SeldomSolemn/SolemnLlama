#!/usr/bin/env python3
"""cmpgreedy.py <label a> <label b>...: compares the temperature 0 texts of two rounds (logs/<label>.greedy.json):
the code answer with a short context, the summary over the document, and the answer to each fact question."""
import json, os, sys
H = os.path.dirname(os.path.abspath(__file__))
la, lb = sys.argv[1:3]
A = json.load(open(f'{H}/logs/{la}.greedy.json')); B = json.load(open(f'{H}/logs/{lb}.greedy.json'))
def cmp(name, x, y):
    if x == y: return f'{name}: same ({len(x)} chars)'
    i = next((k for k in range(min(len(x), len(y))) if x[k] != y[k]), min(len(x), len(y)))
    return f'{name}: DIFFER from char {i} of {len(x)}/{len(y)}: ...{x[max(i - 30, 0):i + 30]!r} | ...{y[max(i - 30, 0):i + 30]!r}'
out = [cmp(k, A.get(k, ''), B.get(k, '')) for k in ('code', 'summary')]
fa, fb = A.get('facts', []), B.get('facts', [])
same = sum(1 for x, y in zip(fa, fb) if x == y)
out.append(f'facts: {same} of {max(len(fa), len(fb))} answers the same')
print(f'{la} vs {lb}: ' + ' | '.join(out))
