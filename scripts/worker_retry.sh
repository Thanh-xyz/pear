#!/usr/bin/env bash
# Keep detached workers alive across provider 503 storms.
#
# The Codex provider returns "Service temporarily unavailable" in bursts. Each
# `opencode run` gives up after ~11 internal retries, but the session survives,
# so `--session <id> --continue` resumes the same work. This loop does that
# automatically instead of making the coordinator poll by hand.
#
# Usage: worker_retry.sh T31:ses_xxx T32:ses_yyy ...
set -u
ROOT=/home/thanh/Documents/1.Projects/Nlp-project
cd "$ROOT" || exit 1
TASKS=${TASKS_DIR:-data/processed/audits/2026-12-15/coord-tasks}
LOG=$TASKS/worker-retry.log
MODEL=${WORKER_MODEL:-codex/gpt-6.3-astra#high}
MAX_ROUNDS=${MAX_ROUNDS:-30}
SLEEP=${RETRY_SLEEP:-120}

have_verdict() {   # a real answer is already on disk -> stop touching this task
  .venv/bin/python - "$1" <<'PY'
import json, sys, pathlib
task = sys.argv[1]
for name in ("run.json", "run2.json", "run3.json"):
    p = pathlib.Path("data/processed/audits/2026-12-15/coord-tasks") / task / name
    if not p.is_file():
        continue
    for line in p.read_text(errors="replace").splitlines():
        if '"verdict"' in line:
            sys.exit(0)
sys.exit(1)
PY
}

alive() {          # exact match on the task's session id, never the shell line
  ps -eo cmd | grep -q "^opencode run.*$1" && return 0 || return 1
}

for round in $(seq 1 "$MAX_ROUNDS"); do
  pending=0
  for spec in "$@"; do
    task=${spec%%:*}
    session=${spec##*:}
    if have_verdict "$task"; then continue; fi
    if alive "$session"; then pending=$((pending+1)); continue; fi
    echo "$(date -u +%FT%TZ) restart $task session=$session round=$round" >> "$LOG"
    setsid nohup opencode run --session "$session" --continue --format json \
      "Tiep tuc dung nhiem vu trong brief. Tra ve JSON ket qua cuoi cung: task_id, role, status, verdict, summary_vi, proposal_vi, files_changed, evidence, risks, next_step_vi, templates_delta." \
      > "$TASKS/$task/run$round.json" 2>&1 < /dev/null &
    pending=$((pending+1))
  done
  echo "$(date -u +%FT%TZ) round=$round pending=$pending" >> "$LOG"
  [ "$pending" -eq 0 ] && echo "$(date -u +%FT%TZ) ALL DONE" >> "$LOG" && exit 0
  sleep "$SLEEP"
done
echo "$(date -u +%FT%TZ) GAVE UP after $MAX_ROUNDS rounds" >> "$LOG"
exit 1
