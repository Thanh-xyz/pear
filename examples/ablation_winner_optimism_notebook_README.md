# AP303 — reading a locked ablation ledger

Open [the notebook](../notebooks/ablation_winner_optimism_offline.ipynb) and Restart & Run All,
or from the repository root run:

```bash
.venv/bin/python -m pytest tests/test_ablation_winner_optimism_notebook.py tests/test_ablation_winner_optimism_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/ablation_winner_optimism_offline.ipynb
git diff --check
```

The notebook imports the unchanged [AP298 harness](ablation_winner_optimism_offline.py),
which calls the shared ablation API. It writes no external results, downloads nothing,
uses no real splits or API, and displays only compact synthetic summaries rather than
the full fixture. Network entry points are disabled by the harness; notebook execution
tests additionally disable outbound connections for every code cell in the fresh kernel.
Jupyter's local kernel transport is separate from data/model network access.

Seeds stay 298/17; 120 train, 13 selection and 13 separate synthetic confirmatory
observations; four fixed variants. The baseline is the first locked variant `x_stump`,
not an evaluation-selected reference. Every variant has separate accuracy, denominator,
and baseline-relative percentage-point deltas. The valid winner is frozen using only
selection scores; the invalid evaluation-selected negative control is explicitly labeled.
Tie-break follows locked variant order, not dataframe or dictionary iteration order.

Read the actual fixture honestly: `x_stump` wins selection with 12/13, then obtains
9/13 on confirmation. It is also the baseline, so both winner deltas are zero.
The invalid selector chooses the same variant; evaluation-selected advantage is zero,
**not an observed positive bias estimate**. The descriptive 23.08 pp drop between splits
is a different quantity. No seed search manufactures a stronger demonstration.
Tests change confirmatory labels to show selection isolation and reverse held-out rows
to check score/winner invariance; prediction hashes correctly remain order-sensitive.

Saved outputs include provenance hashes, seeds, split/group counts, eight metric rows,
four fit records, two selector records and one labeled delta figure. Review status
defaults to `not_reviewed`. Serialized model hashes can vary across library versions.
This is a methodological illustration of selection risk, not held-out router evaluation,
real feature utility evidence, a universal optimism estimate, or independent review.
Only the notebook-method portion of week07 feature ablation is addressed; real-data
and official conclusions remain open. Original harness, tests, gold and split are unchanged.
