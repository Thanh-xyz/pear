# Train-size membership: synthetic offline evidence (AP050)

From the repository root:

```bash
.venv/bin/python -m examples.train_size_manifest_offline --seed 42 --output /tmp/opencode/train-size-42.json
.venv/bin/python -m pytest tests/test_train_size_manifest_example.py tests/test_ablation.py
```

Importing the module does not run the example or write output. `run_example(path,
seed=42)` returns the same JSON-compatible object it writes; omit `path` for no
filesystem writes. The destination parent must already exist. No network, API,
credentials, real dataset, held-out labels, notebook rerun or trained model is used.

The existing `run_train_size_ablation` selects the nested 10/25/50/100% group
prefixes. A fresh `RecordingRouter` captures the exact string IDs/group IDs passed
to each `fit`, preserving row order and ID-to-group pairs. The example does not
reimplement sampling, AUC or APGR: it uses the helper's default evaluator.
Twenty train groups have unequal sizes (39 rows); four synthetic evaluation groups
are disjoint. Fractions refer to groups, rounded up by the existing helper, not to
exact row percentages. Different seeds can therefore also change row counts.

The report embeds the full fixture and includes seed, fractions, counts,
membership and SHA-256 of each complete fit input, full fixture, train input and
evaluation input. To verify a fit hash, filter `fixture.train` to the manifest's
IDs **in fixture order**, then call `content_hash(records)`. The hash encoding is
UTF-8 compact JSON with sorted object keys, preserved array order, non-ASCII
characters unescaped and nonfinite numbers forbidden. Hashes fingerprint input
content, not DataFrame index/dtype or installed package versions. Results use
pandas' 15-digit JSON conversion; pin the environment for cross-version numerical
reproduction. Undefined metrics (e.g. single-class `pro_auc`) are JSON `null`,
never an invented zero. Synthetic costs are not provider prices.

**Scope:** `synthetic_only=true`. Fixed predictions ignore fit membership, so the
metrics demonstrate plumbing and serialization, not learning improvement or real
validation/test performance. This completes offline tooling evidence only for
week07:24; it does not complete the real train-size experiment or authorize use
of held-out labels. Shared templates remain coordinator-owned.
