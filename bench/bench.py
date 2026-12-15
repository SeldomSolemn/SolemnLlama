#!/usr/bin/env python3
"""bench.py <label> [workloads]   workloads: comma list of think,code,answer,long (default think,code,answer)
Appends one TSV line per workload to results.tsv. Reports engine speed as ms/pass (acceptance-independent)."""
import json, sys, time, threading, urllib.request, os, glob
B = os.path.expanduser('~/llm/bench'); URL = 'http://127.0.0.1:8091/v1/chat/completions'
label = sys.argv[1]; wl = (sys.argv[2] if len(sys.argv) > 2 else 'think,code,answer').split(',')
CPP = open('/usr/src/debug/llama.cpp-vulkan-git/llama.cpp/src/llama-moe-cache.cpp').read()
PY = open('/usr/lib/python3.14/colorsys.py').read()
SRC = '/usr/src/debug/llama.cpp-vulkan-git/llama.cpp/src/'
BIG = ''.join(f"\n// ===== file: {f} =====\n" + open(SRC+f).read() for f in ('llama-graph.cpp','llama-context.cpp','llama-kv-cache.cpp','llama-model.cpp','llama-vocab.cpp','llama-sampler.cpp'))
def deep(nchars): return dict(messages=[{'role':'user','content':"Here are several C++ source files.\n\n```cpp\n"+BIG[:nchars]+"\n```\n\nPick the single most complex function in these files, explain step by step what it does, and suggest one concrete refactoring with code."}], max_tokens=700)
W = {
 'deep':    (deep(187000), 1),
 'deep100': (deep(352000), 1),
 'deep30':  (deep(95000), 1),
 'edit':    (dict(messages=[{'role':'user','content':"Here is a C++ source file. Rename the variable `budget` to `byte_budget` everywhere and add a one-line comment above every function definition. Reply with the complete updated file in one code block.\n\n```cpp\n"+CPP[20000:32000]+"\n```"}], max_tokens=3500, reasoning_effort='low'), 1),
 'think':  (dict(messages=[{'role':'user','content':"You have n intervals on a line, each with a weight. Design an algorithm that picks a maximum-weight subset in which no point is covered by more than k intervals. Give the approach, prove it correct, state the complexity, and then write a clean Python implementation with a short test."}], max_tokens=1200), 1),
 'code':   (dict(messages=[{'role':'user','content':"Here is part of a C++ source file.\n\n```cpp\n"+CPP[:24000]+"\n```\n\nExplain what this code does and how the pieces fit together."}], max_tokens=800), 1),
 'answer': (dict(messages=[{'role':'user','content':"Here is a Python module. Add full type hints to every function and reply with the complete updated file in one code block.\n\n```python\n"+PY+"\n```"}], max_tokens=3000, reasoning_effort='low'), 1),
 'long':   (dict(messages=[{'role':'user','content':"Here is a C++ source file.\n\n```cpp\n"+CPP+"\n```\n\nExplain how this cache decides which experts to evict, and name the functions involved."}], max_tokens=800), 1),
}
gpu = glob.glob('/sys/class/drm/card[0-9]/device/gpu_busy_percent')[0]; vr = gpu.replace('gpu_busy_percent','mem_info_vram_used')
def spid():
    for p in os.popen('pgrep -x llama-server').read().split():
        if '--port 8091 ' in open(f'/proc/{p}/cmdline').read().replace('\0',' '): return p
pid = spid()
def cpu_ticks():
    f = open(f'/proc/{pid}/stat').read().rsplit(')',1)[1].split(); return int(f[11])+int(f[12]), int(f[9])   # utime+stime, majflt
rows = []
SEEDS = [int(x) for x in os.environ.get('BENCH_SEEDS', '1').split(',')]
def one(name, seed):
    req, _ = W[name]; body = dict(req, seed=seed, stream=False, cache_prompt=False)
    busy = []; stop = threading.Event()
    def samp():
        while not stop.is_set():
            try: busy.append(int(open(gpu).read()))
            except Exception: pass
            time.sleep(0.25)
    th = threading.Thread(target=samp); c0, f0 = cpu_ticks(); t0 = time.time(); th.start()
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), {'Content-Type':'application/json'}), timeout=900))
    except Exception as e:
        stop.set(); th.join(); return dict(err=str(e)[:80])
    stop.set(); th.join(); wall = time.time()-t0; c1, f1 = cpu_ticks()
    t = r['timings']; dn, da = t.get('draft_n',0), t.get('draft_n_accepted',0); n = t['predicted_n']; passes = max(n - da, 1)
    if name == 'answer' and seed == SEEDS[0]: open(f'{B}/logs/{label}.answer.txt','w').write((r['choices'][0]['message'].get('content') or ''))
    return dict(n=n, ms=t['predicted_ms'], passes=passes, dn=dn, da=da, pn=t['prompt_n'], pms=t['prompt_ms'], gb=sum(busy)/max(len(busy),1), cpu=(c1-c0)/os.sysconf('SC_CLK_TCK')/wall*100, flt=f1-f0, fin=r['choices'][0]['finish_reason'])
for name in wl:
    rs = [one(name, s) for s in (SEEDS[:1] if name.startswith('deep') else SEEDS)]; bad = [x for x in rs if 'err' in x]
    if bad:
        print(f"{label:28s} {name:7s} FAILED {bad[0]['err']}", flush=True); rows.append((label,name,'FAILED',bad[0]['err'])); continue
    S = lambda k: sum(x[k] for x in rs)
    tps = S('n')/S('ms')*1000; mspp = S('ms')/S('passes'); L = S('n')/S('passes'); acc = S('da')/max(S('dn'),1); pre = S('pn')/S('pms')*1000
    vleft = 16304 - int(open(vr).read())//1048576
    print(f"{label:28s} {name:7s} decode {tps:6.1f} tok/s | {mspp:5.1f} ms/pass x {L:.2f} tok/pass (acc {acc:.2f}) | prefill {rs[0]['pn']:6d} @ {pre:5.0f}/s | gpu {S('gb')/len(rs):3.0f}% cpu {S('cpu')/len(rs):4.0f}% | vram left {vleft} | seeds {len(rs)} [{' '.join(f'{x['n']/x['ms']*1000:.0f}' for x in rs)}] {rs[0]['fin']}", flush=True)
    rows.append((label,name,f"{tps:.1f}",f"{mspp:.2f}",f"{L:.2f}",f"{acc:.2f}",rs[0]['pn'],f"{pre:.0f}",f"{S('gb')/len(rs):.0f}",f"{S('cpu')/len(rs):.0f}",S('flt'),vleft,S('n'),time.strftime('%H:%M:%S'),len(rs)))
with open(f'{B}/results.tsv','a') as fh:
    for row in rows: fh.write('\t'.join(map(str,row))+'\n')
