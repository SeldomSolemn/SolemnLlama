#!/usr/bin/env python3
"""bench.py <label> [workloads] [mode]
  workloads: comma list (default: all)   chat1,chat2,chat3,chat4,code1,code2,edit1,edit2
  mode: greedy (temperature 0, one run) | sample (server defaults temp 1.0 / top-p 0.95 / top-k 64, seeds from BENCH_SEEDS)
Talks to the test server on port 8091 through /v1/chat/completions (the path Disconnect uses: chat template, thinking, channels).
Appends one line per workload to results.tsv and saves the greedy texts under logs/<label>.<workload>.json."""
import json, sys, time, threading, urllib.request, os, glob

B = os.path.dirname(os.path.abspath(__file__))
URL = 'http://127.0.0.1:8091/v1/chat/completions'
label = sys.argv[1]
SRC = os.environ.get('LLAMA_CPP_SRC', os.path.expanduser('~/src/llama.cpp')).rstrip('/') + '/'
CPP = open(SRC + 'src/llama-kv-cache.cpp').read()
PY = open(__import__('colorsys').__file__).read()
U = lambda t: [{'role': 'user', 'content': t}]
W = {
 'chat1': dict(messages=U("How does a heat pump heat a house when it is colder outside than inside, and at what point does it stop being worth running? Explain it to a curious adult."), max_tokens=1500),
 'chat2': dict(messages=U("I have a free weekend, a bicycle, about 60 euros and no car. Suggest three quite different ways to spend it, with a rough schedule for each, and say which you would pick and why."), max_tokens=1500),
 'chat3': dict(messages=U("A ferry leaves the north bank every 20 minutes starting at 07:00 and takes 35 minutes to cross; another leaves the south bank every 30 minutes starting at 07:10 and takes 35 minutes. Both run until 12:00. How many times do two ferries pass each other mid-river between 07:00 and 12:00? Show the reasoning."), max_tokens=1500),
 'chat4': dict(messages=[
     {'role': 'user', 'content': "What is the difference between a mutex and a semaphore?"},
     {'role': 'assistant', 'content': "A mutex is a lock with an owner: one thread takes it, and only that thread may release it, so it protects a piece of data from being used by two threads at once. A semaphore is a counter with no owner: any thread may raise or lower it, so it is used to limit how many threads do something at once, or to signal from one thread to another."},
     {'role': 'user', 'content': "Then when would a binary semaphore behave differently from a mutex in practice? Give two concrete situations."}], max_tokens=1500),
 'code1': dict(messages=U("Write a Python class for an LRU cache with a per-entry time-to-live. It needs get, put, delete and a method that removes expired entries, must be safe to use from several threads, and must not use functools. Include a short set of unittest tests."), max_tokens=2000),
 'code2': dict(messages=U("Here is part of a C++ source file.\n\n```cpp\n" + CPP[:22000] + "\n```\n\nExplain what this code does and how the pieces fit together."), max_tokens=1500),
 'edit1': dict(messages=U("Here is a Python module. Add full type hints to every function and reply with the complete updated file in one code block.\n\n```python\n" + PY + "\n```"), max_tokens=2600, reasoning_effort='low'),
 'edit2': dict(messages=U("Here is a C++ source file. Rename the variable `n_ctx_seq` to `ctx_per_seq` everywhere and add a one-line comment above every function definition. Reply with the complete updated file in one code block.\n\n```cpp\n" + CPP[:9000] + "\n```"), max_tokens=3200, reasoning_effort='low'),
}
BIG = ''.join(f"\n// ===== file: {f} =====\n" + open(SRC + 'src/' + f).read() for f in ('llama-graph.cpp', 'llama-context.cpp', 'llama-kv-cache.cpp', 'llama-vocab.cpp', 'llama-sampler.cpp', 'llama-model.cpp'))
def deep(nchars):
    return dict(messages=U("Here are several C++ source files.\n\n```cpp\n" + BIG[:nchars] + "\n```\n\nPick the single most complex function in these files, explain step by step what it does, and suggest one concrete refactoring with code."), max_tokens=600)
