#!/usr/bin/env python3
"""needle.py <label> <target prompt tokens> [--port N] [--needles 24] [--seed 1] [--out file]
Retrieval test on a running llama-server. A long document (data/prose.txt) gets <needles> one-line facts inserted at
evenly spread depths, each "the access code of the <colour> <animal> depot is <6 digits>". The colours and animals
repeat across needles, so a question can only be answered from its own line. Each needle is then asked for in its
own request with the document as the shared prefix (thinking off, temperature 0), and the reply must contain the
code. Appends one row per question to the output file and prints the score.
Columns: label, target tokens, prompt tokens, needle index, depth (0..1), hit (1/0), expected, reply, prompt tokens
evaluated, prompt ms, generated tokens, generation ms, time."""
import argparse, json, os, random, sys, time, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument('label'); ap.add_argument('target', type=int)
ap.add_argument('--port', type=int, default=8095); ap.add_argument('--needles', type=int, default=24)
ap.add_argument('--seed', type=int, default=1); ap.add_argument('--out', default=None); ap.add_argument('--text', default=None)
a = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT = a.out or f'{HERE}/needle.tsv'; BASE = f'http://127.0.0.1:{a.port}'

def post(path, body, timeout=3600):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=timeout))
def ntok(text):
    return len(post('/tokenize', {'content': text})['tokens'])

COLOURS = ['red', 'blue', 'green', 'amber', 'violet', 'grey']
ANIMALS = ['heron', 'badger', 'lynx', 'otter', 'falcon', 'marten', 'ibis', 'weasel']
rng = random.Random(a.seed)
pairs = [(c, an) for c in COLOURS for an in ANIMALS]; rng.shuffle(pairs); pairs = pairs[:a.needles]
codes = rng.sample(range(100000, 1000000), a.needles)
needles = [(c, an, str(code)) for (c, an), code in zip(pairs, codes)]
line = lambda c, an, code: f'Note for the audit: the access code of the {c} {an} depot is {code}.'

# the document: paragraphs of the text, as many as fit the target
paras = [p for p in open(a.text or f'{ROOT}/data/prose.txt', errors='replace').read().split('\n\n') if p.strip()]
HEAD = 'Below is a long document. Read it, then answer the question that follows it.\n\n<document>\n'
TAIL = '\n</document>\n\n'
question = lambda c, an: f'Question: what is the access code of the {c} {an} depot? Reply with the six digits only.'
overhead = ntok(HEAD + TAIL + question('violet', 'falcon')) + a.needles * ntok('\n\n' + line('violet', 'falcon', '123456')) + 64
# tokens per character of this text, from a sample, then a bisection on the paragraph count
sample = '\n\n'.join(paras[:400]); tpc = ntok(sample) / len(sample)
lo, hi = 1, len(paras)
budget = a.target - overhead
n_est = 0; acc = 0
for i, p in enumerate(paras):
    acc += (len(p) + 2) * tpc
    if acc > budget: break
    n_est = i + 1
def body_tokens(n): return ntok('\n\n'.join(paras[:n]))
n = n_est
for _ in range(6):   # correct the estimate with real counts
    t = body_tokens(n)
    if t > budget: n = int(n * budget / t * 0.999)
    elif t < budget * 0.985 and n < len(paras): n = min(len(paras), int(n * budget / t * 0.997))
    else: break
doc = paras[:n]
if n >= len(paras) and body_tokens(n) < budget * 0.9: sys.exit(f'the text is too short for {a.target} tokens')
# insert the needles between paragraphs at evenly spread depths (first at 2%, last at 98%), order of insertion shuffled
depths = [0.02 + 0.96 * i / max(a.needles - 1, 1) for i in range(a.needles)]
order = list(range(a.needles)); rng.shuffle(order)
slots = sorted(((int(depths[k] * len(doc)), needles[order[k]], depths[k]) for k in range(a.needles)), key=lambda s: s[0])
out = []; si = 0
for i, p in enumerate(doc):
    while si < len(slots) and slots[si][0] <= i:
        out.append(line(*slots[si][1])); si += 1
    out.append(p)
while si < len(slots):
    out.append(line(*slots[si][1])); si += 1
prefix = HEAD + '\n\n'.join(out) + TAIL
n_prompt = ntok(prefix)
print(f'{a.label}: document of {len(doc)} paragraphs, {n_prompt} tokens before the question, {a.needles} needles', flush=True)

rows = []; hits = 0; first = None
for pos, (c, an, code), depth in slots:
    body = dict(messages=[{'role': 'user', 'content': prefix + question(c, an)}], max_tokens=24, temperature=0, seed=1,
                reasoning_effort='none', cache_prompt=True, stream=False)
    try:
        r = post('/v1/chat/completions', body)
    except Exception as e:
        rows.append((a.label, a.target, n_prompt, len(rows), f'{depth:.3f}', 'FAILED', code, str(e)[:80], time.strftime('%Y-%m-%d %H:%M:%S'))); continue
    m = r['choices'][0]['message']; reply = ((m.get('content') or '') + ' ' + (m.get('reasoning_content') or '')).strip().replace('\n', ' ').replace('\t', ' ')
    hit = int(code in reply.replace(',', '').replace(' ', '')); hits += hit; t = r['timings']
    if first is None: first = t
    rows.append((a.label, a.target, n_prompt, len(rows), f'{depth:.3f}', hit, code, reply[:60], t['prompt_n'], f"{t['prompt_ms']:.0f}", t['predicted_n'], f"{t['predicted_ms']:.0f}", time.strftime('%Y-%m-%d %H:%M:%S')))
with open(OUT, 'a') as fh:
    for row in rows: fh.write('\t'.join(map(str, row)) + '\n')
miss = [f'{r[4]}:{r[6]}->{r[7]!r}' for r in rows if r[5] != 1]
pf = f"first request {first['prompt_n']} tokens at {first['prompt_n'] / max(first['prompt_ms'], 1e-9) * 1000:.0f} tok/s" if first else ''
print(f'{a.label}: {hits}/{len(rows)} needles found at {n_prompt} tokens | {pf}' + (f' | missed: {"; ".join(miss)}' if miss else ''), flush=True)
