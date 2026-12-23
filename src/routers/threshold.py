"""R7: Cost-aware thresholding and constrained threshold selection for probabilistic routers.

Supports:
- Budget-constrained threshold selection: maximize accuracy subject to modeled cost <= X USD / 1,000 queries.
- Accuracy-constrained threshold selection: minimize modeled cost subject to accuracy >= target (e.g., 95% of B2).
- Cost-sensitive utility routing: pick tier maximizing P(correct_tier) - lambda * normalized_cost_tier.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Integral, Real
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from src.routers.base import Router, _probabilities, _questions, validate_threshold

_TOL = 1e-12
_TIERS = ("local", "flash", "pro")
_VALID_CALIBRATION_METHODS = ("platt", "isotonic")
_LOGIT_EPS = 1e-6


def _finite_nonneg(value: Any) -> float | None:
    if value is None or isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    try:
        x = float(value)
    except (OverflowError, ValueError):
        return None
    return x if math.isfinite(x) and x >= 0.0 else None


def _extract_sweep_records(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
) -> list[dict[str, float]]:
    """Normalize selector costs, not arbitrary simulator/metrics summaries.

    cost_mean_usd and legacy cost_usd mean USD/query here. cost_total_usd
    means USD for a positive integral scope_rows/n_rows. All supplied cost
    columns must agree (rel_tol=1e-9, abs_tol=1e-12 USD/query). Invalid metric
    rows are ineligible; malformed counts or contradictory units raise.
    """
    # Object dtype preserves exact integer counts in heterogeneous record input.
    frame = pd.DataFrame(sweep_df, dtype=object)
    if frame.empty:
        return []
    cost_cols = [c for c in ("cost_mean_usd", "cost_usd", "cost_total_usd") if c in frame.columns]
    count_cols = [c for c in ("scope_rows", "n_rows") if c in frame.columns]
    if not cost_cols or "accuracy" not in frame.columns or "threshold" not in frame.columns:
        raise ValueError("sweep_df must contain threshold, accuracy, and a cost column")
    if "cost_total_usd" in cost_cols and not count_cols:
        raise ValueError("cost_total_usd requires positive integral scope_rows or n_rows")

    records: list[dict[str, float]] = []
    for index, row in enumerate(frame.to_dict("records")):
        counts = []
        for column in count_cols:
            value = row[column]
            if isinstance(value, Integral) and not isinstance(value, (bool, np.bool_)):
                count = int(value)
            else:
                numeric = _finite_nonneg(value)
                if numeric is None or not numeric.is_integer():
                    raise ValueError(f"row {index}: {column} must be a positive integer")
                count = int(numeric)
            if count <= 0:
                raise ValueError(f"row {index}: {column} must be a positive integer")
            counts.append(count)
        if len(set(counts)) > 1:
            raise ValueError(f"row {index}: scope_rows and n_rows disagree")

        costs = [_finite_nonneg(row[column]) for column in cost_cols]
        means = []
        for column, cost in zip(cost_cols, costs):
            if cost is None:
                continue
            if column == "cost_total_usd":
                # Float/int division first casts the count to float, which can
                # overflow for valid Python integers. Divide exact integers
                # instead, rounding only the final USD/query ratio to float.
                numerator, denominator = cost.as_integer_ratio()
                cost = numerator / (denominator * counts[0])
            means.append(cost)
        # Reconcile known costs even when an unknown cost will exclude the row.
        if means and any(not math.isclose(means[0], other, rel_tol=1e-9, abs_tol=_TOL)
               for other in means[1:]):
            raise ValueError(f"row {index}: inconsistent cost columns (USD/query)")
        # Never fall back to a second column when a supplied cost is unknown.
        if any(cost is None for cost in costs):
            continue
        cost_mean = means[0]
        cost_per_1k = cost_mean * 1000.0
        if not math.isfinite(cost_per_1k):
            raise ValueError(f"row {index}: cost conversion to USD/1000 overflows")
        tau = _finite_nonneg(row.get("threshold"))
        acc = _finite_nonneg(row.get("accuracy"))
        if tau is None or tau > 1.0 or acc is None or acc > 1.0:
            continue
        records.append({
            "threshold": tau,
            "accuracy": acc,
            "cost_mean_usd": cost_mean,
            "cost_per_1k_usd": cost_per_1k,
        })
    return records


def select_threshold_under_budget(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
    max_cost_per_1k_usd: float,
) -> dict[str, Any]:
    """Select threshold maximizing accuracy subject to modeled cost <= max_cost_per_1k_usd."""
    budget = _finite_nonneg(max_cost_per_1k_usd)
    if budget is None:
        raise ValueError("max_cost_per_1k_usd must be a finite non-negative number")
    records = _extract_sweep_records(sweep_df)
    feasible = [r for r in records if r["cost_per_1k_usd"] <= budget + _TOL]
    if not feasible:
        return {
            "feasible": False,
            "constraint": "max_cost_per_1k_usd",
            "max_cost_per_1k_usd": budget,
            "threshold": None,
            "accuracy": None,
            "cost_mean_usd": None,
            "cost_per_1k_usd": None,
        }
    best = max(feasible, key=lambda r: (r["accuracy"], -r["cost_per_1k_usd"], -r["threshold"]))
    return {
        "feasible": True,
        "constraint": "max_cost_per_1k_usd",
        "max_cost_per_1k_usd": budget,
        **best,
    }


def select_threshold_for_target_accuracy(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
    target_accuracy: float,
) -> dict[str, Any]:
    """Select threshold minimizing modeled cost subject to accuracy >= target_accuracy."""
    target = _finite_nonneg(target_accuracy)
    if target is None or target > 1.0:
        raise ValueError("target_accuracy must be a finite number in [0, 1]")
    records = _extract_sweep_records(sweep_df)
    feasible = [r for r in records if r["accuracy"] >= target - _TOL]
    if not feasible:
        return {
            "feasible": False,
            "constraint": "target_accuracy",
            "target_accuracy": target,
            "threshold": None,
            "accuracy": None,
            "cost_mean_usd": None,
            "cost_per_1k_usd": None,
        }
    best = min(feasible, key=lambda r: (r["cost_per_1k_usd"], -r["accuracy"], r["threshold"]))
    return {
        "feasible": True,
        "constraint": "target_accuracy",
        "target_accuracy": target,
        **best,
    }


class CostAwareThresholdRouter(Router):
    """R7 cost-sensitive wrapper around any fitted probabilistic Router.

    Given per-tier modeled reference costs (c0, c1, c2) normalized by max(c),
    selects argmax_t [P(correct_t | x) - lambda_cost * normalized_cost_t].
    When called via route(questions, threshold), `threshold` acts as the
    trade-off parameter lambda_cost in [0, 1] (0 = accuracy-maximizing,
    higher = stronger preference for cheaper tiers).
    """

    def __init__(
        self,
        base_router: Router,
        tier_costs: Sequence[float] = (0.0, 0.000192, 0.000399),
    ) -> None:
        if len(tier_costs) != 3:
            raise ValueError("tier_costs must have length 3 (local, flash, pro)")
        costs = np.asarray(tier_costs, dtype=float)
        if not np.all(np.isfinite(costs)) or np.any(costs < 0.0):
            raise ValueError("tier_costs must be finite non-negative floats")
        self.base_router = base_router
        self.tier_costs = tuple(float(c) for c in costs)
        max_cost = float(np.max(costs))
        self.normalized_costs = (costs / max_cost) if max_cost > 0.0 else np.zeros(3, dtype=float)

    def fit(self, train_rows):
        self.base_router.fit(train_rows)
        return self

    def predict_proba(self, questions):
        return self.base_router.predict_proba(questions)

    def route_with_lambda(self, questions, lambda_cost: float) -> list[int]:
        questions = _questions(questions)
        lam = _finite_nonneg(lambda_cost)
        if lam is None:
            raise ValueError("lambda_cost must be a finite non-negative number")
        probs = _probabilities(self.predict_proba(questions), len(questions))
        utilities = probs - lam * self.normalized_costs[None, :]
        # Only exact utility maxima qualify; among them prefer actual price,
        # then tier index. Prices need not follow local/flash/pro order.
        return [min(np.flatnonzero(row == np.max(row)),
                    key=lambda tier: (self.tier_costs[tier], int(tier)))
                .item() for row in utilities]

    def route(self, questions, threshold) -> list[int]:
        lam = validate_threshold(threshold)
        return self.route_with_lambda(questions, lambda_cost=lam)


def _validate_calibration_method(method: str) -> str:
    if not isinstance(method, str) or method not in _VALID_CALIBRATION_METHODS:
        raise ValueError(f"Calibration method must be one of {_VALID_CALIBRATION_METHODS}")
    return method


def _validate_tier_scores(scores: Sequence[float] | np.ndarray) -> np.ndarray:
    arr = np.asarray(scores, dtype=object)
    if arr.ndim != 1:
        raise ValueError("scores must be a 1D sequence of probabilities in [0, 1]")
    out = np.empty(arr.shape[0], dtype=float)
    for idx, value in enumerate(arr.tolist()):
        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, Real)
            or not math.isfinite(float(value))
            or not 0.0 <= float(value) <= 1.0
        ):
            raise ValueError("scores must contain finite probabilities in [0, 1]")
        out[idx] = float(value)
    return out


def _parse_tier_label(value: Any) -> int | None:
    # Guard the sentinel comparison: pd.NA == str yields pd.NA, not a bool,
    # and container equality can yield arrays with ambiguous truth values.
    if value is None or (isinstance(value, str) and value == "skipped_cascade"):
        return None
    if isinstance(value, (bool, np.bool_)):
        return int(bool(value))
    if isinstance(value, (list, tuple, dict, set, np.ndarray)):
        raise ValueError(f"Unsupported tier label: {value!r}")
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, Integral):
        iv = int(value)
        if iv in (0, 1):
            return iv
        raise ValueError(f"Tier label integer must be 0 or 1, got {value!r}")
    if isinstance(value, Real):
        fv = float(value)
        if math.isfinite(fv) and fv in (0.0, 1.0):
            return int(fv)
        raise ValueError(f"Tier label float must be 0.0 or 1.0, got {value!r}")
    raise ValueError(f"Unsupported tier label: {value!r}")


def _logit(probs: np.ndarray) -> np.ndarray:
    clipped = np.clip(probs, _LOGIT_EPS, 1.0 - _LOGIT_EPS)
    return np.log(clipped / (1.0 - clipped))


@dataclass(frozen=True)
class TierCalibrator:
    """Per-tier probability calibrator with explicit fallback metadata."""

    method: str
    n_total: int
    n_valid: int
    n_skipped: int
    n_positive: int
    n_negative: int
    fallback: str | None
    constant_value: float | None = None
    _model: Any = None

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "n_total": self.n_total,
            "n_valid": self.n_valid,
            "n_skipped": self.n_skipped,
            "n_positive": self.n_positive,
            "n_negative": self.n_negative,
            "fallback": self.fallback,
            "constant_value": self.constant_value,
        }

    def predict(self, scores: Sequence[float] | np.ndarray) -> np.ndarray:
        validated = _validate_tier_scores(scores)
        if validated.size == 0:
            return np.empty(0, dtype=float)
        if self.fallback == "no_valid_samples":
            return validated.copy()
        if self.fallback == "constant_target":
            return np.full(validated.shape[0], float(self.constant_value), dtype=float)
        if self.method == "platt":
            probs = self._model.predict_proba(_logit(validated).reshape(-1, 1))[:, 1]
        elif self.method == "isotonic":
            probs = self._model.predict(validated)
        else:
            raise ValueError(f"Unsupported calibration method: {self.method!r}")
        out = np.clip(np.asarray(probs, dtype=float), 0.0, 1.0)
        if not np.all(np.isfinite(out)):
            raise RuntimeError("Calibrator produced non-finite probabilities")
        return out

    def __call__(self, scores: Sequence[float] | np.ndarray) -> np.ndarray:
        return self.predict(scores)


def fit_tier_calibrator(
    scores: Sequence[float] | np.ndarray,
    labels: Sequence[Any] | pd.Series | np.ndarray,
    method: str = "platt",
) -> TierCalibrator:
    """Fit a single-tier calibrator, skipping scalar missing / skipped_cascade labels."""
    method = _validate_calibration_method(method)
    scores_arr = _validate_tier_scores(scores)
    if isinstance(labels, (str, bytes)):
        raise ValueError("labels must be a 1D sequence")
    labels_arr = np.asarray(list(labels), dtype=object)
    if labels_arr.ndim != 1 or labels_arr.shape[0] != scores_arr.shape[0]:
        raise ValueError("labels must be a 1D sequence matching scores length")

    valid_scores: list[float] = []
    valid_labels: list[int] = []
    for score, raw_label in zip(scores_arr.tolist(), labels_arr.tolist()):
        parsed = _parse_tier_label(raw_label)
        if parsed is None:
            continue
        valid_scores.append(score)
        valid_labels.append(parsed)

    n_total = int(scores_arr.shape[0])
    n_valid = len(valid_labels)
    n_skipped = n_total - n_valid
    n_positive = int(sum(valid_labels))
    n_negative = n_valid - n_positive

    if n_valid == 0:
        return TierCalibrator(
            method=method,
            n_total=n_total,
            n_valid=0,
            n_skipped=n_skipped,
            n_positive=0,
            n_negative=0,
            fallback="no_valid_samples",
        )

    if n_positive == 0 or n_negative == 0:
        return TierCalibrator(
            method=method,
            n_total=n_total,
            n_valid=n_valid,
            n_skipped=n_skipped,
            n_positive=n_positive,
            n_negative=n_negative,
            fallback="constant_target",
            constant_value=float(valid_labels[0]),
        )

    x_valid = np.asarray(valid_scores, dtype=float)
    y_valid = np.asarray(valid_labels, dtype=int)
    if method == "platt":
        model = LogisticRegression(C=1.0, solver="lbfgs")
        model.fit(_logit(x_valid).reshape(-1, 1), y_valid)
    else:
        model = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
        model.fit(x_valid, y_valid)

    return TierCalibrator(
        method=method,
        n_total=n_total,
        n_valid=n_valid,
        n_skipped=n_skipped,
        n_positive=n_positive,
        n_negative=n_negative,
        fallback=None,
        _model=model,
    )


def _row_tier_label(row: Mapping[str, Any], tier: str) -> Any:
    slot_status = row.get("slot_status")
    if isinstance(slot_status, Mapping) and slot_status.get(tier) == "skipped_cascade":
        return None
    skipped = row.get("skipped")
    if isinstance(skipped, Sequence) and not isinstance(skipped, (str, bytes)) and tier in skipped:
        return None
    if row.get(f"response_status_{tier}") == "skipped_cascade":
        return None
    raw = row.get(f"correct_{tier}")
    if isinstance(raw, str) and raw == "skipped_cascade":
        return None
    return raw


def _normalize_val_rows(val_rows: pd.DataFrame | Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(val_rows, pd.DataFrame):
        if val_rows.empty:
            raise ValueError("Cannot fit calibration on an empty validation set")
        required = {"question", *(f"correct_{tier}" for tier in _TIERS)}
        missing = sorted(required - set(val_rows.columns))
        if missing:
            raise ValueError("Missing validation columns: " + ", ".join(missing))
        return val_rows.to_dict("records")
    if isinstance(val_rows, (str, bytes)) or not isinstance(val_rows, Sequence):
        raise ValueError("val_rows must be a pandas DataFrame or sequence of mappings")
    rows = list(val_rows)
    if not rows:
        raise ValueError("Cannot fit calibration on an empty validation set")
    required = {"question", *(f"correct_{tier}" for tier in _TIERS)}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("Each validation row must be a mapping")
        missing = sorted(required - set(row.keys()))
        if missing:
            raise ValueError("Missing validation columns: " + ", ".join(missing))
    return [dict(row) for row in rows]


class CalibratedRouter(Router):
    """Per-tier probability calibration wrapper around an already-fitted Router."""

    def __init__(self, base_router: Router, method: str = "platt") -> None:
        if not isinstance(base_router, Router):
            raise ValueError("base_router must be an instance of Router")
        self.base_router = base_router
        self.method = _validate_calibration_method(method)
        self.calibrators_: dict[str, TierCalibrator] | None = None
        self.calibration_metadata_: dict[str, dict[str, Any]] | None = None

    def fit_calibration(
        self,
        val_rows: pd.DataFrame | Sequence[Mapping[str, Any]],
    ) -> CalibratedRouter:
        rows = _normalize_val_rows(val_rows)
        questions = _questions([row["question"] for row in rows])
        raw_probs = _probabilities(self.base_router.predict_proba(questions), len(questions))

        calibrators: dict[str, TierCalibrator] = {}
        metadata: dict[str, dict[str, Any]] = {}
        for idx, tier in enumerate(_TIERS):
            tier_labels = [_row_tier_label(row, tier) for row in rows]
            cal = fit_tier_calibrator(raw_probs[:, idx], tier_labels, method=self.method)
            calibrators[tier] = cal
            metadata[tier] = cal.metadata

        self.calibrators_ = calibrators
        self.calibration_metadata_ = metadata
        return self

    def fit(self, train_rows: pd.DataFrame | Sequence[Mapping[str, Any]]) -> CalibratedRouter:
        """Fit per-tier calibrators on validation rows without refitting base_router."""
        return self.fit_calibration(train_rows)

    def predict_proba(self, questions) -> np.ndarray:
        if self.calibrators_ is None:
            raise RuntimeError("CalibratedRouter must be fitted before prediction")
        questions = _questions(questions)
        if not questions:
            return np.empty((0, len(_TIERS)), dtype=float)
        raw_probs = _probabilities(self.base_router.predict_proba(questions), len(questions))
        calibrated_cols = [
            self.calibrators_[tier].predict(raw_probs[:, idx])
            for idx, tier in enumerate(_TIERS)
        ]
        return np.column_stack(calibrated_cols).astype(float, copy=False)
