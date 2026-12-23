"""Unit tests for src/routers/threshold.py (R7)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.routers.base import Router
from src.routers.threshold import (
    CalibratedRouter,
    CostAwareThresholdRouter,
    fit_tier_calibrator,
    select_threshold_for_target_accuracy,
    select_threshold_under_budget,
)


class _DummyProbRouter(Router):
    def __init__(self, probs):
        self._probs = np.asarray(probs, dtype=float)

    def predict_proba(self, questions):
        return self._probs[: len(questions)]


def _sweep_df() -> pd.DataFrame:
    return pd.DataFrame([
        {"threshold": 0.2, "accuracy": 0.65, "cost_mean_usd": 0.00005},
        {"threshold": 0.5, "accuracy": 0.85, "cost_mean_usd": 0.00012},
        {"threshold": 0.7, "accuracy": 0.94, "cost_mean_usd": 0.00018},
        {"threshold": 0.9, "accuracy": 0.98, "cost_mean_usd": 0.00035},
    ])


def test_select_threshold_under_budget():
    res = select_threshold_under_budget(_sweep_df(), max_cost_per_1k_usd=0.15)
    assert res["feasible"] is True
    assert res["threshold"] == pytest.approx(0.5)
    assert res["accuracy"] == pytest.approx(0.85)

    infeasible = select_threshold_under_budget(_sweep_df(), max_cost_per_1k_usd=0.01)
    assert infeasible["feasible"] is False
    assert infeasible["threshold"] is None


def test_select_threshold_for_target_accuracy():
    res = select_threshold_for_target_accuracy(_sweep_df(), target_accuracy=0.90)
    assert res["feasible"] is True
    assert res["threshold"] == pytest.approx(0.7)
    assert res["cost_per_1k_usd"] == pytest.approx(0.18)

    infeasible = select_threshold_for_target_accuracy(_sweep_df(), target_accuracy=0.995)
    assert infeasible["feasible"] is False
    assert infeasible["threshold"] is None


def test_cost_aware_threshold_router_utility_tradeoff():
    probs = [
        [0.80, 0.95, 0.98],  # easy: small accuracy gain for flash/pro
        [0.10, 0.90, 0.95],  # medium: big jump at flash
        [0.05, 0.20, 0.95],  # hard: big jump at pro
    ]
    router = CostAwareThresholdRouter(_DummyProbRouter(probs), tier_costs=(0.0, 0.5, 1.0))
    # lambda = 0 -> pure accuracy maximizer -> all Pro
    assert router.route(["q1", "q2", "q3"], threshold=0.0) == [2, 2, 2]
    # lambda = 0.5 -> normalized costs (0, 0.5, 1.0):
    # q1: [0.80, 0.70, 0.48] -> 0 (local)
    # q2: [0.10, 0.65, 0.45] -> 1 (flash)
    # q3: [0.05, -0.05, 0.45] -> 2 (pro)
    assert router.route(["q1", "q2", "q3"], threshold=0.5) == [0, 1, 2]
    # lambda = 1.0 -> strong cost penalty -> [0, 1, 0]
    assert router.route(["q1", "q2", "q3"], threshold=1.0) == [0, 1, 0]


class _MappingProbRouter(Router):
    def __init__(self, probs_by_question: dict[str, list[float]]):
        self._map = probs_by_question

    def predict_proba(self, questions):
        return np.asarray([self._map[q] for q in questions], dtype=float)


def _brier_score(probs: np.ndarray, labels: np.ndarray) -> float:
    return float(np.mean((probs - labels) ** 2))


@pytest.mark.parametrize("method", ["platt", "isotonic"])
def test_calibrated_router_improves_brier_on_miscalibrated_data(method: str):
    rng = np.random.default_rng(42)

    def _make_split(prefix: str, n: int):
        # Raw scores are systematically overconfident / shifted away from true P(correct)
        raw = rng.uniform(0.05, 0.95, size=(n, 3))
        logits = np.log(raw / (1.0 - raw))
        true_p = np.column_stack([
            1.0 / (1.0 + np.exp(-(0.55 * logits[:, 0] - 1.1))),
            1.0 / (1.0 + np.exp(-(0.60 * logits[:, 1] + 0.8))),
            1.0 / (1.0 + np.exp(-(0.50 * logits[:, 2] - 0.5))),
        ])
        y = (rng.uniform(size=(n, 3)) < true_p).astype(int)
        rows = []
        prob_map = {}
        for i in range(n):
            q = f"{prefix}_{i}"
            prob_map[q] = raw[i].tolist()
            rows.append({
                "question": q,
                "correct_local": int(y[i, 0]),
                "correct_flash": int(y[i, 1]),
                "correct_pro": int(y[i, 2]),
            })
        return pd.DataFrame(rows), prob_map, raw, y

    val_df, val_map, _, _ = _make_split("val", 400)
    test_df, test_map, test_raw, test_y = _make_split("test", 400)
    all_map = {**val_map, **test_map}

    cal_router = CalibratedRouter(_MappingProbRouter(all_map), method=method).fit(val_df)
    cal_probs = cal_router.predict_proba(test_df["question"].tolist())

    assert cal_probs.shape == (len(test_df), 3)
    assert np.all(np.isfinite(cal_probs))
    assert np.all((cal_probs >= 0.0) & (cal_probs <= 1.0))

    for idx, tier in enumerate(("local", "flash", "pro")):
        raw_brier = _brier_score(test_raw[:, idx], test_y[:, idx])
        cal_brier = _brier_score(cal_probs[:, idx], test_y[:, idx])
        assert cal_brier < raw_brier
        assert cal_router.calibration_metadata_[tier]["n_valid"] == len(val_df)
        assert cal_router.calibration_metadata_[tier]["fallback"] is None

    # Compatible with Router.route and CostAwareThresholdRouter
    routed = cal_router.route(test_df["question"].tolist()[:5], threshold=0.5)
    assert len(routed) == 5 and all(t in (0, 1, 2) for t in routed)
    cost_router = CostAwareThresholdRouter(cal_router)
    assert len(cost_router.route(test_df["question"].tolist()[:5], threshold=0.2)) == 5


@pytest.mark.parametrize("method", ["platt", "isotonic"])
def test_calibrator_skips_none_and_skipped_cascade_without_coercing_zero(method: str):
    # All valid labels are 1, while half are None / skipped_cascade.
    # If skipped entries were coerced to 0, predicted probs would drop toward 0.5.
    scores = [0.2, 0.4, 0.6, 0.8, 0.3, 0.7]
    labels = [1, None, 1, "skipped_cascade", np.nan, True]
    cal = fit_tier_calibrator(scores, labels, method=method)

    assert cal.n_total == 6
    assert cal.n_valid == 3
    assert cal.n_skipped == 3
    assert cal.n_positive == 3
    assert cal.n_negative == 0
    assert cal.fallback == "constant_target"
    preds = cal.predict([0.1, 0.5, 0.9])
    assert np.allclose(preds, [1.0, 1.0, 1.0])


def test_calibrated_router_cascade_mask_and_metadata():
    val_rows = [
        {
            "question": "q1",
            "correct_local": 1,
            "correct_flash": "skipped_cascade",
            "correct_pro": None,
            "slot_status": {"local": "ok", "flash": "skipped_cascade", "pro": "skipped_cascade"},
        },
        {
            "question": "q2",
            "correct_local": 0,
            "correct_flash": 1,
            "correct_pro": 1,
        },
        {
            "question": "q3",
            "correct_local": 0,
            "correct_flash": 0,
            "correct_pro": "skipped_cascade",
            "response_status_pro": "skipped_cascade",
        },
        {
            "question": "q4",
            "correct_local": 1,
            "correct_flash": 1,
            "correct_pro": None,
        },
    ]
    probs = [
        [0.8, 0.2, 0.9],
        [0.2, 0.7, 0.9],
        [0.3, 0.2, 0.4],
        [0.7, 0.8, 0.6],
    ]
    router = CalibratedRouter(_DummyProbRouter(probs), method="platt").fit_calibration(val_rows)
    meta = router.calibration_metadata_

    assert meta["local"]["n_valid"] == 4
    assert meta["local"]["n_skipped"] == 0
    assert meta["local"]["fallback"] is None

    assert meta["flash"]["n_valid"] == 3
    assert meta["flash"]["n_skipped"] == 1
    assert meta["flash"]["fallback"] is None

    # Pro has only 1 valid sample (q2 -> 1), so constant_target fallback
    assert meta["pro"]["n_valid"] == 1
    assert meta["pro"]["n_skipped"] == 3
    assert meta["pro"]["fallback"] == "constant_target"

    out = router.predict_proba(["q1", "q2"])
    assert out.shape == (2, 3)
    assert np.all(np.isfinite(out))
    assert np.all((out >= 0.0) & (out <= 1.0))
    assert np.allclose(out[:, 2], [1.0, 1.0])


def test_calibrator_all_skipped_fallback():
    cal = fit_tier_calibrator([0.2, 0.8], [None, "skipped_cascade"], method="isotonic")
    assert cal.n_valid == 0
    assert cal.fallback == "no_valid_samples"
    assert np.allclose(cal([0.25, 0.75]), [0.25, 0.75])


def test_calibrator_and_router_reject_invalid_inputs():
    with pytest.raises(ValueError, match="Calibration method"):
        fit_tier_calibrator([0.2, 0.8], [0, 1], method="beta")

    with pytest.raises(ValueError, match="1D"):
        fit_tier_calibrator(np.array([[0.2, 0.8]]), [0], method="platt")

    with pytest.raises(ValueError, match="finite probabilities"):
        fit_tier_calibrator([0.2, np.nan], [0, 1], method="platt")

    with pytest.raises(ValueError, match="finite probabilities"):
        fit_tier_calibrator([0.2, 1.2], [0, 1], method="isotonic")

    with pytest.raises(ValueError, match="matching scores length"):
        fit_tier_calibrator([0.2, 0.8], [0], method="platt")

    with pytest.raises(ValueError, match="Unsupported tier label"):
        fit_tier_calibrator([0.2, 0.8], [0, "invalid_label"], method="platt")

    cal = fit_tier_calibrator([0.2, 0.8], [0, 1], method="platt")
    with pytest.raises(ValueError, match="finite probabilities"):
        cal.predict([np.inf])

    class _BadShapeRouter(Router):
        def predict_proba(self, questions):
            return np.full((len(questions), 2), 0.5)

    router = CalibratedRouter(_BadShapeRouter(), method="platt")
    with pytest.raises(RuntimeError, match="must be fitted"):
        router.predict_proba(["q1"])

    with pytest.raises(ValueError, match="shape"):
        router.fit_calibration(pd.DataFrame([
            {"question": "q1", "correct_local": 0, "correct_flash": 1, "correct_pro": 1},
            {"question": "q2", "correct_local": 1, "correct_flash": 0, "correct_pro": 1},
        ]))


def test_calibrated_router_full_label_with_label_column_keeps_all_tiers():
    val_df = pd.DataFrame([
        {"question": "q1", "correct_local": 1, "correct_flash": 1, "correct_pro": 1, "label": 0},
        {"question": "q2", "correct_local": 0, "correct_flash": 1, "correct_pro": 1, "label": 1},
        {"question": "q3", "correct_local": 0, "correct_flash": 0, "correct_pro": 1, "label": 2},
        {"question": "q4", "correct_local": 0, "correct_flash": 0, "correct_pro": 0, "label": 3},
    ])
    probs = [
        [0.8, 0.9, 0.95],
        [0.3, 0.8, 0.90],
        [0.2, 0.4, 0.85],
        [0.1, 0.2, 0.30],
    ]
    router = CalibratedRouter(_DummyProbRouter(probs), method="platt").fit_calibration(val_df)
    for tier in ("local", "flash", "pro"):
        meta = router.calibration_metadata_[tier]
        assert meta["n_valid"] == len(val_df)
        assert meta["n_skipped"] == 0
