"""Offline ablations on caller-supplied rows and independent tier scores.

Pass offline router factories. The default evaluator predicts from questions
only. Use a custom evaluator for source-aware diagnostic variants. Replay
uses positional row order, full-scope accuracy and logged costs in USD.

When supplied, IDs must be unique nonempty strings, disjoint across train/eval.
IDs are compared exactly (no coercion or normalization). Legacy paired frames
may both omit ``id``; one-sided omission is rejected. LOSO may omit ``id`` but
otherwise validates the whole input before group purging or fold construction.
All three fitting APIs require pandas DataFrames (including subclasses), checking
every input's type before accessing any frame attributes. They reject non-frames
with TypeError naming the argument, without coercion.
They reject duplicate column names, including unused columns,
in every input frame before extracting columns or creating any router.
After column validation, they reject zero-row inputs with the empty side named
before identity/group checks or any caller-supplied factory/evaluator runs.
"""
from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable, Mapping
from numbers import Real
from pathlib import Path
from typing import Any, Callable, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from eval.plots import compute_pareto_metrics
from eval.simulate import _correct, _number
from src.labeling import TIERS
from src.metrics import accuracy, total_cost
from src.routers.base import _probabilities, _questions, validate_threshold

_DEFAULT_GRID = tuple(step / 20 for step in range(21))
_PERCENTAGES = tuple(f"pct_{tier}" for tier in TIERS)
_FLOAT_TOL = 1e-12


def _cost_value(value: Any) -> float:
    """Parse a logged cost in USD, treating None/NA/literal 'unknown' as NaN."""
    if isinstance(value, str) and value.strip().lower() in {"", "unknown", "null", "none", "nan"}:
        return float("nan")
    return _number(value)


def _gte_tol(lhs: float, rhs: float) -> bool:
    return lhs > rhs or math.isclose(lhs, rhs, rel_tol=_FLOAT_TOL, abs_tol=_FLOAT_TOL)


def _table(records):
    """Keep Python None even when a metric is defined in only some rows."""
    frame = pd.DataFrame(records)
    for name in frame.columns[frame.isna().any()]:
        frame[name] = frame[name].astype(object).where(frame[name].notna(), None)
    return frame


def _validate_frame_types(**frames):
    """Check all containers before column, row or copy access on any input."""
    for argument, frame in frames.items():
        if not isinstance(frame, pd.DataFrame):
            raise TypeError(f"{argument} must be a pandas DataFrame")


def _validate_unique_columns(**frames):
    """Reject ambiguous pandas column selection before any extraction or fit."""
    for context, frame in frames.items():
        if not frame.columns.is_unique:
            duplicates = frame.columns[frame.columns.duplicated()].tolist()
            raise ValueError(f"{context} frame has duplicate column names: {duplicates!r}")


def _validate_nonempty_rows(**frames):
    """Reject zero-row inputs without imposing class or evaluator constraints."""
    for context, frame in frames.items():
        if len(frame) == 0:
            raise ValueError(f"{context} frame is empty (0 rows)")


def _keys(frame, column):
    if frame.empty or column not in frame:
        raise ValueError(f"Expected nonempty rows with {column}")
    keys = frame[column]
    if keys.isna().any() or keys.astype(str).str.strip().eq("").any():
        raise ValueError(f"Missing or empty {column}")
    return keys


def _identity_keys(frame):
    values = frame["id"].tolist()
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("id must contain nonempty strings")
    if len(set(values)) != len(values):
        raise ValueError("Duplicate ID within input frame")
    return set(values)


def _disjoint_ids(train_df, eval_df):
    present = ("id" in train_df, "id" in eval_df)
    if not any(present):
        return
    if not all(present):
        raise ValueError("Both train/evaluation must supply id, or both omit it")
    if _identity_keys(train_df) & _identity_keys(eval_df):
        raise ValueError("Train/evaluation ID overlap")


def _disjoint_groups(train_df, eval_df, group_col):
    groups = _keys(train_df, group_col)
    if groups.isin(_keys(eval_df, group_col)).any():
        raise ValueError(f"Train/evaluation group overlap in {group_col}")
    return groups


def _fit_evaluate(factory, train_df, eval_df, evaluator):
    router = factory()
    router.fit(train_df.copy())
    evaluate = _default_evaluator if evaluator is None else evaluator
    return evaluate(router, eval_df.copy())


