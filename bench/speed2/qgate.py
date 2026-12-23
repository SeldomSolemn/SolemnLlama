#!/usr/bin/env python3
"""Quality gates for a running test server. Standard library only.

  qgate.py run <label> [--port 8097] [--maxch N]   -> logs/gate_<label>.json
  qgate.py cmp <a> <b>                             -> one line per gate, comparing two saved runs
  qgate.py show <label>                            -> the gates that need no second run

Gates:
  paired   next-token top-20 log-probabilities at 39 fixed contexts (700 to 190,000 characters of code and prose),
           raw completion, no sampling. Two builds are compared token by token: top-1 agreement, the change of the
           top-1 log-probability, and KL over the top 20. This is validate.py of bench/, with a port argument.
  greedy   temperature-0 chat completions. Reports where the text of two runs first differs. Greedy text is known to
           part after a few hundred characters between correct builds (docs/notes.md), so this is context, not a
           pass/fail gate.
  tools    eight requests that must produce a tool call with the right name and valid arguments, and two that must not.
  split    the thinking split: reasoning_content and content both present, no thinking tags in content.
  accept   draft acceptance of the greedy and tool requests, from the server's timings.
"""
import json, math, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.expanduser('~/src/llama-final/src/')   # a frozen tree, so the text never changes

def texts():
    code = ''.join(open(SRC + f).read() for f in ('llama-graph.cpp', 'llama-context.cpp', 'llama-kv-cache.cpp'))
    prose = ''.join(open('/usr/share/licenses/spdx/' + f).read() for f in ('GPL-3.0-only.txt', 'LGPL-2.1-only.txt', 'MPL-2.0.txt', 'Apache-2.0.txt'))
    py = open('/usr/lib/python3.14/argparse.py').read()
    out = []
    for name, text in (('code', code), ('prose', prose), ('py', py)):
        for nch in (700, 1800, 3500, 7000, 14000, 28000):
            for off in (0, 5003):
                if off + nch <= len(text): out.append((f'{name}-{nch}-{off}', text[off:off + nch]))
    for nch in (56000, 105000, 190000):
        out.append((f'deep-{nch}', code[1000:1000 + nch]))
    return out

TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file from disk",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "get_weather", "description": "Current weather for a city",
     "parameters": {"type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string", "enum": ["c", "f"]}}, "required": ["city"]}}},
    {"type": "function", "function": {"name": "run_sql", "description": "Run a read-only SQL query on the orders database",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "set_timer", "description": "Start a countdown timer",
     "parameters": {"type": "object", "properties": {"minutes": {"type": "integer"}, "label": {"type": "string"}}, "required": ["minutes"]}}},
]
# (prompt, expected tool or None, check of the arguments)
TOOL_CASES = [
    ("Use the read_file tool to read /etc/hostname.", "read_file", lambda a: a.get("path") == "/etc/hostname"),
    ("What's the weather in Lisbon right now, in celsius?", "get_weather", lambda a: "lisbon" in a.get("city", "").lower()),
    ("Set a 12 minute timer called pasta.", "set_timer", lambda a: a.get("minutes") == 12),
    ("How many orders were placed yesterday? Look it up in the database.", "run_sql", lambda a: "select" in a.get("query", "").lower()),
    ("Open the file ~/notes/todo.md and tell me what's in it.", "read_file", lambda a: "todo.md" in a.get("path", "")),
    ("Is it raining in Osaka?", "get_weather", lambda a: "osaka" in a.get("city", "").lower()),
    ("Start a timer for half an hour.", "set_timer", lambda a: a.get("minutes") == 30),
    ("Read /var/log/pacman.log and /etc/os-release for me.", "read_file", lambda a: a.get("path") in ("/var/log/pacman.log", "/etc/os-release")),
    ("What is 17 * 23? Answer with just the number.", None, None),
    ("Explain in two sentences what a mutex is.", None, None),
]
GREEDY = [
    ("think", "Three friends split a bill of 187.50 so that Ana pays twice what Ben pays and Cy pays 12.50 more than Ben. Work out what each pays, then check the result."),
    ("code", "Write a Python function that parses an ISO 8601 duration such as P3DT4H5M into seconds, with tests."),
    ("chat", "What's a good way to get better at cooking weeknight dinners? Give me a few tips."),
    ("logic", "A farmer has 17 sheep and all but 9 run away. How many are left? Then: if each remaining sheep eats 2 kg of hay a day, how much hay for a week?"),
    ("prose", "Write a six-sentence description of a harbour town at dawn."),
    ("math", "Find all integer solutions of x^2 - 5x + 6 = 0 and of x^2 + x + 1 = 0, and explain."),
]

def post(port, path, body, timeout=900):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req, timeout=timeout))

