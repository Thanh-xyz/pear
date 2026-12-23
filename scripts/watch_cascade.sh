#!/usr/bin/env bash
# Objective progress watcher: writes ledger counters to a file every 30s.
# Reads the ledger strictly read-only so it can never touch the running job.
set -u
JOB=data/responses/resumable-labels-cascade-v1/ledger.sqlite
OUT=data/processed/audits/2026-12-15/label-collection-continuous/cascade-watch.log
ROOT=/home/thanh/Documents/1.Projects/Nlp-project
cd "$ROOT" || exit 1

for _ in $(seq 1 1440); do            # 12h cap
  running=no
  pgrep -f "scripts/run_cascade.py" >/dev/null 2>&1 && running=yes
  stamp=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  counts=$(.venv/bin/python - "$JOB" <<'PY' 2>/dev/null
import sqlite3, sys, json
try:
    c = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro&immutable=1", uri=True)
    slots = dict(c.execute("select status,count(*) from slots group by status"))
    http = c.execute("select count(*) from http").fetchone()[0]
    nb = c.execute("select value from meta where key='not_before'").fetchone()
    print(json.dumps({"slots": slots, "http": http,
                      "not_before": json.loads(nb[0]) if nb else None}))
except Exception as exc:
    print(json.dumps({"error": str(exc)}))
PY
)
  echo "$stamp running=$running $counts" >> "$OUT"
  [ "$running" = "no" ] && echo "$stamp DRIVER_GONE" >> "$OUT" && break
  sleep 30
done