def _disjoint_questions(train_df, eval_df):
    """Check NFC/whitespace equality; legacy frames may BOTH omit question."""
    present = ("question" in train_df, "question" in eval_df)
    if not any(present):
        return
    if not all(present):
        raise ValueError("Both train/evaluation must supply question, or both omit it")

    def keys(frame):
        values = frame["question"].tolist()
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("question must contain nonempty strings")
        return {" ".join(unicodedata.normalize("NFC", value).split()) for value in values}

    if keys(train_df) & keys(eval_df):
        raise ValueError("Train/evaluation question content overlap (NFC + whitespace)")


def run_train_size_ablation(
    train_df: pd.DataFrame,
    eval_df: pd.DataFrame,
    router_factory: Callable[[], Any],
    *,
    fractions: Iterable[float] = (0.1, 0.25, 0.5, 1.0),
    seed: int = 42,
    group_col: str = "group_id",
    evaluator: Callable[[Any, pd.DataFrame], Mapping[str, Any]] | None = None,
) -> pd.DataFrame:
    """Fit nested, row-order-independent group prefixes, rounding groups up.

    Canonicalize group order before seeded sampling, not the rows sent to fit.
    String/integer IDs retain their original values and remain distinct.
    ``seed`` must be a nonnegative Python or NumPy integer (not a boolean).
    Normalize it exactly to Python int before RNG creation; unlike estimator
    random_state, default_rng does not require a 32-bit upper bound. This seed
    controls group membership only, not randomness inside caller routers.
    ``fractions`` must be a nonempty iterable of finite numbers in (0, 1];
    strings, bytes and mappings are not schedules. Consume and validate it once
    before fitting, retaining caller order and repeated fractions.
    """
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("seed must be a nonnegative Python or NumPy integer (not bool)")
    seed = int(seed)
    _validate_frame_types(train_df=train_df, eval_df=eval_df)
    _validate_unique_columns(train=train_df, evaluation=eval_df)
    _validate_nonempty_rows(train=train_df, evaluation=eval_df)
    _disjoint_ids(train_df, eval_df)
    groups = _disjoint_groups(train_df, eval_df, group_col)
    _disjoint_questions(train_df, eval_df)
    # unique() alone follows first appearance in the input. Sort using type and
    # representation so mixed string/integer IDs need neither comparison nor
    # coercion. Permute positions to avoid NumPy coercing mixed IDs to strings.
    ordered = sorted(groups.unique(), key=lambda value: (
        type(value).__module__, type(value).__qualname__, repr(value)))
    shuffled = [ordered[i] for i in np.random.default_rng(seed).permutation(len(ordered))]
    if isinstance(fractions, (str, bytes, Mapping)):
        raise ValueError("Training fractions must be a nonempty iterable of ratios in (0, 1]")
    try:
        sizes = [validate_threshold(value) for value in fractions]
    except TypeError as exc:
        raise ValueError("Training fractions must be a nonempty iterable of ratios in (0, 1]") from exc
    if not sizes or min(sizes) <= 0:
        raise ValueError("Training fractions must lie in (0, 1]")
    records = []
    for fraction in sizes:
        count = math.ceil(fraction * len(shuffled))
        subset = train_df.loc[groups.isin(shuffled[:count])]
        metrics = _fit_evaluate(router_factory, subset, eval_df, evaluator)
        records.append({**metrics, "fraction": fraction, "n_train_rows": len(subset),
                        "n_train_groups": count})
    return _table(records)


