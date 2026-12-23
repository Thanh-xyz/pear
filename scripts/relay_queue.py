"""Chạy tuần tự (1 worker) các brief bằng `codex exec` + gpt-6.1-sol. Key nằm trong ~/.codex/config.toml, không đụng tới."""
import subprocess, sys, time, json, pathlib, datetime
R = pathlib.Path(__file__).resolve().parents[1]
Q = R/"data/processed/audits/2026-12-20/relay-queue"
MODEL = "gpt-6.1-sol"
def git_dirty(): return subprocess.run(["git","status","--short"],cwd=R,capture_output=True,text=True).stdout.splitlines()
def wait_ram(min_mib=5000):
    # Chờ tới khi MemAvailable >= min_mib (tránh OOM khi chạy cùng cascade/Ollama).
    import time
    while True:
        for l in open('/proc/meminfo'):
            if l.startswith('MemAvailable:'):
                if int(l.split()[1]) // 1024 >= min_mib: return
        time.sleep(30)
def run(task):
    wait_ram()
    brief = (Q/"briefs"/f"{task}.md").read_text(); out = Q/"out"/f"{task}.last.txt"
    for attempt in range(1, 6):
        before = set(git_dirty()); t = time.time()
        p = subprocess.run(["codex","exec","-m",MODEL,"-c","model_reasoning_effort=\"medium\"","-s","workspace-write","-C",str(R),"--ephemeral","-o",str(out),"-"],
                           input=brief,capture_output=True,text=True,timeout=3600)
        blob = (p.stdout+p.stderr)[-3000:]
        rec = {"task":task,"attempt":attempt,"rc":p.returncode,"sec":round(time.time()-t),"new_dirty":sorted(set(git_dirty())-before),
               "when":datetime.datetime.now().isoformat(timespec="seconds")}
        (Q/"out"/f"{task}.log").write_text(blob)
        with open(Q/"out"/"queue.jsonl","a") as f: f.write(json.dumps(rec,ensure_ascii=False)+"\n")
        if p.returncode == 0: return True
        if any(k in blob for k in ("429","502","503","giới hạn","timed out")): time.sleep(min(60*attempt, 300)); continue
        return False
    return False
if __name__ == "__main__":
    for t in sys.argv[1:]: run(t)
