"""Synthetic fit/predict isolation controls; run as a module from the repo root."""

from copy import deepcopy
import json

import numpy as np

from src.routers import threshold

SEED = 183
ATOL = 1e-12
TIERS = ("local", "flash", "pro")


def make_fixture():
    """Distinct synthetic IDs/questions, both classes per calibration tier."""
    rng = np.random.default_rng(SEED)
    rows = []
    for split, n in (("calibration", 48), ("evaluation", 19)):
        x = np.linspace(0.03, 0.97, n)
        scores = np.column_stack((x, x ** 0.8, x ** 1.2))
        for i in rng.permutation(n):
            row_id = f"synthetic-{split}-{i:03d}"
            rows.append({
                "id": row_id, "question": row_id, "split": split,
                "review_status": "not_reviewed", "scores": scores[i].tolist(),
                **{f"correct_{tier}": int(scores[i, j] >= 0.5)
                   for j, tier in enumerate(TIERS)},
            })
    return ([r for r in rows if r["split"] == "calibration"],
            [r for r in rows if r["split"] == "evaluation"])


class SyntheticScoreRouter(threshold.Router):
    """ID-keyed frozen scores, independent of all outcome labels."""

    def __init__(self, rows):
        self.scores = {r["question"]: tuple(r["scores"]) for r in rows}

    def fit(self, train_rows):
        raise AssertionError("The already-fitted base router must not be fitted")

    def predict_proba(self, questions):
        return np.asarray([self.scores[q] for q in questions], dtype=float).reshape(-1, 3)


def fitted_state(router):
    """Snapshot metadata AND learned parameters, not merely sample counts."""
    models = {}
    for tier, calibrator in router.calibrators_.items():
        model = calibrator._model
        attrs = ("coef_", "intercept_", "classes_", "n_iter_") if router.method == "platt" else (
            "X_thresholds_", "y_thresholds_", "X_min_", "X_max_",
        )
        models[tier] = {name: np.asarray(getattr(model, name)).tolist() for name in attrs}
    return {"metadata": deepcopy(router.calibration_metadata_), "learned": models}


def predict_rows(router, evaluation_rows):
    """Only questions cross the prediction boundary; labels stay outside it."""
    return router.predict_proba([r["question"] for r in evaluation_rows])


def change_labels(rows, mode):
    changed = deepcopy(rows)
    order = np.random.default_rng(SEED + 1).permutation(len(rows))
    for i, row in enumerate(changed):
        for tier in TIERS:
            key = f"correct_{tier}"
            row[key] = 1 - rows[i][key] if mode == "invert" else rows[order[i]][key]
    return changed


def run_control(method):
    calibration, evaluation = make_fixture()
    base = SyntheticScoreRouter(calibration + evaluation)

    def fit(rows):
        return threshold.CalibratedRouter(base, method=method).fit_calibration(rows)

    router = fit(calibration)
    before = fitted_state(router)
    calibrator_ids = {tier: id(cal) for tier, cal in router.calibrators_.items()}
    baseline = predict_rows(router, evaluation)
    variants = {}
    for mode in ("invert", "permute"):
        changed = change_labels(evaluation, mode)
        # Check both reuse of a fitted calibrator and a fresh end-to-end fit.
        same_fit = predict_rows(router, changed)
        fresh_router = fit(calibration)
        fresh_fit = predict_rows(fresh_router, changed)
        np.testing.assert_allclose(same_fit, baseline, rtol=0, atol=ATOL)
        np.testing.assert_allclose(fresh_fit, baseline, rtol=0, atol=ATOL)
        assert fitted_state(fresh_router) == before
        variants[mode] = fresh_fit.tolist()

    order = np.random.default_rng(SEED + 2).permutation(len(evaluation))
    shuffled = [evaluation[i] for i in order]
    by_id = dict(zip((r["id"] for r in shuffled), predict_rows(router, shuffled)))
    restored = np.asarray([by_id[r["id"]] for r in evaluation])
    np.testing.assert_allclose(restored, baseline, rtol=0, atol=ATOL)
    assert fitted_state(router) == before
    assert {tier: id(cal) for tier, cal in router.calibrators_.items()} == calibrator_ids

    # Sensitivity control: same scores, but invert CALIBRATION labels and refit.
    negative_router = fit(change_labels(calibration, "invert"))
    negative = predict_rows(negative_router, evaluation)
    delta = float(np.max(np.abs(negative - baseline)))
    assert delta > 0.05, "Fixture must detect label-sensitive fitting"
    assert fitted_state(router) == before
    return {
        "method": method, "seed": SEED, "atol": ATOL,
        "n_calibration": len(calibration), "n_evaluation": len(evaluation),
        "evaluation_ids": [r["id"] for r in evaluation],
        "predictions": baseline.tolist(), "variants": variants,
        "reordered_restored": restored.tolist(),
        "state_before": before, "state_after": fitted_state(router),
        "negative_predictions": negative.tolist(), "negative_max_delta": delta,
    }


def run_notebook_control(method):
    """AP416 presentation payload extending AP183, without changing its contract.

    Only synthetic binary labels are scored here. Missing evaluation labels have
    no metric denominator and are never imputed as failures.
    """
    result = run_control(method)
    calibration, evaluation = make_fixture()
    base = SyntheticScoreRouter(calibration + evaluation)
    router = threshold.CalibratedRouter(base, method=method).fit_calibration(calibration)
    before = fitted_state(router)
    dropped = [{k: v for k, v in row.items() if not k.startswith("correct_")}
               for row in evaluation]
    dropped_predictions = predict_rows(router, dropped)
    fresh = threshold.CalibratedRouter(base, method=method).fit_calibration(calibration)
    np.testing.assert_allclose(predict_rows(fresh, dropped), result["predictions"],
                               rtol=0, atol=ATOL)
    np.testing.assert_allclose(dropped_predictions, result["predictions"], rtol=0, atol=ATOL)
    assert fitted_state(router) == before == fitted_state(fresh) == result["state_before"]
    result["variants"]["drop"] = dropped_predictions.tolist()
    result["variant_states"] = {mode: deepcopy(before) for mode in result["variants"]}
    # AP183 already asserts fresh-fit state equality for invert/permute; drop
    # is checked above. This is a serialized view of those asserted states.
    negative = threshold.CalibratedRouter(base, method=method).fit_calibration(
        change_labels(calibration, "invert"))
    result["negative_state"] = fitted_state(negative)
    result["metrics"] = []
    scenarios = {"baseline": evaluation, "invert": change_labels(evaluation, "invert"),
                 "permute": change_labels(evaluation, "permute"), "drop": dropped}
    for mode, rows in scenarios.items():
        probabilities = np.asarray(result["predictions"] if mode == "baseline"
                                   else result["variants"][mode])
        for j, tier in enumerate(TIERS):
            known = [(i, row[f"correct_{tier}"]) for i, row in enumerate(rows)
                     if row.get(f"correct_{tier}") is not None]
            brier = (float(np.mean([(probabilities[i, j] - label) ** 2
                                     for i, label in known])) if known else None)
            result["metrics"].append({"method": method, "scenario": mode, "tier": tier,
                                      "n_evaluation": len(rows), "n_known": len(known),
                                      "n_missing": len(rows) - len(known), "brier": brier})
    return result


if __name__ == "__main__":
    print(json.dumps({method: run_control(method) for method in ("platt", "isotonic")}, indent=2))
