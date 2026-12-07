"""Offline interface/simulator preparation, with optional measured router time."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd

from eval.simulate import simulate_router
from src.baselines import _replay
from src.labeling import LATENCY_SCOPE, TIERS, load_dataset
from src.routers.base import ConstantRouter, Router


class FixtureRouter(Router):
    """Hand-specified probabilities for synthetic checks only, never a model."""

    def predict_proba(self, questions):
        probabilities = {"synthetic-a": [.8, .2, .1], "synthetic-b": [.2, .8, .9],
                         "synthetic-c": [.1, .4, .7]}
        return np.array([probabilities[question] for question in questions])


def _records(table):
    return json.loads(table.to_json(orient="records", force_ascii=False, double_precision=15))


def build_simulator_preparation(audit_path, expected_audit_sha256, *, measure_overhead=False):
    audit_path = Path(audit_path).resolve()
    digest = lambda path: sha256(Path(path).read_bytes()).hexdigest()
    if digest(audit_path) != expected_audit_sha256:
        raise ValueError("Pinned input audit hash drift")
    prior = json.loads(audit_path.read_text())
    if (prior.get("status") != "TRAIN70_REVIEWED_DIAGNOSTIC_ONLY"
            or prior.get("scope_rows") != 70 or prior.get("scope_groups") != 69):
        raise ValueError("Expected the frozen train70 development audit")
    for pin in prior["input_pins"]:
        if digest(pin["path"]) != pin["sha256"]:
            raise ValueError("Upstream audit pin drift: " + pin["path"])
    dataset_pin = next(pin for pin in prior["input_pins"] if pin["role"] == "dataset")
    dataset, identity = load_dataset(dataset_pin["path"])
    if any(prior[key] != value for key, value in identity.items()):
        raise ValueError("Dataset identity mismatch")
    metadata = pd.DataFrame(prior["tables"]["question_features"])[["id", "source", "split", "group_id"]]
    if (len(metadata) != 70 or metadata.id.duplicated().any() or not metadata.split.eq("train").all()
            or metadata.group_id.nunique() != 69):
        raise ValueError("Expected all70 unique train IDs/69 groups")
    by_id = dataset.set_index("id")
    selected = by_id.loc[metadata.id].reset_index()
    if any(selected[column].tolist() != metadata[column].tolist() for column in ("source", "split", "group_id")):
        raise ValueError("Question identity differs from audited metadata")
    rows = metadata.copy().reset_index(drop=True)
    rows["question"] = selected.question.tolist()
    observations = pd.DataFrame(prior["tables"]["response_observations"])
    if (len(observations) != 210 or observations.duplicated(["id", "tier"]).any()
            or set(zip(observations.id, observations.tier)) != {(identifier, tier) for identifier in rows.id for tier in TIERS}):
        raise ValueError("Expected exact210 audited response slots")
    for tier in TIERS:
        tier_rows = observations[observations.tier.eq(tier)].set_index("id").loc[rows.id]
        if (tier_rows.source.tolist() != rows.source.tolist()
                or not tier_rows.recorded_latency_scope.eq(LATENCY_SCOPE).all()):
            raise ValueError("Source/normalized latency scope differs from pinned audit")
        for field in ("correct", "cost_usd", "latency_s"):
            rows[field + "_" + tier] = tier_rows[field].tolist()
        rows["latency_scope_" + tier] = LATENCY_SCOPE
    b2 = _replay(rows, ["pro"] * len(rows), "B2_pro")
    train_summary, train_details = simulate_router(ConstantRouter(2), rows, [0, .5, 1],
                                                   measure_overhead=measure_overhead)
    parity = []
    for row in train_summary.to_dict("records"):
        checks = [row["accuracy"] == b2["accuracy"], row["cost_usd"] == b2["cost_usd"],
                  row["model_latency_mean_s"] == b2["latency_mean_s"],
                  row["model_latency_p50_s"] == b2["latency_p50_s"],
                  row["model_latency_p95_s"] == b2["latency_p95_s"],
                  row["tier2_calls"] == len(rows), row["correct_observed"] == len(rows)]
        if not all(checks):
            raise ValueError("AlwaysPro model replay differs from B2 counterpart")
        parity.append(dict(threshold=row["threshold"], model_metrics_match_B2=True))
    synthetic_rows = []
    for i, verdicts in enumerate([(True, False, False), (False, True, True), (False, False, True)]):
        row = dict(id="fixture-" + str(i), source="synthetic_fixture", split="train",
                   question="synthetic-" + "abc"[i])
        for tier, correct, cost, latency in zip(TIERS, verdicts, [0., .1, .5], [1 + i, 4 + i, 7 + i]):
            row.update({"correct_" + tier: correct, "cost_usd_" + tier: cost,
                        "latency_s_" + tier: float(latency), "latency_scope_" + tier: LATENCY_SCOPE})
        synthetic_rows.append(row)
    synthetic_summary, synthetic_details = simulate_router(FixtureRouter(), synthetic_rows, [0, .5, .85, 1],
                                                           measure_overhead=False)
    tables = dict(synthetic_probabilities=pd.DataFrame([
        dict(question="synthetic-a", p_local=.8, p_flash=.2, p_pro=.1),
        dict(question="synthetic-b", p_local=.2, p_flash=.8, p_pro=.9),
        dict(question="synthetic-c", p_local=.1, p_flash=.4, p_pro=.7)]),
        synthetic_summary=synthetic_summary, synthetic_details=synthetic_details,
        train70_summary=train_summary, train70_details=train_details,
        b2_counterpart=pd.DataFrame([b2]), parity=pd.DataFrame(parity))
    runtime = ["src/routers/base.py", "eval/simulate.py", "scripts/audit_router_simulator.py"]
    report = dict(task_id="ROUTER-01/INTERFACE-SIMULATOR-PREP",
        status="INTERFACE_SIMULATOR_PREPARATION_ONLY", scope_rows=70, scope_groups=69, split="train",
        seed=42, synthetic_scope_rows=3, measurement_enabled=measure_overhead,
        input_audit=dict(path=str(audit_path), sha256=expected_audit_sha256), **identity,
        runtime_pins=[dict(path=path, sha256=digest(path)) for path in runtime],
        model_latency_scope=LATENCY_SCOPE, billed_cost_usd=None,
        training_runs=0, provider_requests=0, generation_calls=0, heldout_metrics=None,
        limitations=["Synthetic probabilities are hand-specified, not learned or calibrated scores",
                     "Real train70 AlwaysPro replay is a development parity check, not heldout baseline",
                     "Model latency retains collection limiter/counting/retry timing",
                     "Router time is separately measured per question when enabled; unmeasured stays unknown",
                     "Replay plus measured router time does not establish deployment end-to-end latency"],
        tables={name: _records(table) for name, table in tables.items()})
    return report, tables


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--audit-sha256", required=True)
    parser.add_argument("--measure-overhead", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    if args.output_dir and args.output_dir.exists():
        raise ValueError("Refusing to overwrite simulator evidence")
    audit, tables = build_simulator_preparation(args.audit, args.audit_sha256,
                                               measure_overhead=args.measure_overhead)
    text = json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        (args.output_dir / "audit.json").write_text(text)
        for name, table in tables.items():
            table.to_csv(args.output_dir / (name + ".csv"), index=False)
        print(json.dumps(dict(status=audit["status"], scope_rows=70, measurement_enabled=args.measure_overhead)))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
