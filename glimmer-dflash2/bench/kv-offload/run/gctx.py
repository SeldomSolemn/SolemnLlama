#!/usr/bin/env python3
"""gctx.py <label> <target document tokens> [--port N] [--needles 8] [--gen 256] [--seeds 1,2] [--text file] [--short 1500] [--note s]
One round on a running llama-server with Muse Glimmer (the test server of srv.sh). After bench/kv-offload/run/ctxbench.py.
  1. Short context: the chat and the code prompt of the q3_kv port's bench.py (chat1, code1), sampled with each seed at the
     server's defaults (decode speed with little in the cache), and the code prompt once more at temperature 0 (its text is kept).
  2. A document (the text repeated under numbered part headers when the target is longer) with <needles> one-line facts
     at evenly spread depths. The first request reads it and writes <gen> tokens of summary: prompt speed over the
     whole document, and the first decode speed over a full cache.
  3. One more summary per further seed over the cached document, and one at temperature 0 (its text is kept).
  4. Each fact is asked for over the cached document (temperature 0): the reply must contain its code.
The model always thinks (its template has no "off"): the document requests ask for reasoning_effort low, and the
thinking counts as written tokens. The texts written at temperature 0 go to logs/<label>.greedy.json, so that two
rounds can be compared token for token (cmpgreedy.py).
Memory is sampled twice a second: the server's own VRAM and system memory on the card (drm-memory-vram and
drm-memory-gtt of /proc/<pid>/fdinfo), its resident memory by kind, and the machine's available RAM.
Appends one row per request to requests.tsv and one row per round to rounds.tsv (columns: see ../README.md)."""
import argparse, glob, json, os, random, sys, threading, time, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument('label'); ap.add_argument('target', type=int)
ap.add_argument('--port', type=int, default=8091); ap.add_argument('--needles', type=int, default=8)
ap.add_argument('--gen', type=int, default=256); ap.add_argument('--seeds', default='1,2'); ap.add_argument('--short', type=int, default=1500)
ap.add_argument('--out', default=None); ap.add_argument('--text', default='/usr/share/doc/rclone/MANUAL.txt'); ap.add_argument('--note', default='')
a = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = a.out or HERE; BASE = f'http://127.0.0.1:{a.port}'; SEEDS = [int(x) for x in a.seeds.split(',')]

def post(path, body, timeout=7200):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=timeout))
def ntok(text):
    return len(post('/tokenize', {'content': text})['tokens'])

# ---- the server process and its memory
def server_pid():
    for p in os.popen('pgrep -x llama-server').read().split():
        try: cmd = open(f'/proc/{p}/cmdline').read().replace('\0', ' ')
        except OSError: continue
        if f'--port {a.port} ' in cmd: return p
    sys.exit(f'no llama-server on port {a.port}')
pid = server_pid()
CARD = max(glob.glob('/sys/class/drm/card[0-9]/device/mem_info_vram_total'), key=lambda f: int(open(f).read())).rsplit('/', 1)[0]
def drm(p):   # MiB of VRAM and of system memory on the card that a process holds
    vram = {}; gtt = {}
    for f in glob.glob(f'/proc/{p}/fdinfo/*'):
        try: t = open(f).read()
        except OSError: continue
        cid = None
        for line in t.splitlines():
            if line.startswith('drm-client-id'): cid = line.split()[1]
            elif line.startswith('drm-memory-vram') and cid: vram[cid] = int(line.split()[1]) / 1024
            elif line.startswith('drm-memory-gtt') and cid: gtt[cid] = int(line.split()[1]) / 1024
    return sum(vram.values()), sum(gtt.values())
def status(p):
    d = {}
    for line in open(f'/proc/{p}/status'):
        k, _, v = line.partition(':')
        if k in ('VmRSS', 'RssAnon', 'RssFile', 'RssShmem', 'VmSwap'): d[k] = int(v.split()[0]) / 1024
    return d
def meminfo():
    d = {}
    for line in open('/proc/meminfo'):
        k, _, v = line.partition(':')
        if k in ('MemAvailable',): d[k] = int(v.split()[0]) / 1024
    return d
