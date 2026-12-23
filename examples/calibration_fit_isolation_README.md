# AP183 — calibration fit/predict isolation (offline)

From the repository root:

```bash
.venv/bin/python -m examples.calibration_fit_isolation_offline
.venv/bin/python -m pytest tests/test_calibration_fit_isolation_offline.py
```

Seed **183** fixes 48 calibration and 19 evaluation rows with disjoint string IDs
and questions. All rows are synthetic and `not_reviewed`. The frozen base router
looks up scores by question only; its `fit` raises if called. Both classes occur
in every calibration tier. Real `CalibratedRouter.fit_calibration` calls the shared
`fit_tier_calibrator` for **Platt and isotonic**, without fallback estimators.

Two metamorphic transformations invert or permute only evaluation labels. Each
must preserve predictions both when reusing the fitted router and when fitting a
fresh router on the unchanged calibration rows. A separate query permutation is
restored by evaluation ID before comparison. Comparisons use absolute tolerance
**1e-12**, relative tolerance **0**. Metadata and learned parameters (Platt
coefficients/intercepts/classes/iteration counts; isotonic thresholds/bounds)
are snapshotted before/after prediction; calibrator object identities also remain
unchanged. Fresh equivalent fits must have the same state.

The regression spies on the actual fit function: each call receives exactly the
48 calibration scores and labels for its tier, never evaluation or pooled labels.
The negative/sensitivity control instead inverts **calibration** labels and refits,
which must change at least one evaluation probability by more than **0.05**.
An independent direct fit reference checks every predicted tier. Tests deny socket
connections. The example prints JSON evidence and neither reads datasets nor
calls APIs, downloads models, or writes output files.

This completes only the **offline anti-leakage evidence** for week04:49. Calibration
on real validation data and real reliability diagrams remain **pending**; week04:50–51
real validation tables and main-router selection remain pending as well. No metric
improvement is assumed or claimed, no production threshold is chosen, and no real
held-out data is accessed. This is not AP156 nullable-label handling or AP169
source/tier coverage, and it does not alter shared calibration implementation.