def run_feature_ablation(
    train_df: pd.DataFrame,
    eval_df: pd.DataFrame,
    variant_factories: Mapping[str, Callable[[], Any]],
    *,
    evaluator: Callable[[Any, pd.DataFrame], Mapping[str, Any]] | None = None,
    group_col: str = "group_id",
) -> pd.DataFrame:
    """Evaluate named variants on the same group-disjoint split.

    Require a nonempty Mapping of nonblank string names to callable factories.
    Snapshot and validate all pairs before any router is created or fitted;
    preserve the supplied names and mapping order without normalization.
    """
    _validate_frame_types(train_df=train_df, eval_df=eval_df)
    _validate_unique_columns(train=train_df, evaluation=eval_df)
    _validate_nonempty_rows(train=train_df, evaluation=eval_df)
    _disjoint_ids(train_df, eval_df)
    _disjoint_groups(train_df, eval_df, group_col)
    _disjoint_questions(train_df, eval_df)
    if not isinstance(variant_factories, Mapping):
        raise TypeError("variant_factories must be a nonempty Mapping")
    variants = tuple(variant_factories.items())
    if not variants:
        raise ValueError("variant_factories must contain at least one variant")
    for position, (name, factory) in enumerate(variants):
        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"variant_factories variant at position {position} ({name!r}) "
                "must have a nonempty string name after strip"
            )
        if not callable(factory):
            raise TypeError(f"variant_factories variant {name!r} factory must be callable")
    records = []
    for name, factory in variants:
        metrics = _fit_evaluate(factory, train_df, eval_df, evaluator)
        records.append({**metrics, "variant": name, "diagnostic_only": "source" in name.lower()})
    return _table(records)


def run_loso_ablation(
    df: pd.DataFrame,
    router_factory: Callable[[], Any],
    *,
    source_col: str = "source",
    group_col: str = "group_id",
    evaluator: Callable[[Any, pd.DataFrame], Mapping[str, Any]] | None = None,
) -> pd.DataFrame:
    """Leave each source intact and purge all its groups from the other sources."""
    _validate_frame_types(df=df)
    _validate_unique_columns(input=df)
    _validate_nonempty_rows(input=df)
    if "id" in df:
        _identity_keys(df)
    sources = _keys(df, source_col)
    groups = _keys(df, group_col)
    records = []
    folds = []
    for source in sources.unique():
        held = sources.eq(source)
        overlap = ~held & groups.isin(groups[held])
        train_df, eval_df = df.loc[~held & ~overlap], df.loc[held]
        if train_df.empty:
            raise ValueError(f"No training groups left after holding out {source}")
        _disjoint_questions(train_df, eval_df)
        folds.append((source, train_df, eval_df, int(overlap.sum())))
    # Preflight every post-purge fold before creating or fitting ANY router.
    for source, train_df, eval_df, n_dropped in folds:
        metrics = _fit_evaluate(router_factory, train_df, eval_df, evaluator)
        records.append({**metrics, "held_out_source": source, "n_train": len(train_df),
                        "n_eval": len(eval_df), "n_overlap_dropped": n_dropped})
    return _table(records)


def _observations(frame):
    """Read reviewed booleans and either cost_usd_<tier> or cost_<tier>."""
    if frame.empty or not all(f"correct_{tier}" in frame for tier in TIERS):
        raise ValueError("Expected nonempty rows with correct_local, correct_flash and correct_pro")
    correct, costs = [], []
    for tier in TIERS:
        correct.append([_correct(value) for value in frame[f"correct_{tier}"]])
        cost_col = f"cost_usd_{tier}" if f"cost_usd_{tier}" in frame else f"cost_{tier}"
        values = frame[cost_col] if cost_col in frame else [None] * len(frame)
        costs.append([_cost_value(value) for value in values])
    return np.array(correct, dtype=object).T, np.array(costs, dtype=float).T


def _grid(thresholds):
    grid = [validate_threshold(value) for value in thresholds]
    if not grid or len(set(grid)) != len(grid):
        raise ValueError("Expected a nonempty grid of unique thresholds")
    return grid


def _full_accuracy(correct):
    return None if pd.isna(correct).any() else accuracy(correct)


def _sweep(scores, correct, costs, thresholds, *, allow_local=True):
    positions = np.arange(len(scores))
    records = []
    for threshold in thresholds:
        choices = np.where(scores[:, 1] >= threshold, 1, 2)
        if allow_local:
            choices[scores[:, 0] >= threshold] = 0
        counts = np.bincount(choices, minlength=3)
        records.append({
            "threshold": threshold,
            "accuracy": _full_accuracy(correct[positions, choices]),
            "total_cost_usd": total_cost(costs[positions, choices]),
            **dict(zip(_PERCENTAGES, 100.0 * counts / len(scores))),
        })
    return records


