# AP256 — Self-verify cascade notebook

Open `notebooks/82_self_verify_confusion_offline.ipynb` using the repository `.venv`
kernel and Run All from a clean kernel, from either repo root or `notebooks/`.
No model API, downloads, external dataset, or credentials are needed.

This is the **Way B self-verify cascade** UI for AP207, not Verify of a chain
(AP125 / Notebook 60). It calls the existing `run_example()` once and presents its
matrix, reached-tier known/unknown denominators, independently graded final
outcomes, call counts, and cumulative synthetic latency. It never implements
scoring or dispatch rules. Fixture, execution, and oracle hashes are separate.
The fixture is fixed (seed null), and independent grades attach post-execution.

Edit `TIER`, `VERDICT`, `CORRECTNESS` in the filter cell and rerun **only that
cell**. `None` means all; unmatched strings produce an empty table. Filters use
cached verification events, with a trace of **all steps of matching cases** to
retain escalation context. Pro has no verification event and therefore a Pro
event filter is empty; Pro calls remain visible in traces and accounting.
No ipywidgets dependency is required. Selected rows default to `not_reviewed`;
this is not a human review interface or a persisted review decision.

The two stacked count charts retain unknown independently from incorrect; the
third chart separates generate/verify latency in synthetic seconds. Event totals
are 8 local and 6 Flash, not 14 distinct cases. Final correctness is 3 correct,
3 incorrect, 2 unknown (known denominator 6 of 8); no unknown is scored wrong.
Calls: local 8+8, Flash 6+6, Pro 2+0; synthetic cumulative latency 48 seconds.
Unknown cost and usage stay `null`, not zero. These figures are fixture checks,
**not self-verify evaluation on val, held-out quality, real latency, or savings**.

Regression checks:

```sh
.venv/bin/python -m pytest tests/test_self_verify_confusion_notebook.py tests/test_self_verify_confusion_offline.py -q
git diff --check
```

Tests include cached oracle parity, unknown preservation, filter emptiness and
mutation isolation, socket blocking during in-process replay, and clean-kernel
execution with saved table and PNG outputs. The kernel test needs local Jupyter
transport; it does not call model services.