def snap():
    v, g = drm(pid); s = status(pid); m = meminfo()
    return dict(vram=v, gtt=g, rss=s.get('VmRSS', 0), anon=s.get('RssAnon', 0), file=s.get('RssFile', 0), swap=s.get('VmSwap', 0),
                avail=m['MemAvailable'], card=int(open(CARD + '/mem_info_vram_used').read()) / 1048576,
                cardgtt=int(open(CARD + '/mem_info_gtt_used').read()) / 1048576)
def other_models():   # VRAM held by other model programs (another session's test, a woken live server)
    t = 0
    for p in os.popen("pgrep -f 'llama-|whisper|test-backend-ops'").read().split():
        if p != pid:
            try: t += drm(p)[0]
            except OSError: pass
    return t
def cpu_ticks(p):
    f = open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split(); return int(f[11]) + int(f[12])
def sys_busy():
    f = [int(x) for x in open('/proc/stat').readline().split()[1:9]]; return sum(f) - f[3] - f[4]

peak = {}; low = {}; oth = [0.0]; stop = threading.Event()
def sampler():
    k = 0
    while not stop.is_set():
        try:
            s = snap()
            for key, val in s.items():
                peak[key] = max(peak.get(key, val), val); low[key] = min(low.get(key, val), val)
            if k % 4 == 0: oth.append(other_models())
        except Exception: pass
        k += 1; time.sleep(0.5)

# ---- the short prompts (chat1 and code1 of the q3_kv port's bench.py)
CHAT = ("How does a heat pump heat a house when it is colder outside than inside, and at what point does it stop being worth running? "
        "Explain it to a curious adult.")
CODE = ("Write a Python class for an LRU cache with a per-entry time-to-live. It needs get, put, delete and a method that removes expired "
        "entries, must be safe to use from several threads, and must not use functools. Include a short set of unit tests.")

# ---- the document
COLOURS = ['red', 'blue', 'green', 'amber', 'violet', 'grey']
ANIMALS = ['heron', 'badger', 'lynx', 'otter', 'falcon', 'marten', 'ibis', 'weasel']
rng = random.Random(1)
pairs = [(c, an) for c in COLOURS for an in ANIMALS]; rng.shuffle(pairs); pairs = pairs[:a.needles]
codes = rng.sample(range(100000, 1000000), a.needles)
needles = [(c, an, str(code)) for (c, an), code in zip(pairs, codes)]
line = lambda c, an, code: f'Note for the audit: the access code of the {c} {an} depot is {code}.'
HEAD = 'Below is a long document. Read it, then do what is asked after it.\n\n<document>\n'
TAIL = '\n</document>\n\n'
question = lambda c, an: f'Question: what is the access code of the {c} {an} depot? Reply with the six digits only.'
SUMMARY = 'Write a summary of the document above in about 200 words of plain prose.'

base = [p for p in open(a.text, errors='replace').read().split('\n\n') if p.strip()]
sample = '\n\n'.join(base[:400]); tpc = ntok(sample) / len(sample)
overhead = ntok(HEAD + TAIL + SUMMARY) + a.needles * ntok('\n\n' + line('violet', 'falcon', '123456')) + 64
budget = a.target - overhead
def paragraphs(n):   # the first n paragraphs of the text repeated as often as needed, each copy under its own header
    out = []; part = 0
    while len(out) < n:
        if part: out.append(f'===== Part {part + 1} of the document (a further copy of the manual) =====')
        out.extend(base[:n - len(out)]); part += 1
    return out[:n]
n = 0; acc = 0.0; i = 0
while acc <= budget:
    acc += (len(base[i % len(base)]) + 2) * tpc; n += 1; i += 1
def body_tokens(k): return ntok('\n\n'.join(paragraphs(k)))
for _ in range(8):   # correct the estimate with real counts
    t = body_tokens(n)
    if t > budget: n = int(n * budget / t * 0.999)
    elif t < budget * 0.99: n = int(n * budget / t * 0.998)
    else: break
