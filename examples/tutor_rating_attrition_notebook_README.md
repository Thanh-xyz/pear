# AP339 — AP313 attrition notebook

Open [the notebook](../notebooks/tutor_rating_attrition_offline.ipynb). It imports
the locked fixture, masks, descriptive analysis and network guard from
`examples.tutor_rating_attrition_offline`, without changing scores or audit rules.

From the repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/tutor_rating_attrition_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_tutor_rating_attrition_notebook.py tests/test_tutor_rating_attrition_offline.py -q
git diff --check
```

The 24 mode × criterion rows retain separate hint/full results for full,
drop-high-disagreement and drop-low-disagreement schedules. Each masked schedule
removes 16 of 32 judge cells, retains all reference scores and does not insert
zero scores. Exact retained agreement is respectively 0.5, 1 and 0; this is
selection sensitivity, not improved/degraded Tutor quality. MAE is in rubric
points; correlations and coverage are unitless. Undefined correlations stay null
(pandas may render NaN), never zero. One six-panel figure compares both modes.
The 32-row mask trace binds every deletion to identity/hash/criterion.

Fixture rows fail official reviewer-role validation. Separate temporary role
assertions exercise completeness checks only; they do not establish human
authorship. Incomplete scores and omitted rows remain rejected. No accepted
official agreement is reported. Packet/selection status stays `not_reviewed`;
fixture ratings are synthetic, not human review. No API calls; usage/cost unknown.
The network guard wraps fixture analysis and official-gate probes, and tests
additionally deny outbound network throughout code-cell execution. Plot rendering
uses installed local libraries only.
