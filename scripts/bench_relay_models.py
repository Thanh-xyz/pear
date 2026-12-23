"""Bench nhanh các model của relay trong ~/.codex/config.toml. Key đọc tại chỗ, không in/ghi."""
import json, sys, time, urllib.request, pathlib, concurrent.futures as cf
try: import tomllib
except ImportError: import tomli as tomllib
C = tomllib.load(open(pathlib.Path.home()/'.codex/config.toml','rb'))['model_providers']['OpenAI']
BASE = C['base_url'].rstrip('/'); KEY = C['experimental_bearer_token']
TASKS = [("math", "Tính 17*23+45. Chỉ trả đúng một số, không giải thích.", "436"),
         ("word", "Hình chữ nhật có chu vi 30 và chiều dài hơn chiều rộng 3. Tính diện tích. Chỉ trả một số.", "54"),
         ("json", 'Trả đúng JSON một dòng {"ok":true,"n":7}, không thêm chữ nào.', '"n":7')]
import os
CHAT = os.environ.get("BENCH_CHAT") == "1"
def call(model, prompt):
    if CHAT: body = json.dumps({"model": model, "messages": [{"role":"user","content":prompt}], "max_tokens": 600}).encode()
    else: body = json.dumps({"model": model, "input": prompt, "max_output_tokens": 600}).encode()
    r = urllib.request.Request(BASE+('/chat/completions' if CHAT else '/responses'), body, {'Authorization':'Bearer '+KEY,'Content-Type':'application/json','User-Agent':'curl/8'})
    t = time.time()
    try:
        d = json.load(urllib.request.urlopen(r, timeout=90))
        if CHAT: txt = (d.get('choices') or [{}])[0].get('message',{}).get('content') or ""
        else: txt = "".join(c.get('text','') for o in d.get('output',[]) for c in (o.get('content') or []) if isinstance(c,dict))
        u = d.get('usage') or {}
        return time.time()-t, txt, (u.get('output_tokens') or u.get('completion_tokens')), None
    except Exception as e:
        return time.time()-t, "", None, f"{type(e).__name__}:{str(e)[:80]}"
def run(model):
    rows = []
    for name, p, want in TASKS:
        s, txt, tok, err = call(model, p)
        rows.append({"model":model,"task":name,"sec":round(s,2),"ok":want.replace(' ','') in txt.replace(' ',''),"out_tokens":tok,"err":err})
    return rows
if __name__ == "__main__":
    models = sys.argv[2:]; out = sys.argv[1]; res = []
    with cf.ThreadPoolExecutor(int(os.environ.get('BENCH_PAR','4'))) as ex:
        for rows in ex.map(run, models): res += rows
    json.dump(res, open(out,'w'), ensure_ascii=False, indent=1)
    import collections; agg = collections.defaultdict(list)
    for r in res: agg[r['model']].append(r)
    for m, rs in sorted(agg.items(), key=lambda kv: sum(r['sec'] for r in kv[1])):
        print(f"{m:22s} ok={sum(r['ok'] for r in rs)}/3 med={sorted(r['sec'] for r in rs)[1]:6.1f}s err={[r['err'] for r in rs if r['err']][:1]}")