DEEP = {'deep30': deep(100000), 'deep58': deep(196000), 'deep110': deep(372000), 'deep125': deep(455000)}   # about 30k / 58k / 102k / 125k tokens of prompt
ALL = ','.join(W)
W.update(DEEP)
wl = (sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != 'all' else ALL).split(',')
mode = sys.argv[3] if len(sys.argv) > 3 else 'greedy'
SEEDS = [int(x) for x in os.environ.get('BENCH_SEEDS', '1,2,3').split(',')] if mode == 'sample' else [1]
card = glob.glob('/sys/class/drm/card[0-9]/device/gpu_busy_percent')[0]
vr = card.replace('gpu_busy_percent', 'mem_info_vram_used')
TOTAL = int(open(card.replace('gpu_busy_percent', 'mem_info_vram_total')).read()) // 1048576

def spid():
    for p in os.popen('pgrep -x llama-server').read().split():
        if '--port 8091 ' in open(f'/proc/{p}/cmdline').read().replace('\0', ' '):
            return p
pid = spid()

def cpu_ticks():
    f = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    return int(f[11]) + int(f[12])

def one(name, seed):
    body = dict(W[name], seed=seed, stream=False, cache_prompt=False)
    if mode == 'greedy':
        body['temperature'] = 0
    busy = []; vram = []; stop = threading.Event()
    def samp():
        while not stop.is_set():
            try:
                busy.append(int(open(card).read())); vram.append(int(open(vr).read()) // 1048576)
            except Exception:
                pass
            time.sleep(0.2)
    th = threading.Thread(target=samp); c0 = cpu_ticks(); t0 = time.time(); th.start()
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=1800))
    except Exception as e:
        stop.set(); th.join(); return dict(err=str(e)[:120])
    stop.set(); th.join(); wall = time.time() - t0; c1 = cpu_ticks()
    t = r['timings']; m = r['choices'][0]['message']
    dn, da = t.get('draft_n', 0), t.get('draft_n_accepted', 0); n = t['predicted_n']
    if mode == 'greedy':
        json.dump(dict(reasoning=m.get('reasoning_content') or '', content=m.get('content') or '', timings=t, usage=r.get('usage')),
                  open(f'{B}/logs/{label}.{name}.json', 'w'))
    return dict(n=n, ms=t['predicted_ms'], passes=max(n - da, 1), dn=dn, da=da, pn=t['prompt_n'], pms=t['prompt_ms'], wall=wall,
                gb=sum(busy) / max(len(busy), 1), cpu=(c1 - c0) / os.sysconf('SC_CLK_TCK') / wall * 100, vmax=max(vram or [0]),
                fin=r['choices'][0]['finish_reason'], rc=len(m.get('reasoning_content') or ''), cc=len(m.get('content') or ''))

rows = []
for name in wl:
    rs = [one(name, s) for s in SEEDS]; bad = [x for x in rs if 'err' in x]
    if bad:
        print(f"{label:26s} {name:6s} FAILED {bad[0]['err']}", flush=True); rows.append((label, mode, name, 'FAILED', bad[0]['err'])); continue
    S = lambda k: sum(x[k] for x in rs)
    tps = S('n') / S('ms') * 1000; mspp = S('ms') / S('passes'); L = S('n') / S('passes'); acc = S('da') / max(S('dn'), 1)
    pre = S('pn') / S('pms') * 1000; e2e = S('n') / S('wall'); vmax = max(x['vmax'] for x in rs)
    print(f"{label:26s} {mode:6s} {name:6s} decode {tps:6.1f} tok/s | e2e {e2e:6.1f} | {mspp:5.1f} ms/pass x {L:.2f} tok/pass | drafted {S('dn'):5d} acc {acc:.2f} | "
          f"prompt {rs[0]['pn']:6d} @ {pre:5.0f}/s | gpu {S('gb')/len(rs):3.0f}% cpu {S('cpu')/len(rs):4.0f}% | vram peak {vmax} left {TOTAL - vmax} | "
          f"n {S('n')} [{' '.join(f'{x['n']/x['ms']*1000:.0f}' for x in rs)}] {rs[0]['fin']} think/answer chars {rs[0]['rc']}/{rs[0]['cc']}", flush=True)
    rows.append((label, mode, name, f"{tps:.1f}", f"{e2e:.1f}", f"{mspp:.2f}", f"{L:.2f}", S('dn'), S('da'), f"{acc:.3f}", rs[0]['pn'], f"{pre:.0f}",
                 f"{S('gb')/len(rs):.0f}", f"{S('cpu')/len(rs):.0f}", vmax, TOTAL - vmax, S('n'), len(rs), time.strftime('%H:%M:%S')))
with open(f'{B}/results.tsv', 'a') as fh:
    for row in rows:
        fh.write('\t'.join(map(str, row)) + '\n')