def _default_evaluator(router, frame):
    """Per-tier ROC AUC and the project's three-tier cost-normalized Pareto metrics."""
    correct, costs = _observations(frame)
    questions = _questions(frame["question"].tolist())
    scores = _probabilities(router.predict_proba(questions), len(frame))
    metrics = {}
    for index, tier in enumerate(TIERS):
        targets = correct[:, index]
        defined = not pd.isna(targets).any() and len(set(targets)) == 2
        metrics[f"{tier}_auc"] = float(roc_auc_score(targets.astype(int), scores[:, index])) if defined else None

    baselines = {
        f"B{index}_{TIERS[index]}": {"accuracy": _full_accuracy(correct[:, index]),
                                   "cost_usd": total_cost(costs[:, index])}
        for index in (0, 2)
    }
    sweep = pd.DataFrame(_sweep(scores, correct, costs, _DEFAULT_GRID)).rename(
        columns={"total_cost_usd": "cost_usd"})
    pareto = {}
    if baselines["B0_local"]["cost_usd"] is not None and not sweep.isna().any().any():
        pareto = compute_pareto_metrics(sweep, baselines)
    return {**metrics, **{key: pareto.get(key) for key in ("apgr", "cpt_50", "cpt_80")}}


def run_tier_count_ablation(
    eval_df: pd.DataFrame,
    probabilities: np.ndarray,
    *,
    thresholds: Sequence[float] = (0.1, 0.3, 0.5, 0.7, 0.9),
) -> dict[str, Any]:
    """Replay both policies. Percentages use 0–100 and savings use two-tier cost as base.

    A policy's ``total_cost_usd`` is ``None`` whenever any row's executed tier has an
    unknown cost (including ``None``, ``NaN``, ``pd.NA``, or literal ``"unknown"``);
    unexecuted tiers do not invalidate that policy's realized cost.
    """
    scores = _probabilities(probabilities, len(eval_df))
    correct, costs = _observations(eval_df)
    grid = _grid(thresholds)
    three = _sweep(scores, correct, costs, grid)
    two = _sweep(scores, correct, costs, grid, allow_local=False)
    comparison = []
    for full, reduced in zip(three, two):
        full_cost, reduced_cost = full["total_cost_usd"], reduced["total_cost_usd"]
        saved = None if None in (full_cost, reduced_cost) else reduced_cost - full_cost
        comparison.append({
            "threshold": full["threshold"],
            "three_tier_accuracy": full["accuracy"], "two_tier_accuracy": reduced["accuracy"],
            "three_tier_cost_usd": full_cost, "two_tier_cost_usd": reduced_cost,
            "local_cost_savings_usd": saved,
            "local_cost_savings_pct": 100 * saved / reduced_cost if saved is not None and reduced_cost else None,
        })
    return {"three_tier": _table(three), "two_tier": _table(two), "comparison": _table(comparison)}


def run_price_sensitivity_ablation(
    eval_df: pd.DataFrame,
    probabilities: np.ndarray,
    *,
    pro_price_multipliers: Sequence[float] = (1.0, 0.5, 0.25),
    target_accuracy_ratio: float = 0.95,
    thresholds: Sequence[float] | None = None,
) -> pd.DataFrame:
    """Optimize on the supplied grid (default 0 to 1 by 0.05), preferably on validation.

    Ties favor higher accuracy, then lower tau. An unknown B2 cost or unknown
    cost at a feasible threshold prevents certifying a minimum.
    """
    scores = _probabilities(probabilities, len(eval_df))
    correct, costs = _observations(eval_df)
    grid = _grid(_DEFAULT_GRID if thresholds is None else thresholds)
    ratio = validate_threshold(target_accuracy_ratio)
    b2_accuracy = _full_accuracy(correct[:, 2])
    records = []
    for multiplier in pro_price_multipliers:
        if isinstance(multiplier, (bool, np.bool_)) or not isinstance(multiplier, Real):
            raise ValueError("Pro price multipliers must be positive finite numbers")
        try:
            mult = float(multiplier)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Pro price multipliers must be positive finite numbers") from exc
        if not math.isfinite(mult) or mult <= 0.0:
            raise ValueError("Pro price multipliers must be positive finite numbers")
        scaled = costs.copy()
        scaled[:, 2] *= mult
        b2_cost = total_cost(scaled[:, 2])
        best = {}
        if b2_accuracy is not None and b2_cost is not None:
            target_acc = ratio * b2_accuracy
            feasible = [row for row in _sweep(scores, correct, scaled, grid)
                        if row["accuracy"] is not None and _gte_tol(row["accuracy"], target_acc)]
            if feasible and all(row["total_cost_usd"] is not None for row in feasible):
                min_cost = min(row["total_cost_usd"] for row in feasible)
                tied_cost = [
                    row for row in feasible
                    if math.isclose(row["total_cost_usd"], min_cost, rel_tol=_FLOAT_TOL, abs_tol=_FLOAT_TOL)
                ]
                max_acc = max(row["accuracy"] for row in tied_cost)
                tied_acc = [
                    row for row in tied_cost
                    if math.isclose(row["accuracy"], max_acc, rel_tol=_FLOAT_TOL, abs_tol=_FLOAT_TOL)
                ]
                best = min(tied_acc, key=lambda row: row["threshold"])
        records.append({
            "pro_price_multiplier": mult,
            "optimal_tau": best.get("threshold"), "achieved_accuracy": best.get("accuracy"),
            "total_cost_usd": best.get("total_cost_usd"), "b2_cost_usd": b2_cost,
            "cost_ratio_vs_b2": best["total_cost_usd"] / b2_cost if best and b2_cost else None,
            **{key: best.get(key) for key in _PERCENTAGES},
        })
    return _table(records)


