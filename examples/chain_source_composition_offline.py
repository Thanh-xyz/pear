"""Synthetic source-composition counterexample; no inference or network calls."""
from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence

from eval.chain_comparison import compare_chain_logs


def identity(row):
    """Use the public comparator's verbatim ID and normalized mode identity."""
    return row["split"], row["id"], row.get("tutor_mode", row.get("mode"))


def fixed_fixture():
    """Weights are a declared target population, not estimated from outcomes."""
    records, manifest = [], []

    def add(id_, source, outcomes, error=False):
        meta = dict(id=id_, split="val", mode="full", source=source)
        manifest.append(meta)
        for config, correct in outcomes.items():
            row = dict(meta, config=config, correct=correct,
                       final_text=None if error else "synthetic")
            if error:
                row["error"] = "synthetic transport failure"
            records.append(row)

    add("e1", "easy", {"C0": False, "C2": True})
    add("e2", "easy", {"C0": False, "C2": True})
    add("h1", "hard", {"C0": True, "C2": True})
    add("h2", "hard", {"C0": True, "C2": False})
    add("unknown", "easy", {"C0": None, "C2": None})
    add("error", "hard", {"C0": None, "C2": None}, error=True)
    for i in range(8):
        add(f"left-{i}", "easy", {"C0": True})
        add(f"right-{i}", "hard", {"C2": False})
    return dict(records=records, manifest=manifest,
                source_weights={"easy": .75, "hard": .25})


def analyze(records: Sequence[Mapping], manifest: Sequence[Mapping],
            source_weights: Mapping[str, float]):
    """Compare one split/mode only; absent target strata never get renormalized."""
    records, manifest = list(records), list(manifest)
    # Validate every supplied log with production code before any selection.
    overall = compare_chain_logs(records, left_config="C0", right_config="C2")
    sources = {}
    for row in manifest:
        key = identity(row)
        source = row.get("source")
        if (not isinstance(key[0], str) or not isinstance(key[1], str)
                or key[2] not in (None, "full", "hint")
                or not isinstance(source, str) or not source.strip()):
            raise ValueError("invalid source manifest identity/source")
        if "mode" in row and "tutor_mode" in row and row["mode"] != row["tutor_mode"]:
            raise ValueError("conflicting manifest mode")
        if key in sources and sources[key] != source:
            raise ValueError("conflicting source for identity")
        sources[key] = source
    if not sources:
        raise ValueError("missing source manifest")
    if len({(k[0], k[2]) for k in sources}) != 1:
        raise ValueError("one split/mode required")
    for row in records:
        key = identity(row)
        if key not in sources:
            raise ValueError("missing source manifest identity")
        if "source" in row and row["source"] != sources[key]:
            raise ValueError("conflicting record source")
    if set(source_weights) != set(sources.values()):
        raise ValueError("weights must cover exactly the manifest sources")
    if any(isinstance(w, bool) or not isinstance(w, (float, int))
           or not math.isfinite(w) or w <= 0 for w in source_weights.values()):
        raise ValueError("weights must be finite positive numbers")
    if not math.isclose(sum(source_weights.values()), 1., rel_tol=0., abs_tol=1e-12):
        raise ValueError("weights must sum to one")
    left = {identity(r) for r in records if r["config"] == "C0"}
    right = {identity(r) for r in records if r["config"] == "C2"}
    common = left & right
    common_scope = compare_chain_logs(
        [r for r in records if identity(r) in common],
        left_config="C0", right_config="C2")
    strata = {}
    for source in sorted(source_weights):
        group = [r for r in records if sources[identity(r)] == source]
        result = compare_chain_logs(group, left_config="C0", right_config="C2")
        n_target = sum(s == source for s in sources.values())
        result["coverage"] = dict(
            n_manifest=n_target,
            left_observed=result["n_left"], right_observed=result["n_right"],
            left_observed_fraction=result["n_left"] / n_target,
            right_observed_fraction=result["n_right"] / n_target,
            left_graded_pair_fraction=(result["n_pair_graded"] / result["n_left"]
                                       if result["n_left"] else None),
            right_graded_pair_fraction=(result["n_pair_graded"] / result["n_right"]
                                        if result["n_right"] else None))
        strata[source] = result
    missing = [s for s in strata if strata[s]["delta_accuracy"] is None]
    weighted = (None if missing else sum(
        source_weights[s] * strata[s]["delta_accuracy"] for s in sorted(strata)))
    # Deliberately naive WARNING ONLY: distinct marginal scopes/denominators.
    marginals = {}
    for config in ("C0", "C2"):
        graded = [r for r in records if r["config"] == config
                  and not r.get("error") and type(r.get("correct")) is bool]
        marginals[config] = dict(n_graded=len(graded),
            accuracy=sum(r["correct"] for r in graded) / len(graded) if graded else None)
    a, b = marginals["C0"]["accuracy"], marginals["C2"]["accuracy"]
    return dict(overall=overall, common_scope=common_scope, by_source=strata,
                source_weights=dict(sorted(source_weights.items())),
                weighted_delta=weighted, missing_weighted_sources=missing,
                naive_warning=dict(not_an_official_metric=True, marginals=marginals,
                    right_minus_left=None if a is None or b is None else b - a),
                limitation="Synthetic only; no confidence intervals or real-chain superiority claim. "
                           "Unknown cost/latency remain null. No inference performed.")


def run_example():
    return analyze(**fixed_fixture())


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, ensure_ascii=False, allow_nan=False))
