#!/usr/bin/env python3
"""qbench.py <label> [workloads] [--port N] [--seeds 1,2,3] [--temp T]
(Copy of bench/speed2/qbench.py of the patches repository with the port and output file of the K/V cache work and
 two deeper prompts, deep150 and deep190.)
Workloads (comma list, default think,chat,code,edit):
  think   reasoning about one short question (max 1200 tokens)          - same prompt as bench/bench.py
  chat    three app-shaped chat turns with a system prompt and tools    - prompts of loyal/bench/appbench.py
  code    ~7,000 tokens of C++ in, an explanation out (max 800)         - same prompt as bench/bench.py
  codegen two app-shaped coding requests (write a function, refactor one)
  edit    give a C++ file back with a rename (max 3500, low reasoning)  - same prompt as bench/bench.py
  deep30 / deep / deep100 / deep150 / deep190   a prompt of about 30k / 59k / 104k / 150k / 190k tokens (one seed)
Appends one row per request to speed.tsv (columns in analysis/speedsum.py) and prints a summary per workload.
The input texts are read from this machine's files, as bench/bench.py does."""
import json, sys, time, threading, urllib.request, os, glob, argparse

ap = argparse.ArgumentParser()
ap.add_argument('label'); ap.add_argument('workloads', nargs='?', default='think,chat,code,edit')
ap.add_argument('--port', type=int, default=8095); ap.add_argument('--seeds', default='1,2,3')
ap.add_argument('--deep-seeds', type=int, default=1)   # seeds for the deep* workloads; the later ones reuse the cached prompt
ap.add_argument('--temp', type=float, default=None); ap.add_argument('--twice', action='store_true'); ap.add_argument('--out', default=None)
a = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__)); URL = f'http://127.0.0.1:{a.port}/v1/chat/completions'
OUT = a.out or f'{HERE}/speed.tsv'; SEEDS = [int(x) for x in a.seeds.split(',')]