def plot_ablation_figures(
    results: Mapping[str, pd.DataFrame], out_dir: str | Path,
) -> dict[str, Path]:
    """Plot train_size, tier_count (the comparison table), loso and price_sensitivity.

    A tier sweep's own ``comparison`` key is also accepted. Undefined points
    leave gaps, and a wholly undefined metric is never drawn as a zero.
    """
    output = Path(out_dir)
    output.mkdir(parents=True, exist_ok=True)
    scores = {"local_auc": "Local AUC", "apgr": "APGR", "accuracy": "Accuracy", "cpt_80": "CPT 80%"}
    specs = {
        "train_size": ("fraction", "Training group fraction", "Score", scores),
        "tier_count": ("threshold", "Routing threshold τ", "Savings from local (USD)",
                       {"local_cost_savings_usd": "Two-tier cost − three-tier cost"}),
        "loso": ("held_out_source", "Held-out source", "Score", scores),
        "price_sensitivity": ("pro_price_multiplier", "Pro price multiplier", "Optimal threshold τ",
                              {"optimal_tau": "Minimum-cost threshold"}),
    }
    paths = {}
    for name, (axis, xlabel, ylabel, metrics) in specs.items():
        frame = results.get(name)
        if name == "tier_count" and frame is None:
            frame = results.get("comparison")
        if frame is None or frame.empty or axis not in frame:
            continue
        plot_frame = frame.loc[frame[axis].notna()].copy()
        if name == "loso":
            x_series = plot_frame[axis].astype(str)
        else:
            x_numeric = pd.to_numeric(plot_frame[axis], errors="coerce")
            finite_mask = x_numeric.notna() & np.isfinite(x_numeric.to_numpy(dtype=float))
            plot_frame = plot_frame.loc[finite_mask].assign(_plot_x=x_numeric.loc[finite_mask]).sort_values("_plot_x")
            x_series = plot_frame["_plot_x"]
        figure, axes = plt.subplots(figsize=(7.5, 4.5), layout="constrained")
        try:
            if not plot_frame.empty:
                for column, label in metrics.items():
                    if column not in plot_frame or not plot_frame[column].notna().any():
                        continue
                    values = plot_frame[column].to_numpy(dtype=float, na_value=np.nan)
                    axes.plot(x_series, values, marker="o", label=label,
                              linestyle="none" if name == "loso" else "-")
            if axes.lines:
                axes.legend(frameon=False)
            else:
                axes.text(0.5, 0.5, "No defined metrics", transform=axes.transAxes, ha="center")
            axes.set(xlabel=xlabel, ylabel=ylabel, title=name.replace("_", " ").title() + " ablation")
            axes.grid(alpha=0.25)
            if name == "loso":
                axes.tick_params(axis="x", labelrotation=15)
            paths[name] = output / f"{name}_ablation.png"
            figure.savefig(paths[name], dpi=150)
        finally:
            plt.close(figure)
    return paths
