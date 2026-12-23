# AP700: snapshot-byte provenance walkthrough (offline)

Open [`../notebooks/llm_fewshot_snapshot_audit_offline.ipynb`](../notebooks/llm_fewshot_snapshot_audit_offline.ipynb)
and Run All from a clean Python kernel. The view module delegates every audit
rule to `eval.llm_router_examples.validate_examples` (AP054); it never imports
production examples, opens gold, builds a prompt or calls a router client.
Existing validator/router code is unchanged.

The deterministic fixture encodes exact UTF-8 JSONL bytes, sorted keys, compact
separators and final LF; no RNG (seed=None). The complete control snapshot has
7 rows: six selected train IDs, difficulties 1/2/3/3/4/5, plus an unselected val
row. Never prefilter a real snapshot to train before checking ID uniqueness.
The caller gate hashes the **same byte buffer before parsing**, compares it to
the expected fingerprint and blocks parsing/audit on mismatch. Caller trust
in that expected fingerprint is external; no signature/release is attested.

Six conditions: valid control; duplicated selected snapshot ID; selected val
member; question differing by one trailing space; appended newline causing
byte-digest mismatch despite unchanged logical JSONL; and val + question
mismatch on one ID (2 findings / 1 affected ID). Tables separately show byte
verification, audit status, finding counts, distinct explicitly named affected
IDs, per-example hashes/match counts and difficulty counts / six examples.
Null counts mean not run, not zero. All selected examples are `not_reviewed`.
There are no figures; all evidence is tabular and hash-based.

**A validator receiving records cannot independently prove a file digest.**
AP054's `snapshot_digest_verified` stays false, even after the caller verifies
bytes. An independent records-only negative control supplies a false but
well-shaped digest: records audit PASS is not byte verification. This is not
a fallback after gate failure. `export_snapshots(new_directory)` writes only
synthetic bytes and expected/actual hashes; it never silently overwrites a run.

This notebook does **not** verify provenance of the six production examples,
source correctness, human review, prompt effectiveness, live validation or
router overhead. It differs from AP260/AP682 evaluation-overlap notebooks.

```sh
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/llm_fewshot_snapshot_audit_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_llm_fewshot_snapshot_audit_notebook.py tests/test_llm_router_examples.py -q
git diff --check
```
