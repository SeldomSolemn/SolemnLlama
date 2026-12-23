#!/usr/bin/env python3
"""qdist.py <label> [samples per arm, default 500]   does backend sampling draw from the same distribution as host sampling?

Against the test server on port 8097 (started with the launcher's sampler settings). For each prompt it draws
continuations of 6 tokens with many seeds in three arms: host sampling (seeds 1..N), host sampling again (seeds
N+1..2N, the control: two samples of one distribution), and backend sampling (seeds 1..N, request field
"backend_sampling"). It compares the token histograms at position 1 (no draft involved) and at position 6 (after
speculative rounds) of each arm with the first: total variation distance and a chi-square statistic over the tokens
with at least 5 expected draws. Backend sampling passes when its distances are of the size of the control's.
Saves logs/dist_<label>.json."""
import collections, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); PORT = int(os.environ.get('QPORT', 8097))
label = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 500
PROMPTS = {
    'names':  'A list of forty common English first names, one per line, in no particular order:\n1. ',
    'story':  'Write the opening sentence of a short story.\n\nOpening sentence: The',
    'code':   '# Python helper functions for working with lists\n\ndef ',
}

def gen(prompt, seed, backend):
    body = dict(prompt=prompt, n_predict=6, seed=seed, cache_prompt=True, backend_sampling=backend, return_tokens=True)
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}/completion', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    r = json.load(urllib.request.urlopen(req, timeout=300))
    return r['tokens']

def dist(a, b):
    """total variation distance; chi-square of two samples and its degrees of freedom (cells with >= 5 expected, rest pooled)"""
    ca, cb = collections.Counter(a), collections.Counter(b); na, nb = len(a), len(b)
    tv = 0.5 * sum(abs(ca[k] / na - cb[k] / nb) for k in set(ca) | set(cb))
    cells = []; ra = rb = 0
    for k in set(ca) | set(cb):
        if (ca[k] + cb[k]) / 2 >= 5: cells.append((ca[k], cb[k]))
        else: ra += ca[k]; rb += cb[k]
    if ra + rb >= 10: cells.append((ra, rb))
    chi = sum((x * nb - y * na) ** 2 / ((x + y) * na * nb) for x, y in cells)
    return tv, chi, max(len(cells) - 1, 1)

res = {}
for name, prompt in PROMPTS.items():
    arms = {'host': [gen(prompt, s, False) for s in range(1, N + 1)],
            'host2': [gen(prompt, s, False) for s in range(N + 1, 2 * N + 1)],
            'backend': [gen(prompt, s, True) for s in range(1, N + 1)]}
    res[name] = arms
    same = sum(x == y for x, y in zip(arms['host'], arms['backend']))
    print(f"{label} {name}: {N} draws per arm; backend gives the host's 6 tokens for the same seed in {same}")
    for pos in (0, 5):
        col = {k: [t[pos] for t in v if len(t) > pos] for k, v in arms.items()}
        for other in ('host2', 'backend'):
            tv, chi, df = dist(col['host'], col[other])
            print(f"{label} {name}: position {pos + 1}  host vs {other:7s}  distinct tokens {len(set(col['host']))}/{len(set(col[other]))}  "
                  f"total variation {tv:.3f}  chi-square {chi:.1f} on {df} df (ratio {chi / df:.2f})")
json.dump(res, open(f'{HERE}/logs/dist_{label}.json', 'w'))