SRC = '/usr/src/debug/llama.cpp-vulkan-git/llama.cpp/src/'
CPP = open(SRC + 'llama-moe-cache.cpp').read()
BIG = ''.join(f"\n// ===== file: {f} =====\n" + open(SRC + f).read() for f in ('llama-graph.cpp', 'llama-context.cpp', 'llama-kv-cache.cpp', 'llama-model.cpp', 'llama-vocab.cpp', 'llama-sampler.cpp'))
U = lambda t: [{'role': 'user', 'content': t}]
def deep(nchars): return [dict(messages=U("Here are several C++ source files.\n\n```cpp\n" + BIG[:nchars] + "\n```\n\nPick the single most complex function in these files, explain step by step what it does, and suggest one concrete refactoring with code."), max_tokens=700)]
TOOLS = [{"type": "function", "function": {"name": "web_search", "description": "Search the web", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
         {"type": "function", "function": {"name": "run_code", "description": "Run Python code", "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}}}]
SYSTEM = "You are a helpful assistant in a private chat app. Answer clearly and concisely. Use tools only when needed."
def app(q): return dict(messages=[{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': q}], tools=TOOLS, max_tokens=600)
CODE_IN = '''def proc(d):
    r = []
    for k in d:
        if d[k] != None:
            if type(d[k]) == str:
                r.append(k + "=" + d[k].strip())
            else:
                r.append(k + "=" + str(d[k]))
    return "&".join(r)
'''
W = {
 'think': [dict(messages=U("You have n intervals on a line, each with a weight. Design an algorithm that picks a maximum-weight subset in which no point is covered by more than k intervals. Give the approach, prove it correct, state the complexity, and then write a clean Python implementation with a short test."), max_tokens=1200)],
 'chat':  [app("What's a good way to get better at cooking weeknight dinners? Give me a few tips."),
           app("Explain how a heat pump works, simply."),
           app("I'm thinking about getting into 3D printing figures. What should I know before I start?")],
 'code':  [dict(messages=U("Here is part of a C++ source file.\n\n```cpp\n" + CPP[:24000] + "\n```\n\nExplain what this code does and how the pieces fit together."), max_tokens=800)],
 'codegen': [app("Write a Python function that parses an nginx access log line into a dict, with a short docstring and two example calls."),
             app("Refactor this function to be clearer, add type hints, and return the full updated code:\n\n" + CODE_IN)],
 'edit':  [dict(messages=U("Here is a C++ source file. Rename the variable `budget` to `byte_budget` everywhere and add a one-line comment above every function definition. Reply with the complete updated file in one code block.\n\n```cpp\n" + CPP[20000:32000] + "\n```"), max_tokens=3500, reasoning_effort='low')],
 'deep30': deep(95000), 'deep': deep(187000), 'deep100': deep(352000), 'deep150': deep(508000), 'deep190': deep(643000),
}
# the edit request with thinking off: the output is the copied file alone, so two builds write nearly the same text and tok/s can be compared
W['copy'] = [dict(W['edit'][0], reasoning_effort='none')]

gpu = glob.glob('/sys/class/drm/card[0-9]/device/gpu_busy_percent')[0]; vr = gpu.replace('gpu_busy_percent', 'mem_info_vram_used')
hw = (glob.glob(os.path.dirname(gpu) + '/hwmon/hwmon*/freq1_input') or [None])[0]   # GPU core clock (Hz) and board power (uW)
vt = int(open(gpu.replace('gpu_busy_percent', 'mem_info_vram_total')).read()) // 1048576
def llama_pids():
    out = []
    for p in os.popen("pgrep -f 'llama-(server|bench|cli|perplexity)|test-backend-ops'").read().split():
        try: cmd = open(f'/proc/{p}/cmdline').read().replace('\0', ' ')
        except OSError: continue
        if 'pgrep' not in cmd: out.append((p, cmd))
    return out
mine = [p for p, c in llama_pids() if f'--port {a.port} ' in c]
if not mine: sys.exit(f'no llama-server on port {a.port}')
pid = mine[0]
def vram_of(p):   # MiB of VRAM a process holds, from its DRM fdinfo
    seen = {}
    for f in glob.glob(f'/proc/{p}/fdinfo/*'):
        try: t = open(f).read()
        except OSError: continue
        cid = None
        for line in t.splitlines():
            if line.startswith('drm-client-id'): cid = line.split()[1]
            elif line.startswith('drm-memory-vram') and cid: seen[cid] = int(line.split()[1]) // 1024
    return sum(seen.values())
def others(): return sum(vram_of(p) for p, c in llama_pids() if p != pid)
def sys_busy():   # busy jiffies of the whole machine
    f = [int(x) for x in open('/proc/stat').readline().split()[1:9]]; return sum(f) - f[3] - f[4]
def io_read():    # bytes this server has had read from storage, and its minor faults
    rb = 0
    for line in open(f'/proc/{pid}/io'):
        if line.startswith('read_bytes'): rb = int(line.split()[1])
    return rb, int(open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()[7])
def cpu_ticks():
    f = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split(); return int(f[11]) + int(f[12]), int(f[9])

def one(name, i, req, seed):
    body = dict(req, seed=seed, stream=False, cache_prompt=False)
    if a.temp is not None: body['temperature'] = a.temp
    busy = []; clk = []; pw = []; oth = [others()]; stop = threading.Event()
    def samp():
        k = 0
        while not stop.is_set():
            try: busy.append(int(open(gpu).read()))
            except Exception: pass
            try:
                if hw: clk.append(int(open(hw).read()) / 1e6); pw.append(int(open(hw.replace('freq1_input', 'power1_average')).read()) / 1e6)
            except Exception: pass
            k += 1
            if k % 8 == 0: oth.append(others())
            time.sleep(0.25)
    th = threading.Thread(target=samp); c0, f0 = cpu_ticks(); s0 = sys_busy(); r0, m0 = io_read(); t0 = time.time(); th.start()
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=1800))
    except Exception as e:
        stop.set(); th.join(); return dict(err=str(e)[:80])
    stop.set(); th.join(); wall = time.time() - t0; c1, f1 = cpu_ticks(); s1 = sys_busy(); r1, m1 = io_read(); oth.append(others())
    t = r['timings']; dn, da = t.get('draft_n', 0) or 0, t.get('draft_n_accepted', 0) or 0; n = t['predicted_n']
    m = r['choices'][0]['message']
    return dict(n=n, ms=t['predicted_ms'], passes=max(n - da, 1), dn=dn, da=da, pn=t['prompt_n'], pms=t['prompt_ms'],
                gb=sum(busy) / max(len(busy), 1), cpu=(c1 - c0) / os.sysconf('SC_CLK_TCK') / wall * 100, flt=f1 - f0,
                rmb=(r1 - r0) / 1048576, minflt=m1 - m0, clk=sum(clk) / max(len(clk), 1), clkmin=min(clk or [0]), pw=sum(pw) / max(len(pw), 1),
                ocpu=((s1 - s0) - (c1 - c0)) / os.sysconf('SC_CLK_TCK') / wall * 100,
                fin=r['choices'][0]['finish_reason'], oth=max(oth), vleft=vt - int(open(vr).read()) // 1048576,
                rlen=len(m.get('reasoning_content') or ''), clen=len(m.get('content') or ''), ntc=len(m.get('tool_calls') or []))

rows = []
for name in a.workloads.split(','):
    seeds = SEEDS[:a.deep_seeds] if name.startswith('deep') else SEEDS
    rs = []
    for seed in seeds:
        for i, req in enumerate(W[name]):
            x = one(name, i, req, seed); x.update(wl=name, i=i, seed=seed)
            if a.twice and 'err' not in x:   # same request again: the table pages are cached now (not with n-gram drafting)
                rows.append((a.label, name + ':first', i, seed, f"{x['n'] / x['ms'] * 1000:.1f}", f"{x['ms'] / x['passes']:.2f}", f"{x['n'] / x['passes']:.2f}", f"{x['da'] / max(x['dn'], 1):.2f}", x['n'], f"{x['ms']:.0f}", x['dn'], x['da'], x['pn'], f"{x['pn'] / max(x['pms'], 1e-9) * 1000:.0f}", f"{x['gb']:.0f}", f"{x['cpu']:.0f}", x['flt'], x['vleft'], x['oth'], x['fin'], x['rlen'], x['clen'], x['ntc'], f"{x['ocpu']:.0f}", f"{x['rmb']:.1f}", x['minflt'], time.strftime('%Y-%m-%d %H:%M:%S')))
                print(f"{a.label:26s} {name + ':first':12s} {x['n'] / x['ms'] * 1000:6.1f} tok/s | {x['ms'] / x['passes']:5.2f} ms/pass x {x['n'] / x['passes']:.2f} tok/pass | prompt {x['pn']} @ {x['pn'] / max(x['pms'], 1e-9) * 1000:.0f}/s | disk {x['rmb']:.1f} MiB majflt {x['flt']} minflt {x['minflt']}", flush=True)
                x = one(name, i, req, seed); x.update(wl=name, i=i, seed=seed)
            rs.append(x)
            if 'err' in x:
                rows.append((a.label, name, i, seed, 'FAILED', x['err'], time.strftime('%Y-%m-%d %H:%M:%S'))); continue
            rows.append((a.label, name, i, seed, f"{x['n'] / x['ms'] * 1000:.1f}", f"{x['ms'] / x['passes']:.2f}", f"{x['n'] / x['passes']:.2f}",
                         f"{x['da'] / max(x['dn'], 1):.2f}", x['n'], f"{x['ms']:.0f}", x['dn'], x['da'], x['pn'], f"{x['pn'] / max(x['pms'], 1e-9) * 1000:.0f}",
                         f"{x['gb']:.0f}", f"{x['cpu']:.0f}", x['flt'], x['vleft'], x['oth'], x['fin'], x['rlen'], x['clen'], x['ntc'], f"{x['ocpu']:.0f}", f"{x['rmb']:.1f}", x['minflt'], f"{x['clk']:.0f}", f"{x['clkmin']:.0f}", f"{x['pw']:.0f}", time.strftime('%Y-%m-%d %H:%M:%S')))
    ok = [x for x in rs if 'err' not in x]
    if not ok:
        print(f"{a.label:26s} {name:8s} FAILED {rs[0]['err']}", flush=True); continue
    S = lambda k: sum(x[k] for x in ok)
    warn = (' OTHER-GPU-USER' if max(x['oth'] for x in ok) > 400 else '') + (' BUSY-CPU' if max(x['ocpu'] for x in ok) > 150 else '')
    print(f"{a.label:26s} {name:8s} {S('n') / S('ms') * 1000:6.1f} tok/s | {S('ms') / S('passes'):5.2f} ms/pass x {S('n') / S('passes'):.2f} tok/pass (acc {S('da') / max(S('dn'), 1):.2f}) | "
          f"prompt {ok[0]['pn']:6d} @ {S('pn') / S('pms') * 1000:5.0f}/s | gpu {S('gb') / len(ok):3.0f}% cpu {S('cpu') / len(ok):4.0f}% | other cpu {S('ocpu') / len(ok):3.0f}% | disk {S('rmb'):5.1f} MiB | clk {S('clk') / len(ok):4.0f} MHz (min {min(x['clkmin'] for x in ok):.0f}) {S('pw') / len(ok):3.0f} W | vram left {ok[-1]['vleft']} | "
          f"n={len(ok)} [{' '.join(f'{x['n'] / x['ms'] * 1000:.0f}' for x in ok)}]{warn}{' ERR' if len(ok) < len(rs) else ''}", flush=True)
with open(OUT, 'a') as fh:
    for row in rows: fh.write('\t'.join(map(str, row)) + '\n')
