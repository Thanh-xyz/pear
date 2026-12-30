#!/usr/bin/env python3
"""Offline val-only comparison of direct routing and cascade policies.

This module deliberately evaluates only the intersection of the PhoBERT val
prediction IDs and assigned cascade labels.  A cascade label exposes a tier's
correctness only when that tier was invoked; skipped tiers remain ``None``.
Consequently every policy reports a lower/upper accuracy bound instead of
turning an unobserved tier into an error.

No model or provider is called.  Costs and cumulative model latency are kept
unknown unless the input rows contain complete per-tier telemetry.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import sys
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.routers.base import Router


TIERS = ("local", "flash", "pro")
DEFAULT_ROUTER_MANIFEST = ROOT / "report/results/router-summary-val-20261227/manifest.json"
DEFAULT_CASCADE = ROOT / "data/processed/audits/2026-12-26/cascade-export/labels-cascade.jsonl"
DEFAULT_PREDICTIONS = ROOT / "models/phobert_router/val_predictions_phobert.jsonl"
DEFAULT_OUTPUT = ROOT / "report/results/hybrid-cascade-val-20261230"
THRESHOLDS = tuple(round(i / 100, 2) for i in range(101))


_SIMULATE_SPEC = importlib.util.spec_from_file_location("_nlp_eval_simulate", ROOT / "eval/simulate.py")
if _SIMULATE_SPEC is None or _SIMULATE_SPEC.loader is None:  # pragma: no cover - repository invariant
    raise ImportError("Cannot load eval/simulate.py")
_SIMULATE_MODULE = importlib.util.module_from_spec(_SIMULATE_SPEC)
_SIMULATE_SPEC.loader.exec_module(_SIMULATE_MODULE)
simulate_router = _SIMULATE_MODULE.simulate_router


def sha256_file(path: Path) -> str:
    digest = sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _iter_jsonl(path: Path):
    with Path(path).open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"JSONL object required at {path}:{line_no}")
            yield value


def _jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for value in _iter_jsonl(path):
        rows.append(value)
    return rows


def _manifest_path(manifest: Mapping[str, Any], needle: str) -> Path | None:
    inputs = manifest.get("inputs", {})
    if not isinstance(inputs, Mapping):
        return None
    for value in inputs.values():
        candidate = value.get("path") if isinstance(value, Mapping) else value
        if isinstance(candidate, str) and needle in candidate:
            path = Path(candidate)
            return path if path.is_absolute() else ROOT / path
    return None


def resolve_inputs(
    router_manifest: Path = DEFAULT_ROUTER_MANIFEST,
    cascade_path: Path | None = None,
    predictions_path: Path | None = None,
) -> tuple[Path, Path, Path]:
    """Resolve val inputs from the router-summary manifest, with pinned fallbacks."""
    manifest = json.loads(Path(router_manifest).read_text(encoding="utf-8"))
    labels = cascade_path or _manifest_path(manifest, "labels-cascade.jsonl") or DEFAULT_CASCADE
    predictions = predictions_path or _manifest_path(manifest, "val_predictions_phobert.jsonl") or DEFAULT_PREDICTIONS
    return Path(labels), Path(predictions), Path(router_manifest)


def _probability(value: Any, field: str, row_id: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric for {row_id}")
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{field} must be finite in [0,1] for {row_id}")
    return value


def _cascade_correctness(label: int) -> dict[str, bool | None]:
    if type(label) is not int or label not in range(4):
        raise ValueError("cascade label must be an integer in [0,3]")
    return {
        "correct_local": label == 0,
        "correct_flash": None if label == 0 else label == 1,
        "correct_pro": None if label < 2 else label == 2,
    }


def load_val_frame(cascade_path: Path, predictions_path: Path) -> pd.DataFrame:
    """Load an ID-only val join without opening the dataset/test split.

    ``val_predictions_phobert.jsonl`` defines the val scope.  Cascade rows
    outside that ID set are discarded, so test rows in the held-out export are
    never included in the evaluation frame.
    """
    predictions = _jsonl(predictions_path)
    pred_by_id: dict[str, dict[str, Any]] = {}
    for row in predictions:
        row_id = row.get("id")
        if not isinstance(row_id, str) or not row_id.strip() or row_id in pred_by_id:
            raise ValueError("PhoBERT prediction IDs must be unique nonempty strings")
        for tier in TIERS:
            _probability(row.get(f"p_{tier}"), f"p_{tier}", row_id)
        if not isinstance(row.get("source"), str) or not row["source"].strip():
            raise ValueError(f"Missing source for {row_id}")
        pred_by_id[row_id] = row

    # Stream the held-out export and retain only IDs declared by the val
    # prediction file.  This avoids keeping or evaluating any test record from
    # the combined held-out cascade export.
    label_by_id: dict[str, dict[str, Any]] = {}
    for row in _iter_jsonl(cascade_path):
        row_id = row.get("id")
        if not isinstance(row_id, str) or not row_id.strip():
            raise ValueError("Cascade IDs must be nonempty strings")
        if row_id not in pred_by_id:
            continue
        if row_id in label_by_id:
            raise ValueError(f"Duplicate cascade ID: {row_id}")
        label_by_id[row_id] = row

    joined: list[dict[str, Any]] = []
    for row_id, pred in pred_by_id.items():
        label_row = label_by_id.get(row_id)
        # Missing labels are not errors in a val panel, but they are outside
        # the evaluated scope and must be reported by the caller.
        if not label_row or label_row.get("status") != "assigned":
            continue
        correctness = _cascade_correctness(label_row.get("label"))
        # Validate the observed prefix where the export provides it.  A
        # skipped slot must stay unknown; never infer it from a prediction.
        for tier in TIERS:
            raw = label_row.get(f"correct_{tier}")
            expected = correctness[f"correct_{tier}"]
            if raw is not None and raw is not expected:
                raise ValueError(f"Cascade correctness mismatch for {row_id}/{tier}")
        record: dict[str, Any] = {
            "id": row_id,
            "group_id": str(pred.get("group_id", "")),
            "source": pred["source"],
            "split": "val",
            "question": f"id:{row_id}",
            "label": int(label_row["label"]),
        }
        for tier in TIERS:
            record[f"p_{tier}"] = _probability(pred[f"p_{tier}"], f"p_{tier}", row_id)
            record[f"correct_{tier}"] = correctness[f"correct_{tier}"]
        # Optional telemetry is accepted but never fabricated.  The real
        # val prediction file has no such columns, hence the resulting nulls.
        for tier in TIERS:
            for field in ("cost_usd", "latency_s"):
                key = f"{field}_{tier}"
                record[key] = pred.get(key)
        joined.append(record)

    if not joined:
        raise ValueError("No assigned val IDs matched between cascade labels and PhoBERT predictions")
    frame = pd.DataFrame(joined)
    if frame.id.duplicated().any():
        raise ValueError("Joined val IDs must be unique")
    return frame.reset_index(drop=True)


class _PhoBERTRouter(Router):
    """Small in-memory adapter for ``eval.simulate.simulate_router``."""

    def __init__(self, probabilities: Mapping[str, Mapping[str, float]]) -> None:
        self._probabilities = {key: dict(value) for key, value in probabilities.items()}

    def predict_proba(self, questions: Sequence[str]) -> np.ndarray:
        result = []
        for question in questions:
            if not question.startswith("id:"):
                raise ValueError("Expected ID-backed question")
            row_id = question[3:]
            result.append([self._probabilities[tier][row_id] for tier in TIERS])
        return np.asarray(result, dtype=float)


def _router_tiers(frame: pd.DataFrame, threshold: float) -> list[str]:
    probabilities = frame[[f"p_{tier}" for tier in TIERS]].to_numpy(dtype=float)
    result: list[str] = []
    for row in probabilities:
        eligible = row >= threshold
        # Match Router.route in src/routers/base.py: the first eligible tier
        # wins (the boolean eligibility vector, not the largest raw score).
        result.append(TIERS[int(np.argmax(eligible))] if eligible.any() else "pro")
    return result


def _eval_simulate_router_tiers(frame: pd.DataFrame, threshold: float) -> list[str]:
    """Use the shared simulator for direct-router dispatch validation."""
    rows = frame[["id", "source", "split", "question"] +
                 [f"correct_{tier}" for tier in TIERS] +
                 [f"cost_usd_{tier}" for tier in TIERS] +
                 [f"latency_s_{tier}" for tier in TIERS]].to_dict("records")
    probabilities = {tier: frame[f"p_{tier}"].tolist() for tier in TIERS}
    # The adapter keys by ID, while eval/simulate passes question strings.
    router = _PhoBERTRouter({tier: {row_id: value for row_id, value in zip(frame.id, probabilities[tier])}
                             for tier in TIERS})
    _, details = simulate_router(router, rows, [threshold], measure_overhead=False)
    return [TIERS[int(index)] for index in details.sort_values("id", key=lambda s: s.map({v: i for i, v in enumerate(frame.id)})).tier_index]


def _value(row: Mapping[str, Any], key: str) -> float | None:
    value = row.get(key)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be numeric or null")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{key} must be finite and nonnegative")
    return value


def _policy_tiers(frame: pd.DataFrame, policy: str, threshold: float | None) -> list[tuple[list[str], str]]:
    if policy == "always_pro":
        return [(["pro"], "pro") for _ in range(len(frame))]
    if policy == "pure_cascade":
        result = []
        for label in frame.label.tolist():
            final_index = min(int(label), len(TIERS) - 1)
            result.append((list(TIERS[: final_index + 1]), TIERS[final_index]))
        return result
    if threshold is None:
        raise ValueError(f"{policy} requires a threshold")
    if policy == "router":
        routes = _eval_simulate_router_tiers(frame, threshold)
        return [([tier], tier) for tier in routes]
    if policy == "hybrid_cascade":
        result = []
        for p_local, p_flash in zip(frame.p_local, frame.p_flash):
            if p_local >= threshold:
                result.append((["local"], "local"))
            elif p_flash >= threshold:
                result.append((["flash"], "flash"))
            else:
                result.append((["flash", "pro"], "pro"))
        return result
    raise ValueError(f"Unknown policy: {policy}")


def evaluate_policy(frame: pd.DataFrame, policy: str, threshold: float | None = None) -> tuple[dict[str, Any], pd.DataFrame]:
    """Evaluate one policy and return (summary, per-ID details)."""
    if threshold is not None and not 0 <= float(threshold) <= 1:
        raise ValueError("threshold must be in [0,1]")
    paths = _policy_tiers(frame, policy, threshold)
    records: list[dict[str, Any]] = []
    for row, (invoked, final_tier) in zip(frame.to_dict("records"), paths):
        correctness = row.get(f"correct_{final_tier}")
        known_costs = [_value(row, f"cost_usd_{tier}") for tier in invoked]
        known_lats = [_value(row, f"latency_s_{tier}") for tier in invoked]
        cost_complete = all(value is not None for value in known_costs)
        lat_complete = all(value is not None for value in known_lats)
        records.append({
            "policy": policy,
            "id": row["id"],
            "source": row["source"],
            "threshold": None if threshold is None else float(threshold),
            "invoked_tiers": "+".join(invoked),
            "final_tier": final_tier,
            "correct": correctness,
            "correctness_status": "observed" if correctness is not None else "unknown_skipped",
            "cost_usd_total": float(sum(known_costs)) if cost_complete else None,
            "latency_s_total": float(sum(known_lats)) if lat_complete else None,
            "cost_known_subtotal_usd": float(sum(x for x in known_costs if x is not None)) if any(x is not None for x in known_costs) else None,
            "latency_known_subtotal_s": float(sum(x for x in known_lats if x is not None)) if any(x is not None for x in known_lats) else None,
        })
    details = pd.DataFrame(records)
    n = len(details)
    observed = details["correct"].notna()
    known_correct = int(details.loc[observed, "correct"].astype(bool).sum())
    unknown = int((~observed).sum())
    known = int(observed.sum())
    cost_complete = details["cost_usd_total"].notna()
    lat_complete = details["latency_s_total"].notna()
    invocations = details["invoked_tiers"].str.split("+")
    final_counts = details["final_tier"].value_counts().to_dict()
    summary: dict[str, Any] = {
        "policy": policy,
        "threshold": None if threshold is None else float(threshold),
        "rows": n,
        "correct_observed": known,
        "correct_missing": unknown,
        "known_correct": known_correct,
        "accuracy_known_observed": float(known_correct / known) if known else None,
        "accuracy_lower_bound": float(known_correct / n) if n else None,
        "accuracy_upper_bound": float((known_correct + unknown) / n) if n else None,
        "skipped_or_unknown_not_counted_as_wrong": unknown,
        "cost_usd_total": float(details.loc[cost_complete, "cost_usd_total"].sum()) if bool(cost_complete.all()) and n else None,
        "cost_known_subtotal_usd": float(details["cost_known_subtotal_usd"].dropna().sum()) if details["cost_known_subtotal_usd"].notna().any() else None,
        "cost_missing_rows": int((~cost_complete).sum()),
        "latency_total_s": float(details.loc[lat_complete, "latency_s_total"].sum()) if bool(lat_complete.all()) and n else None,
        "latency_known_subtotal_s": float(details["latency_known_subtotal_s"].dropna().sum()) if details["latency_known_subtotal_s"].notna().any() else None,
        "latency_missing_rows": int((~lat_complete).sum()),
        "final_tier_counts": {tier: int(final_counts.get(tier, 0)) for tier in TIERS},
        "final_tier_shares": {tier: float(final_counts.get(tier, 0) / n) if n else None for tier in TIERS},
        "tier_invocation_rates": {
            tier: float(sum(tier in path for path in invocations) / n) if n else None for tier in TIERS
        },
        "mean_tiers_invoked": float(invocations.map(len).mean()) if n else None,
        "cost_basis": "unknown_no_complete_per_tier_val_telemetry" if not cost_complete.all() else "per_tier_input_telemetry",
        "latency_basis": "unknown_no_complete_per_tier_val_telemetry" if not lat_complete.all() else "per_tier_input_telemetry",
    }
    return summary, details


def _select_threshold(candidates: Iterable[dict[str, Any]]) -> dict[str, Any]:
    rows = list(candidates)
    if not rows:
        raise ValueError("No threshold candidates")
    # Accuracy bounds are the primary objective.  The tie-breakers are
    # deterministic and do not pretend that an unavailable cost is zero.
    return max(rows, key=lambda row: (
        row["accuracy_lower_bound"],
        row["accuracy_upper_bound"],
        -row["mean_tiers_invoked"],
        -row["threshold"],
    ))


def run(
    *,
    cascade_path: Path = DEFAULT_CASCADE,
    predictions_path: Path = DEFAULT_PREDICTIONS,
    router_manifest: Path = DEFAULT_ROUTER_MANIFEST,
    output_dir: Path = DEFAULT_OUTPUT,
    thresholds: Sequence[float] = THRESHOLDS,
) -> dict[str, Any]:
    frame = load_val_frame(Path(cascade_path), Path(predictions_path))
    threshold_rows: list[dict[str, Any]] = []
    for threshold in thresholds:
        for policy in ("router", "hybrid_cascade"):
            summary, _ = evaluate_policy(frame, policy, float(threshold))
            threshold_rows.append(summary)
    selected = {
        policy: _select_threshold([row for row in threshold_rows if row["policy"] == policy])
        for policy in ("router", "hybrid_cascade")
    }
    policy_summaries = [evaluate_policy(frame, "always_pro")[0], evaluate_policy(frame, "pure_cascade")[0],
                        selected["router"], selected["hybrid_cascade"]]
    detail_frames = [evaluate_policy(frame, "always_pro")[1], evaluate_policy(frame, "pure_cascade")[1],
                     evaluate_policy(frame, "router", selected["router"]["threshold"])[1],
                     evaluate_policy(frame, "hybrid_cascade", selected["hybrid_cascade"]["threshold"])[1]]

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_payload = {
        "task_id": "AP14004",
        "scope": "val only; prediction IDs intersect assigned cascade labels; test metrics not used",
        "rows": len(frame),
        "label_counts": {str(k): int(v) for k, v in frame.label.value_counts().sort_index().items()},
        "source_counts": {str(k): int(v) for k, v in frame.source.value_counts().sort_index().items()},
        "split_counts": {str(k): int(v) for k, v in frame.split.value_counts().sort_index().items()},
        "threshold_selection": {
            policy: {
                "selected_threshold": selected[policy]["threshold"],
                "selection": "maximize accuracy_lower_bound, then accuracy_upper_bound, then minimize mean_tiers_invoked",
                "in_sample": True,
                "grid_size": len(thresholds),
            } for policy in selected
        },
        "policies": policy_summaries,
        "limits": [
            "Skipped cascade tiers remain unknown; accuracy bounds are lower=known correct/n and upper=(known correct+unknown)/n.",
            "No complete per-tier val cost or latency telemetry was supplied; cumulative cost and latency are null.",
            "Thresholds were selected on this val frame and are in-sample, not a held-out estimate.",
        ],
    }
    (output_dir / "summary.json").write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pd.DataFrame(policy_summaries).to_csv(output_dir / "summary.csv", index=False)
    detail_records = [record for details in detail_frames for record in details.to_dict("records")]
    pd.DataFrame(detail_records).to_csv(output_dir / "details.csv", index=False)
    pd.DataFrame(threshold_rows).to_csv(output_dir / "threshold_sweep.csv", index=False)

    manifest_inputs = {
        "cascade_labels": {"path": str(Path(cascade_path).relative_to(ROOT)), "sha256": sha256_file(Path(cascade_path))},
        "phobert_val_predictions": {"path": str(Path(predictions_path).relative_to(ROOT)), "sha256": sha256_file(Path(predictions_path))},
        "router_summary_manifest": {"path": str(Path(router_manifest).relative_to(ROOT)), "sha256": sha256_file(Path(router_manifest))},
        "eval_simulate": {"path": "eval/simulate.py", "sha256": sha256_file(ROOT / "eval/simulate.py")},
    }
    output_files = ["summary.json", "summary.csv", "details.csv", "threshold_sweep.csv"]
    manifest = {
        "task_id": "AP14004",
        "scope": summary_payload["scope"],
        "rows_used": len(frame),
        "input_files": manifest_inputs,
        "outputs": {name: sha256_file(output_dir / name) for name in output_files},
        "threshold_selection": summary_payload["threshold_selection"],
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary_payload


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cascade", type=Path, default=None)
    parser.add_argument("--predictions", type=Path, default=None)
    parser.add_argument("--router-manifest", type=Path, default=DEFAULT_ROUTER_MANIFEST)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    labels, predictions, manifest = resolve_inputs(args.router_manifest, args.cascade, args.predictions)
    result = run(cascade_path=labels, predictions_path=predictions,
                 router_manifest=manifest, output_dir=args.output_dir)
    print(json.dumps({"rows": result["rows"], "policies": result["policies"],
                      "threshold_selection": result["threshold_selection"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
