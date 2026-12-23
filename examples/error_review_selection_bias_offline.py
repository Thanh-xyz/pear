"""Quota selection is not a population error-rate estimate (synthetic/offline)."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import pandas as pd

from eval.error_analysis import summarize_route_errors
from eval.error_review import build_review_packet, export_review_packet
from eval.review_completion import summarize_review_completion


def synthetic_rows(n_under: int = 720, n_over: int = 80, *,
                   n_exact: int = 180, n_label3: int = 20,
                   n_unknown: int = 10) -> list[dict]:
    """No real questions, model calls, or reviewed labels; source can be absent."""
    rows = []
    for count, pred, label in ((n_under, 0, 2), (n_over, 2, 0),
                               (n_exact, 1, 1), (n_label3, 2, 3),
                               (n_unknown, None, 2)):
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError("Synthetic counts must be nonnegative integers")
        for _ in range(count):
            row = {"id": f"synthetic-{len(rows):05d}",
                   "question": "Synthetic routing example, not a reviewed problem",
                   "predicted_tier": pred, "label": label}
            if len(rows) % 2:
                row["source"] = "synthetic"
            rows.append(row)
    return rows


def analyze_population(rows: list[dict], *, seed: int = 42) -> dict:
    """Keep population denominators separate from the quota-selected packet.

    Returns detached packet/completion objects without modifying source rows.
    All rates carry their numerator, denominator and explicit denominator scope.
    Comments are neither evidence of review nor a selection-bias estimator.
    """
    packet = build_review_packet(rows, n_under=30, n_over=20, seed=seed)
    completion = summarize_review_completion(packet, copy.deepcopy(packet))
    overall = summarize_route_errors(rows)["overall"]
    population = []
    for route in ("under_route", "over_route", "exact", "unsolvable_label3",
                  "unknown_excluded"):
        denominator = overall["n_total"] if route == "unknown_excluded" else overall["n_valid"]
        population.append({"scope": "synthetic_population", "metric": route,
                           "numerator": overall[route], "denominator": denominator,
                           "denominator_scope": "all_input_rows" if route == "unknown_excluded"
                           else "all_valid_prediction_label_pairs_including_label3",
                           "rate": overall[route] / denominator if denominator else None})
    errors = overall["under_route"] + overall["over_route"]
    population.append({"scope": "synthetic_population", "metric": "under_or_over_route",
                       "numerator": errors, "denominator": overall["n_valid"],
                       "denominator_scope": "all_valid_prediction_label_pairs_including_label3",
                       "rate": errors / overall["n_valid"] if overall["n_valid"] else None})
    # Conditional error mix is also distinct from an error rate over all pairs.
    for route in ("under_route", "over_route"):
        population.append({"scope": "synthetic_population_error_mix", "metric": route,
                           "numerator": overall[route], "denominator": errors,
                           "denominator_scope": "all_population_under_plus_over_cases",
                           "rate": overall[route] / errors if errors else None})
    selected = []
    for item in completion["by_route"].to_dict(orient="records"):
        denominator = completion["n_selected"]
        selected.append({"scope": "selected_packet_only", "metric": item["route"],
                         "numerator": item["selected"], "denominator": denominator,
                         "denominator_scope": "all_selected_packet_cases",
                         "rate": item["selected"] / denominator if denominator else None,
                         **{key: item[key] for key in ("requested", "available", "selected", "shortfall")}})
    return {"population": pd.DataFrame(population, dtype=object),
            "selected": pd.DataFrame(selected, dtype=object),
            "packet": packet, "completion": completion}


def run_experiment() -> dict[str, dict]:
    """Fixed quotas and seed; change population error mix, not seed or sampler."""
    return {
        "under_heavy": analyze_population(synthetic_rows()),
        "over_heavy": analyze_population(synthetic_rows(80, 720)),
        "shortage": analyze_population(synthetic_rows(7, 3, n_exact=8, n_label3=2, n_unknown=1)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    # Never overwrite an existing output directory or a real review packet.
    args.out.mkdir(parents=True, exist_ok=False)
    for scenario, result in run_experiment().items():
        directory = args.out / scenario
        directory.mkdir()
        for name in ("population", "selected"):
            result[name].to_json(directory / f"{name}.json", orient="records", indent=2)
            print(f"\n{scenario}: {name}\n{result[name].to_string(index=False)}")
        export_review_packet(result["packet"], directory / "packet.jsonl")
        completion = result["completion"]
        for name in ("by_route", "by_source", "pending"):
            completion[name].to_json(directory / f"completion_{name}.json", orient="records", indent=2)
        (directory / "completion_counts.json").write_text(json.dumps({
            key: completion[key] for key in ("packet_hash", "n_input", "n_selected", "n_reviewed", "n_not_reviewed")
        }, indent=2) + "\n", encoding="utf-8")
    print("Synthetic only; selected shares are NOT population error rates. All cases not_reviewed.")


if __name__ == "__main__":
    main()
