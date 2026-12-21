#!/usr/bin/env python3
"""check.py [port]   Does the server on the port (default 8091) still behave the way Disconnect needs?
Thinking and answer come apart, with and without streaming; tool calls come back parsed and the conversation goes on after
the tool result; the thinking levels are the ones the gateway expects; a follow-up turn reuses the cache."""
import json, sys, urllib.request, urllib.error

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8091
BASE = f'http://127.0.0.1:{PORT}'
fails = []

def post(path, body, timeout=900):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        return {'http_error': e.code, 'body': e.read().decode('utf-8', 'replace')[:300]}

def check(name, ok, detail=''):
    print(('pass  ' if ok else 'FAIL  ') + name + (f'  [{detail}]' if detail else ''), flush=True)
    if not ok:
        fails.append(name)

MARKS = ('<|', 'to=self', 'to=user', 'to=commentary', '<atem:', '</atem:')
clean = lambda s: not any(m in (s or '') for m in MARKS)
TOOLS = [{'type': 'function', 'function': {'name': 'web_search', 'description': 'Search the web.', 'parameters': {'type': 'object', 'properties': {'query': {'type': 'string', 'description': 'search terms'}, 'count': {'type': 'integer'}}, 'required': ['query']}}},
         {'type': 'function', 'function': {'name': 'run_code', 'description': 'Run Python code and return what it prints.', 'parameters': {'type': 'object', 'properties': {'code': {'type': 'string'}}, 'required': ['code']}}}]

# 1. thinking levels the template offers
caps = json.load(urllib.request.urlopen(BASE + '/props')).get('chat_template_caps', {})
check('thinking levels are low/medium/high/xhigh', caps.get('reasoning_effort_levels') == ['low', 'medium', 'high', 'xhigh'], str(caps.get('reasoning_effort_levels')))
check('levels refused are minimal and max', sorted(caps.get('reasoning_effort_rejected') or []) == ['max', 'minimal'], str(caps.get('reasoning_effort_rejected')))

# 2. thinking and answer apart, not streamed
q = [{'role': 'user', 'content': 'A train leaves at 14:10 and arrives at 17:45, with a 25-minute stop on the way. How long is it actually moving? Answer in one sentence.'}]
r = post('/v1/chat/completions', {'messages': q, 'max_tokens': 1200, 'reasoning_effort': 'low', 'seed': 3})
m = r.get('choices', [{}])[0].get('message', {})
rc, c = m.get('reasoning_content') or '', m.get('content') or ''
check('not streamed: thinking and answer both present', bool(rc) and bool(c), f'{len(rc)}/{len(c)} chars')
check('not streamed: no markup left in either', clean(rc) and clean(c))
check('not streamed: the answer is right (3 hours 10 minutes)', '3 hours' in c and '10 min' in c, c[:120])
t = r.get('timings', {})
print(f"      speed {t.get('predicted_per_second', 0):.1f} tok/s, drafted {t.get('draft_n', 0)}, accepted {t.get('draft_n_accepted', 0)}")

# 3. the same, streamed: thinking deltas come first, then answer deltas
req = urllib.request.Request(BASE + '/v1/chat/completions', json.dumps({'messages': q, 'max_tokens': 1200, 'reasoning_effort': 'low', 'seed': 3, 'stream': True}).encode(), {'Content-Type': 'application/json'})
order = []; srcs = {'r': '', 'c': ''}
for line in urllib.request.urlopen(req, timeout=900):
    line = line.decode().strip()
    if not line.startswith('data: ') or line == 'data: [DONE]':
        continue
    d = (json.loads(line[6:]).get('choices') or [{}])[0].get('delta', {})
    for k, key in (('r', 'reasoning_content'), ('c', 'content')):
        if d.get(key):
            srcs[k] += d[key]
            if not order or order[-1] != k:
                order.append(k)
check('streamed: thinking first, then the answer, each in one run', order == ['r', 'c'], '>'.join(order))
check('streamed: no markup left in either', clean(srcs['r']) and clean(srcs['c']))
check('streamed: the answer is right', '3 hours' in srcs['c'] and '10 min' in srcs['c'], srcs['c'][:120])

