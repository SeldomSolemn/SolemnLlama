#!/usr/bin/env python3
# appbench.py PORT LABEL [TEMP]: app-shaped requests (stream, system prompt, tools); server-side sampling unless TEMP given
import json, sys, time, urllib.request
port, label = sys.argv[1], sys.argv[2]
temp = float(sys.argv[3]) if len(sys.argv) > 3 else None
tools=[{"type":"function","function":{"name":"web_search","description":"Search the web","parameters":{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}}},
       {"type":"function","function":{"name":"run_code","description":"Run Python code","parameters":{"type":"object","properties":{"code":{"type":"string"}},"required":["code"]}}}]
system="You are a helpful assistant in a private chat app. Answer clearly and concisely. Use tools only when needed."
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
prompts=[("chat","What's a good way to get better at cooking weeknight dinners? Give me a few tips."),
         ("chat","Explain how a heat pump works, simply."),
         ("chat","I'm thinking about getting into 3D printing figures. What should I know before I start?"),
         ("code","Write a Python function that parses an nginx access log line into a dict, with a short docstring and two example calls."),
         ("code","Refactor this function to be clearer, add type hints, and return the full updated code:\n\n"+CODE_IN)]
def run(q):
    p={"messages":[{"role":"system","content":system},{"role":"user","content":q}],"stream":True,"stream_options":{"include_usage":True},"max_tokens":600,"return_progress":True,"tools":tools}
    if temp is not None: p["temperature"]=temp
    req=urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",data=json.dumps(p).encode(),headers={"Content-Type":"application/json"})
    t=None
    with urllib.request.urlopen(req, timeout=300) as r:
        for line in r:
            line=line.decode().strip()
            if line.startswith("data:") and line!="data: [DONE]":
                d=json.loads(line[5:])
                if d.get("timings"): t=d["timings"]
    return t
run("Say hi.")
res={"chat":[], "code":[]}; acc=[0,0]
for kind,q in prompts:
    t=run(q)
    res[kind].append((t["predicted_n"], t["predicted_ms"]))
    acc[0]+=t.get("draft_n_accepted",0) or 0; acc[1]+=t.get("draft_n",0) or 0
    print(f"  {label:28s} {kind} {t['predicted_n']:4d} tok @ {t['predicted_per_second']:6.1f} tok/s  drafts {t.get('draft_n_accepted',0)}/{t.get('draft_n',0)}", flush=True)
def rate(v): return sum(n for n,_ in v)/ (sum(ms for _,ms in v)/1000)
print(f"RESULT\t{label}\tchat {rate(res['chat']):.1f}\tcode {rate(res['code']):.1f}\taccept {acc[0]}/{acc[1]} = {(acc[0]/acc[1] if acc[1] else 0):.2f}", flush=True)