doc = paragraphs(n)
depths = [0.02 + 0.96 * k / max(a.needles - 1, 1) for k in range(a.needles)]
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
print(f'{a.label}: document of {len(doc)} paragraphs, {n_prompt} tokens before the request, {a.needles} facts', flush=True)

# ---- the round
now = lambda: time.strftime('%Y-%m-%d %H:%M:%S')
s_load = snap(); th = threading.Thread(target=sampler); th.start()
reqs = []; fail = None; greedy = {}
def ask(kind, idx, content, **kw):
    global fail
    body = dict(messages=[{'role': 'user', 'content': content}], stream=False, **kw)
    c0 = cpu_ticks(pid); b0 = sys_busy(); t0 = time.time()
    try:
        r = post('/v1/chat/completions', body)
    except Exception as e:
        fail = f'{kind} {idx}: {str(e)[:120]}'
        reqs.append((a.label, a.target, n_prompt, kind, idx, 'FAILED', str(e)[:120].replace('\t', ' '), now())); return None
    wall = time.time() - t0; hz = os.sysconf('SC_CLK_TCK'); c1 = cpu_ticks(pid); b1 = sys_busy()
    t = r['timings']; m = r['choices'][0]['message']
    full = (m.get('reasoning_content') or '') + '\n=====\n' + (m.get('content') or '')
    x = dict(kind=kind, idx=idx, pn=t['prompt_n'], pms=t['prompt_ms'], n=t['predicted_n'], ms=t['predicted_ms'],
             dn=t.get('draft_n', 0) or 0, da=t.get('draft_n_accepted', 0) or 0, full=full, reply=full.replace('\n', ' ').replace('\t', ' ').strip(),
             wall=wall, cpu=(c1 - c0) / hz / wall, ocpu=((b1 - b0) - (c1 - c0)) / hz / wall, fin=r['choices'][0]['finish_reason'])
    return x
def row(x, extra=''):
    reqs.append((a.label, a.target, n_prompt, x['kind'], x['idx'], x['pn'], f"{x['pms']:.0f}", f"{x['pn'] / max(x['pms'], 1e-9) * 1000:.1f}",
                 x['n'], f"{x['ms']:.0f}", f"{x['n'] / max(x['ms'], 1e-9) * 1000:.2f}", x['dn'], x['da'], f"{x['cpu']:.2f}", f"{x['ocpu']:.2f}",
                 x['fin'], extra, x['reply'][-80:], now()))
def agg(xs):   # tok/s, ms per pass of the model, tokens per pass, share of drafted tokens kept
    xs = [x for x in xs if x and x['n'] > 8]
    if not xs: return None
    S = lambda k: sum(x[k] for x in xs)
    passes = sum(max(x['n'] - x['da'], 1) for x in xs)
    return dict(tps=S('n') / S('ms') * 1000, mspp=S('ms') / passes, tpp=S('n') / passes, acc=S('da') / max(S('dn'), 1), each=[x['n'] / x['ms'] * 1000 for x in xs])

short = {}
if a.short > 0:
    for kind, text in (('chat', CHAT), ('code', CODE)):
        xs = [ask(kind, sd, text, max_tokens=a.short, seed=sd, cache_prompt=False) for sd in SEEDS]
        for x in xs:
            if x: row(x)
        short[kind] = agg(xs)
    x = ask('code-t0', 1, CODE, max_tokens=400, seed=1, temperature=0, cache_prompt=False)
    if x: row(x); greedy['code'] = x['full']
s_short = snap()

