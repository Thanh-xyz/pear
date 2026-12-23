"""AP227: synthetic subset-membership sensitivity with a fixed classifier/eval."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import socket
from unittest.mock import patch

import numpy as np
import pandas as pd

from eval.ablation import run_train_size_ablation
from examples.train_size_learned_offline import (
    FRACTIONS, TIERS, LearnedRouter, build_fixture, features, validate_scope,
)
from examples.train_size_manifest_offline import canonical_json, content_hash

SEEDS = (11, 23, 37, 53, 71)  # Locked before inspecting evaluation metrics.
CLASSIFIER_SEED = 42
FIXTURE_SEED = 42


@contextmanager
def network_blocked():
    def deny(*args, **kwargs):
        raise RuntimeError("AP227 synthetic offline example: network forbidden")
    with patch.object(socket.socket, "connect", deny), patch.object(
        socket.socket, "connect_ex", deny
    ), patch.object(socket, "create_connection", deny), patch.object(socket, "getaddrinfo", deny):
        yield


class FixedRouter(LearnedRouter):
    """Reuse the learned heads; record their actual training arrays and config."""

    def __init__(self, captures):
        super().__init__(captures, seed=CLASSIFIER_SEED)

    def fit(self, train_df):
        super().fit(train_df)
        self.capture["fit_inputs"] = {
            "X": features(train_df.question).tolist(),
            "y_by_tier": {tier: train_df[f"correct_{tier}"].astype(int).tolist()
                          for tier in TIERS},
        }
        self.capture["fit_arrays_sha256"] = content_hash(self.capture["fit_inputs"])
        self.capture["classifier_parameters"] = [head[-1].get_params() for head in self.heads]
        self.capture["scaler_parameters"] = [head[0].get_params() for head in self.heads]
        return self


def _run(train, evaluation, seeds):
    if len(seeds) < 5 or len(set(seeds)) != len(seeds) or any(
        type(seed) is not int or seed < 0 for seed in seeds
    ):
        raise ValueError("Require at least five unique nonnegative integer sampling seeds")
    validate_scope(train, evaluation)
    fixture = {"train": train.to_dict("records"), "evaluation": evaluation.to_dict("records")}
    evaluation_hash = content_hash(fixture["evaluation"])
    manifests, metrics, predictions = [], [], []
    for seed in seeds:
        captures = []
        table = run_train_size_ablation(
            train, evaluation, lambda: FixedRouter(captures), fractions=FRACTIONS, seed=seed,
        )
        records = json.loads(table.to_json(orient="records", double_precision=15))
        for capture, record in zip(captures, records, strict=True):
            fraction = record["fraction"]
            manifests.append({**capture, "sampling_seed": seed, "fraction": fraction,
                              "n_train_rows": record["n_train_rows"],
                              "n_train_groups": record["n_train_groups"],
                              "evaluation_ids": evaluation.id.tolist(),
                              "evaluation_input_sha256": evaluation_hash})
            metrics.append({"sampling_seed": seed, **record})
            predictions.extend({"sampling_seed": seed, "fraction": fraction, "id": identity,
                                "probabilities": dict(zip(TIERS, scores, strict=True))}
                               for identity, scores in zip(evaluation.id,
                                                          capture["heldout_probabilities"], strict=True))
    summary = []
    metric_names = sorted(set(metrics[0]) - {
        "sampling_seed", "fraction", "n_train_rows", "n_train_groups",
    })
    for fraction in FRACTIONS:
        for name in metric_names:
            values = [row[name] for row in metrics if row["fraction"] == fraction
                      and row[name] is not None]
            summary.append({"fraction": fraction, "metric": name, "n_defined": len(values),
                            "n_seeds": len(seeds),
                            "median": float(np.median(values)) if values else None,
                            "min": min(values) if values else None,
                            "max": max(values) if values else None,
                            "label": "descriptive_subset_seed_sensitivity_not_population_CI"})
    return {
        "task_id": "AP227", "schema_version": 1, "synthetic_only": True,
        "sampling_seeds": sorted(seeds), "fractions": list(FRACTIONS),
        "classifier_random_state": CLASSIFIER_SEED, "fixture_seed": FIXTURE_SEED,
        "fixture": fixture, "fixture_sha256": content_hash(fixture),
        "evaluation_input_sha256": evaluation_hash,
        "manifests": sorted(manifests, key=lambda row: (row["sampling_seed"], row["fraction"])),
        "metrics": sorted(metrics, key=lambda row: (row["sampling_seed"], row["fraction"])),
        "predictions": sorted(predictions, key=lambda row: (row["sampling_seed"], row["fraction"], row["id"])),
        "summary": summary,
        "metric_evaluator": "eval.ablation default evaluator unchanged, fixed grid 0..1 step .05",
        "cost_basis": "illustrative synthetic units, not provider billing",
        "billed_cost_usd": None, "api_usage_tokens": None,
        "warning": "Descriptive subset-membership sensitivity only; not a population CI, best-seed selection, or real-data label-budget recommendation.",
    }


def run_example(output_dir=None, *, train=None, evaluation=None, seeds=SEEDS):
    """In-memory synthetic fixtures only; never load real train/val/test files."""
    with network_blocked():
        if train is None and evaluation is None:
            train, evaluation = build_fixture(FIXTURE_SEED)
        if train is None or evaluation is None:
            raise ValueError("Supply both synthetic train and evaluation frames or neither")
        result = _run(train.copy(deep=True), evaluation.copy(deep=True), tuple(seeds))
        payload = canonical_json(result) + "\n"
        if output_dir is not None:
            directory = Path(output_dir)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "sensitivity.json").write_text(payload, encoding="utf-8")
            pd.DataFrame(result["metrics"]).to_csv(directory / "metrics.csv", index=False, na_rep="unknown")
            pd.DataFrame(result["summary"]).to_csv(directory / "summary.csv", index=False, na_rep="unknown")
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run_example(args.output_dir)
    print(canonical_json({"fixture_sha256": result["fixture_sha256"],
                          "runs": len(result["metrics"]), "summary": result["summary"]}))


if __name__ == "__main__":
    main()
