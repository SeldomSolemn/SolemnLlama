#!/usr/bin/env python3
"""batchcurve.py <label>   Time of one pass of the main model over N new tokens, for small N (what a draft check costs).
Sends raw N-token prompts to /completion on port 8091 with the cache off and reads prompt_ms. Median of 5 different texts."""
import json, sys, os, statistics, urllib.request
B = os.path.dirname(os.path.abspath(__file__)); BASE = 'http://127.0.0.1:8091'
def post(path, body):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600))
text = open(os.path.join(os.environ.get('LLAMA_CPP_SRC', os.path.expanduser('~/src/llama.cpp')), 'src/llama-context.cpp')).read()
toks = post('/tokenize', {'content': text[:60000]})['tokens']
NS = [int(x) for x in os.environ.get('NS', '1,2,3,4,5,6,7,8,9,10,12,14,16,17,20,24,32,48,64,128,256,512').split(',')]
out = {}
post('/completion', {'prompt': toks[:64], 'n_predict': 1, 'cache_prompt': False, 'temperature': 0})  # warm up
for n in NS:
    ms = []
    for rep in range(5):
        off = 1000 + rep * 997 + n * 13
        r = post('/completion', {'prompt': toks[off:off + n], 'n_predict': 1, 'cache_prompt': False, 'temperature': 0})
        t = r['timings']
        if t['prompt_n'] != n:
            print(f'  N={n}: server processed {t["prompt_n"]} tokens, skipped'); continue
        ms.append(t['prompt_ms'])
    if ms:
        med = statistics.median(ms); out[n] = med
        print(f'{sys.argv[1]:22s} N={n:4d}  {med:7.1f} ms/pass  {med/n:6.2f} ms/token  ({n/med*1000:6.0f} tok/s)  min {min(ms):.1f} max {max(ms):.1f}', flush=True)
json.dump(out, open(f'{B}/logs/curve_{sys.argv[1]}.json', 'w'))
