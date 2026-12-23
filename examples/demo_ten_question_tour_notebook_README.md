# Ten-question offline rehearsal (AP693)

Open `notebooks/demo_ten_question_tour_offline.ipynb` using the repo `.venv`
kernel and Run All. Run from repository root or `notebooks/`. No server, SDK,
model download or live API is needed. This wraps AP118 `run_tour`; it does not
duplicate AP689's multi-turn SDK workflow or modify the helper/application.

Both full and hint allocate their own fresh in-memory cache/store. Each displays
all 10 IDs, editorial difficulty (3/4/3), synthetic tier badge, cached flag,
generator delta, question hash and trace containing only step/tier. Request,
hit and generator totals reconcile against turns before rendering. IDs 01/10
must share a question hash: first generates, last hits without generation.

Provider USD cost and ms latency remain **unknown**; in-process time is not a
provider measurement. There are no quality claims: synthetic fixtures are
`not_reviewed`, and this is neither video evidence nor mathematical evaluation.
No random sampling is used. Source SHA-256 values are displayed in the notebook.

Verification (repo root):

```sh
.venv/bin/python -m pytest tests/test_demo_ten_question_tour_notebook.py tests/test_demo_tour_offline.py -q
git diff --check
```

The notebook test discards execution state, starts a fresh kernel with network,
server and model-import guards, reads the actual HTML tables, compares every
turn with AP118 manifests and saved output, checks trace-content absence, and
rejects cached/count/trace mutations. These are writer checks; independent
review and week06 checklist updates remain the coordinator's responsibility.
