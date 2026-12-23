# Generic ablation content preflight (AP167)

`eval/ablation.py` checks cross-train/evaluation question equality in
`run_train_size_ablation`, `run_feature_ablation`, and `run_loso_ablation`.
This is separate from the embedding API in `eval/feature_ablation.py` (AP154).

Normalization is Unicode **NFC**, followed by Python whitespace `split()` and
single-space `join()`. Leading/trailing whitespace is ignored and runs of
Unicode whitespace collapse. No lowercasing, accent stripping, NFKC, punctuation
removal, numeric replacement, or formula rewriting occurs. Different numbers,
operators, case, and superscript characters remain different. This detects
normalized equality, not paraphrases or all mathematical equivalences.

When `question` exists, every value must be a nonempty string on both sides.
If both frames omit `question`, the legacy metadata-only/custom-evaluator
contract remains supported: **content disjointness is not verified**. One-sided
absence is rejected. LOSO uses the same contract on post-purge folds; missing
cells in a supplied question column are rejected, not silently skipped.
No question-column alias or automatic fallback to another text column is used.

Train-size validates the **entire** input train before fraction sampling.
Feature variants validate once before any factory/fit/evaluator. LOSO preserves
the existing shared-group purge, then preflights **all** remaining folds before
any factory/fit/evaluator, including leaks found only in later folds. Content
overlap raises `ValueError`; it never changes groups, splits, gold, or removes
additional rows. Input data frames remain unchanged.

Offline checks:

```sh
.venv/bin/python -m pytest tests/test_ablation.py tests/test_ablation_content_overlap.py
git diff --check
```

These synthetic guards do not establish real-dataset cleanliness, benchmark
performance, or complete the real Week 7 ablation experiments.