def run(label, port, maxch):
    res = dict(paired={}, greedy={}, tools=[], draft=[0, 0])
    def acc(r):
        t = r.get('timings', {}); res['draft'][0] += t.get('draft_n', 0); res['draft'][1] += t.get('draft_n_accepted', 0)
    for name, text in texts():
        if maxch and len(text) > maxch: continue
        r = post(port, '/completion', dict(prompt=text, n_predict=1, n_probs=20, temperature=0, cache_prompt=False, seed=1))
        cp = r['completion_probabilities'][0]; top = cp.get('top_logprobs') or cp.get('top_probs')
        res['paired'][name] = dict(n=r['tokens_evaluated'], top=[(t['id'], t.get('logprob', math.log(max(t.get('prob', 1e-30), 1e-30)))) for t in top])
    for name, text in GREEDY:
        r = post(port, '/v1/chat/completions', dict(messages=[{'role': 'user', 'content': text}], max_tokens=700, temperature=0, seed=1, stream=False, cache_prompt=False))
        m = r['choices'][0]['message']; acc(r)
        res['greedy'][name] = dict(reasoning=m.get('reasoning_content') or '', content=m.get('content') or '', finish=r['choices'][0]['finish_reason'])
    for text, want, check in TOOL_CASES:
        r = post(port, '/v1/chat/completions', dict(messages=[{'role': 'user', 'content': text}], tools=TOOLS, max_tokens=1200, seed=1, stream=False, cache_prompt=False))
        m = r['choices'][0]['message']; acc(r); tc = m.get('tool_calls') or []
        ok = False; why = ''
        try:
            if want is None:
                ok = not tc and bool((m.get('content') or '').strip()); why = '' if ok else 'unexpected tool call or empty answer'
            else:
                ok = bool(tc) and tc[0]['function']['name'] == want and bool(check(json.loads(tc[0]['function']['arguments'])))
                why = '' if ok else (json.dumps(tc)[:200] if tc else 'no tool call: ' + (m.get('content') or '')[:120])
        except Exception as e:
            why = f'bad arguments: {e}'
        res['tools'].append(dict(prompt=text, ok=ok, why=why, reasoning=len(m.get('reasoning_content') or ''), content=m.get('content') or '',
                                 leak=bool(re.search(r'</?think>|<tool_call>|</tool_call>', m.get('content') or ''))))
    json.dump(res, open(f'{HERE}/logs/gate_{label}.json', 'w'))
    show(label)

def show(label):
    r = json.load(open(f'{HERE}/logs/gate_{label}.json'))
    t = r['tools']; bad = [x for x in t if not x['ok']]
    print(f"{label}: tools {len(t) - len(bad)}/{len(t)} ok" + ''.join(f"\n    FAIL {x['prompt'][:50]!r}: {x['why']}" for x in bad))
    g = r['greedy']
    split_ok = sum(1 for v in g.values() if v['reasoning'].strip() and (v['content'].strip() or v['finish'] == 'length') and not re.search(r'</?think>', v['content']))
    leaks = sum(x['leak'] for x in t)
    print(f"{label}: thinking split {split_ok}/{len(g)} greedy requests have reasoning and content apart, no tags in content; "
          f"{sum(1 for x in t if x['reasoning'])}/{len(t)} tool requests carry reasoning; tag leaks {leaks}")
    d = r['draft']
    print(f"{label}: draft acceptance {d[1]}/{d[0]} = {d[1] / max(d[0], 1):.3f}; paired contexts saved {len(r['paired'])} ({sum(v['n'] for v in r['paired'].values())} tokens)")

def cmp(a_l, b_l):
    A = json.load(open(f'{HERE}/logs/gate_{a_l}.json')); B = json.load(open(f'{HERE}/logs/gate_{b_l}.json'))
    a, b = A['paired'], B['paired']; agree = 0; d1 = []; kls = []; worst = []
    for k in a:
        if k not in b: continue
        ta = {int(i): v for i, v in a[k]['top']}; tb = {int(i): v for i, v in b[k]['top']}
        ia, ib = a[k]['top'][0][0], b[k]['top'][0][0]; agree += ia == ib
        d1.append(abs(a[k]['top'][0][1] - tb.get(ia, -30)))
        kl = sum(math.exp(la) * (la - tb.get(i, la - 5)) for i, la in ta.items()); kls.append(kl); worst.append((kl, k, a[k]['n']))
    worst.sort(reverse=True)
    print(f"paired {a_l} vs {b_l}: top-1 agree {agree}/{len(d1)}; |d logprob(top1)| mean {sum(d1) / len(d1):.5f} max {max(d1):.5f}; "
          f"KL(top20) mean {sum(kls) / len(kls):.6f} max {max(kls):.6f}; worst {[(k, n, round(v, 5)) for v, k, n in worst[:3]]}")
    for k in A['greedy']:
        if k not in B['greedy']: continue
        x = A['greedy'][k]['reasoning'] + '\x00' + A['greedy'][k]['content']; y = B['greedy'][k]['reasoning'] + '\x00' + B['greedy'][k]['content']
        n = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        print(f"greedy {k:6s}: {'identical' if x == y else f'first difference at character {n}'} (lengths {len(x)} and {len(y)})")

if __name__ == '__main__':
    arg = sys.argv[1:]
    port = int(arg[arg.index('--port') + 1]) if '--port' in arg else 8097
    maxch = int(arg[arg.index('--maxch') + 1]) if '--maxch' in arg else 0
    if arg[0] == 'run': run(arg[1], port, maxch)
    elif arg[0] == 'show': show(arg[1])
    else: cmp(arg[1], arg[2])
