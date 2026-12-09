---
name: codex-worker-dispatch
description: >-
  Use this skill whenever the Antigravity CLI session acts as Coordinator and needs
  to automatically route a natural-language user request to the right workspace skills
  and specialized Codex-API workers (up to 3 concurrent workers via scripts/run_worker.py),
  enforce file ownership, collect templates_delta, and integrate verified results.
---

# Codex-API Worker Coordination Runbook (Antigravity Coordinator)

Use this runbook so every Antigravity CLI session in this repository can automatically
coordinate specialized external-API workers while preserving all rules in `AGENTS.md`,
`docs/WORKFLOW.md`, and `docs/AGENT_TEAM.md`.

## 1. When to Activate

Activate this skill when:
- The user sends a natural-language request involving specialized engineering, data,
  math review, notebook analysis, research, QA review, or report drafting.
- A task benefits from parallel independent workers (max **3** concurrent) or an
  independent read-only reviewer (`qa_reviewer` / `math_reviewer`).

Skip delegation (handle directly as Coordinator) when:
- The request is a quick 1–2 step question, status check, or simple tracking/template update.

## 2. Automatic Natural-Language Routing

Before dispatching, inspect available roles/skills or get a deterministic routing plan offline:

```bash
python3 scripts/run_worker.py --catalog
python3 scripts/run_worker.py --route "<user natural-language request>"
```

Default intent-to-role mapping (roles live in `.codex/agents/*.toml`):
- **Data source / HF / manifest / revision / license / snapshot** → `source_curator` (writer)
- **Pandas / schema / dedup / grouped split / data pipeline** → `data_engineer` (writer)
- **Math problem / gold answer / solution / LaTeX / grader audit** → `math_reviewer` (hard read-only)
- **API client / prompt / retry / parser / router / collector code** → `model_engineer` (writer)
- **Charts / tables / EDA / `.ipynb` creation & Run All** → `notebook_analyst` (writer)
- **Bug hunt / regression / leakage / test gaps / independent QA** → `qa_reviewer` (hard read-only)
- **Papers / API docs / dataset cards / literature notes** → `research_reader` (read-only / notes)
- **Evidence-based report drafting** → `report_writer` (writer, single report file)
- **Adding/editing Antigravity skills, rules, hooks, MCP** → activate built-in `agy-customizations` skill

Always announce briefly (1–2 lines) which skill(s) and worker role(s) you selected before running them.

## 3. Configuration & Security Boundaries

- Worker credentials live **only** in `.env` (`WORKER_API_KEY`, `WORKER_BASE_URL`,
  `WORKER_MODEL`, `WORKER_REVIEW_MODEL`, `WORKER_WIRE_API`, `WORKER_HEADERS_JSON`).
- **Execution backend (`--backend auto`):** Automatically prefers the official `codex` CLI
  (`codex exec` with an ephemeral `0600` `CODEX_HOME/config.toml` that is deleted on exit)
  whenever `codex` is on `PATH` (e.g., `$HOME/local/bin/codex`), and falls back to the
  direct HTTP backend only if `codex` is unavailable. Many providers (such as
  `api.xingchiapi.com`) require an official coding client and reject raw HTTP scripts with
  `403 client_not_allowed`.
- **Operational tuning:** Keep each `codex_exec` worker prompt focused (1–2 target files
  per task, `--timeout 180` to `300`), and reduce concurrency to 1–2 if the external
  provider reports `Too many pending requests`.
- Verify config presence safely (redacted, zero live calls):
  ```bash
  python3 scripts/run_worker.py --check-config
  ```
- **Never** print `.env`, dump environment variables, or copy tokens into `.env.example`,
  `.codex/`, logs, notebooks, or reports.
- External worker models are strictly for **agent engineering/review/drafting** — never mix
  them into the 3-tier NLP project inference/labeling pipeline (Local / Flash / Pro).

## 4. Dispatching Workers (Max 3 Concurrent)

1. Assign non-overlapping `allowed_write_paths` (one writer per file). Never grant
   coordinator-owned files (`AGENTS.md`, `.codex/**`, `docs/templates/{README,progress,next-steps}.md`,
   `docs/templates/weeks/**`) to any worker.
2. Save each worker's artifacts under a dedicated run directory:
   `data/processed/audits/YYYY-MM-DD/<run-id>/workers/<task_id>/`.
3. Run up to **3 independent workers in parallel** using background `run_command` calls:

```bash
# Example: writer worker
python3 scripts/run_worker.py \
  --task-id TASK-01-FIX \
  --role model_engineer \
  --objective "Fix parser edge case X and add unit tests in tests/test_x.py" \
  --allow-write src/x.py \
  --allow-write tests/test_x.py \
  --allow-check-commands \
  --output-dir data/processed/audits/YYYY-MM-DD/<run-id>/workers/TASK-01-FIX

# Example: independent read-only reviewer
python3 scripts/run_worker.py \
  --task-id TASK-01-QA \
  --role qa_reviewer \
  --objective "Independently review changes in src/x.py and tests/test_x.py for regressions and gaps" \
  --context-file src/x.py \
  --allow-check-commands \
  --output-dir data/processed/audits/YYYY-MM-DD/<run-id>/workers/TASK-01-QA
```

## 5. Integration & Mandatory Closeout

1. Read each worker's `result.json` and `result.md` (including `templates_delta` and `files_written`).
2. Verify diffs, hashes, and tests yourself (`git diff --check`, targeted tests).
3. As Coordinator (sole writer of shared tracking), immediately update `docs/templates/progress.md`,
   `docs/templates/next-steps.md`, relevant `docs/templates/weeks/weekXX.md`, and generate a report
   via `src.reporting.new_report_run` when closing a run.
4. Distinguish clearly between verified offline checks and unverified live API/runtime claims.
