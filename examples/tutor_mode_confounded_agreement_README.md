# AP461 — Tutor mode-confounding witness (offline)

Run from the repository root:

```sh
.venv/bin/python -m examples.tutor_mode_confounded_agreement_offline
.venv/bin/python -m pytest tests/test_tutor_mode_confounded_agreement_offline.py tests/test_tutor_mode_confounded_agreement_notebook.py
```

Open [the notebook](../notebooks/tutor_mode_confounded_agreement_offline.ipynb)
and Run All using the repository environment. No API, real val/test question,
human rating or actual Tutor generation is involved. All evidence is synthetic,
`not_reviewed`; synthetic reviewer metadata is never relabeled human/judge.

Supports the methodological part of week05 Day 4: compare self-ratings and
LLM-judge ratings on the same rubric in **both** C3 modes. The real 20-question
selection, C3 outputs, self-ratings, judge calls and real agreement remain OPEN.
This example does not close any of those checklist items.

The fixed witness repeats four string IDs in hint/full. Each rubric axis uses
hint reference `(1,1,2,2)` versus judge `(2,2,1,1)`; full adds 3 to both.
Within each mode Pearson/Spearman = −1. Pooled Pearson = 0.8 and Spearman = 0.6.
The shared mode-dependent score baseline alone creates positive pooled association.
These are not claims that either mode deserves higher scores on real data.
Exact agreement is 0, MAE is 1: correlation is **not** absolute score agreement.

Pairing validates config/id/mode/payload_hash through `agreement_records`, then
uses pandas one-to-one joins. Scoring delegates to `compute_judge_agreement`,
the same implementation beneath `compute_packet_agreement`; the latter's human
assertion is inappropriate for fixtures, so no fake human assertion is made.
No evaluator or schema changes. Missing, duplicated, invalid or mismatched
ratings fail closed rather than silently changing the cohort.

Tables show each axis separately as well as overall cells, with n_pairs and
n_identity_pairs. Pooled has 8 identity pairs (32 cells); each mode has 4 (16
cells). Four axes are deliberately identical, not 32 independent observations;
no confidence interval or significance claim is made. Small/constant strata have
null correlations plus explicit reasons. The negative control shuffles row order
within mode, not scores across identities, and leaves all results unchanged.
Seed is only for this control; the fixture is locked, not selected by searching
seeds. Notebook output records a hash covering packet AND ratings.