# 4. a tool call, the way the gateway sends it back, and the answer after the tool result
msgs = [{'role': 'system', 'content': 'You are a helpful assistant.'}, {'role': 'user', 'content': 'Use run_code to compute the sum of the squares of the numbers 1 to 100, then tell me the result.'}]
r = post('/v1/chat/completions', {'messages': msgs, 'tools': TOOLS, 'max_tokens': 1500, 'reasoning_effort': 'low', 'seed': 5})
m = r.get('choices', [{}])[0].get('message', {})
calls = m.get('tool_calls') or []
ok = len(calls) >= 1 and calls[0].get('function', {}).get('name') == 'run_code'
args = None
try:
    args = json.loads(calls[0]['function']['arguments']) if ok else None
except Exception:
    pass
check('tool call: run_code is called, finish_reason tool_calls', ok and r['choices'][0].get('finish_reason') == 'tool_calls', json.dumps(calls)[:200])
check('tool call: arguments are valid JSON with the code', isinstance(args, dict) and isinstance(args.get('code'), str) and bool(args.get('code')), str(args)[:120])
check('tool call: no markup left in thinking or text', clean(m.get('reasoning_content')) and clean(m.get('content')))
t1 = r.get('timings', {})
if ok:
    back = {'role': 'assistant', 'content': m.get('content') or '', 'tool_calls': [{'id': calls[0].get('id') or 'call1', 'type': 'function', 'function': {'name': 'run_code', 'arguments': calls[0]['function']['arguments']}}]}
    msgs2 = msgs + [back, {'role': 'tool', 'tool_call_id': back['tool_calls'][0]['id'], 'content': '338350'}]
    r2 = post('/v1/chat/completions', {'messages': msgs2, 'tools': TOOLS, 'max_tokens': 1500, 'reasoning_effort': 'low', 'seed': 5})
    m2 = r2.get('choices', [{}])[0].get('message', {})
    c2 = (m2.get('content') or '').replace(',', '').replace('\u202f', '').replace(' ', '')
    check('after the tool result: the answer uses it (338350)', '338350' in c2 and not m2.get('tool_calls'), (m2.get('content') or '')[:120])
    check('after the tool result: no markup left', clean(m2.get('reasoning_content')) and clean(m2.get('content')))
    t2 = r2.get('timings', {})
    check('after the tool result: the cache is reused', t2.get('cache_n', 0) > 0 and t2.get('prompt_n', 9999) < 200, f"read {t2.get('prompt_n')} of {t2.get('prompt_n', 0) + t2.get('cache_n', 0)}")
    # 5. a follow-up turn
    msgs3 = msgs2 + [{'role': 'assistant', 'content': m2.get('content') or ''}, {'role': 'user', 'content': 'And what is the square root of that, to two decimals? No tools this time.'}]
    r3 = post('/v1/chat/completions', {'messages': msgs3, 'tools': TOOLS, 'max_tokens': 1500, 'reasoning_effort': 'low', 'seed': 5})
    m3 = r3.get('choices', [{}])[0].get('message', {}); t3 = r3.get('timings', {})
    check('follow-up turn: the cache is reused', t3.get('cache_n', 0) > 0 and t3.get('prompt_n', 9999) < 200, f"read {t3.get('prompt_n')} of {t3.get('prompt_n', 0) + t3.get('cache_n', 0)}")
    check('follow-up turn: answers (581.68) with no markup', '581.6' in (m3.get('content') or '') and clean(m3.get('content')), (m3.get('content') or '')[:120])

# 6. a level the template refuses is refused by the server (the gateway translates it before sending)
r = post('/v1/chat/completions', {'messages': q, 'max_tokens': 20, 'reasoning_effort': 'max'})
check('level "max" is refused with 400', r.get('http_error') == 400, str(r)[:100])

# 7. the level changes how long it thinks
n = {}
for lvl in ('low', 'xhigh'):
    r = post('/v1/chat/completions', {'messages': [{'role': 'user', 'content': 'Three friends split a bill of 87.60 so that Ana pays twice what Ben pays and Cy pays 6 more than Ben. What does each pay?'}], 'max_tokens': 3000, 'reasoning_effort': lvl, 'seed': 11})
    m = r.get('choices', [{}])[0].get('message', {})
    n[lvl] = len(m.get('reasoning_content') or '')
check('xhigh thinks longer than low', n['xhigh'] > n['low'] > 0, f"low {n['low']} chars, xhigh {n['xhigh']} chars")

print('\n' + ('ALL PASS' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)))
sys.exit(1 if fails else 0)