first = ask('summary', SEEDS[0], prefix + SUMMARY, max_tokens=a.gen, seed=SEEDS[0], reasoning_effort='low', cache_prompt=True)
dec = []; hits = 0; asked = 0
if first:
    row(first); dec.append(first)
    for sd in SEEDS[1:]:
        x = ask('summary', sd, prefix + SUMMARY, max_tokens=a.gen, seed=sd, reasoning_effort='low', cache_prompt=True)
        if x: row(x); dec.append(x)
    x = ask('summary-t0', 1, prefix + SUMMARY, max_tokens=a.gen, seed=1, temperature=0, reasoning_effort='low', cache_prompt=True)
    if x: row(x); greedy['summary'] = x['full']
    greedy['facts'] = []
    for pos, (c, an, code), depth in slots:
        x = ask('fact', f'{depth:.3f}', prefix + question(c, an), max_tokens=200, temperature=0, seed=1, reasoning_effort='low', cache_prompt=True)
        asked += 1
        if x:
            hit = int(code in x['reply'].replace(',', '').replace(' ', '')); hits += hit; row(x, f'{hit}:{code}'); greedy['facts'].append(x['full'])
stop.set(); th.join()

with open(f'{OUT}/requests.tsv', 'a') as fh:
    for r in reqs: fh.write('\t'.join(map(str, r)) + '\n')
json.dump(greedy, open(f'{HERE}/logs/{a.label}.greedy.json', 'w'), indent=1)
f1 = lambda v: f'{v:.0f}'
sh = lambda k: [f"{short[k]['tps']:.1f}", f"{short[k]['mspp']:.2f}", f"{short[k]['tpp']:.2f}", f"{short[k]['acc']:.2f}"] if short.get(k) else ['-'] * 4
if first:
    pp = first['pn'] / first['pms'] * 1000; d = agg(dec) or dict(tps=0, mspp=0, tpp=0, acc=0, each=[])
    cols = [a.label, a.target, n_prompt, first['pn'], f'{pp:.1f}'] + sh('chat') + sh('code') + \
           [f"{d['tps']:.2f}", '/'.join(f'{v:.1f}' for v in d['each']), f"{d['mspp']:.2f}", f"{d['tpp']:.2f}", f"{d['acc']:.2f}", f'{hits}/{asked}',
            f1(s_load['vram']), f1(s_short['vram']), f1(peak['vram']), f1(s_load['gtt']), f1(peak['gtt']),
            f1(s_load['rss']), f1(peak['rss']), f1(peak['anon']), f1(peak['file']), f1(peak['swap']),
            f1(s_load['avail']), f1(low['avail']), f1(peak['card']), f1(peak['cardgtt']), f1(max(oth)), f"{first['cpu']:.2f}", f"{first['ocpu']:.2f}", a.note, now()]
    with open(f'{OUT}/rounds.tsv', 'a') as fh: fh.write('\t'.join(map(str, cols)) + '\n')
    for k in ('chat', 'code'):
        if short.get(k): print(f"{a.label}: {k} {short[k]['tps']:.1f} tok/s ({short[k]['mspp']:.2f} ms per pass, {short[k]['tpp']:.2f} tokens per pass, {short[k]['acc']:.2f} of drafted tokens kept)", flush=True)
    print(f"{a.label}: document {first['pn']} tokens at {pp:.0f} tok/s | then {' / '.join(f'{v:.1f}' for v in d['each'])} tok/s ({d['mspp']:.2f} ms per pass, {d['tpp']:.2f} tokens per pass, kept {d['acc']:.2f}) | facts {hits}/{asked}", flush=True)
    print(f"{a.label}: server VRAM {s_load['vram']:.0f} MiB after load, {s_short['vram']:.0f} after the short requests, peak {peak['vram']:.0f} | system memory on the card {s_load['gtt']:.0f} -> peak {peak['gtt']:.0f} MiB | "
          f"RSS {s_load['rss']:.0f} -> peak {peak['rss']:.0f} MiB | RAM available {s_load['avail']:.0f} -> lowest {low['avail']:.0f} MiB | card peak {peak['card']:.0f} MiB VRAM, {peak['cardgtt']:.0f} system memory | "
          f"other models' VRAM {max(oth):.0f} MiB | CPU cores during the document {first['cpu']:.2f} (others {first['ocpu']:.2f})", flush=True)
if fail:
    print(f'{a.label}: FAILED request: {fail}', flush=True); sys.exit(1)
