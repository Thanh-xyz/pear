"""Train-only development replay for a fixed, uncalibrated question rule policy."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from eval.simulate import simulate_router
from src.features import build_question_feature_audit
from src.labeling import LATENCY_SCOPE, TIERS
from src.metrics import summarize_observations
from src.routers.base import ConstantRouter
from src.routers.rule import RuleRouter, rule_spec


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def records(frame):
    return json.loads(frame.to_json(orient="records", force_ascii=False, double_precision=15))


def rule_replay_tables(rows, *, measure_overhead=False):
    """Replay the frozen policy and fixed baselines on exactly the same train rows.

    Baseline overhead is intentionally unmeasured. Only R1 overhead is optionally
    timed; logged model latency stays comparable for all four policies.
    """
    rows = pd.DataFrame(rows).copy(deep=True)
    if rows.empty or "split" not in rows or not rows.split.eq("train").all():
        raise ValueError("R1 development requires a nonempty train-only scope")
    policy = RuleRouter()
    summary, details = simulate_router(policy, rows, [.5], measure_overhead=measure_overhead)
    summary.insert(0, "policy", "R1_fixed_rules_v1")
    explanations = pd.DataFrame(policy.explain(rows.question.tolist()))
    if explanations.tier_index.tolist() != details.tier_index.tolist():
        raise ValueError("Rule explanations disagree with actual dispatch")
    details["rule_id"] = explanations.rule_id.tolist()
    summaries = [summary]
    for index, tier in enumerate(TIERS):
        counterpart, _ = simulate_router(ConstantRouter(index), rows, [.5], measure_overhead=False)
        counterpart.insert(0, "policy", "B" + str(index) + "_" + tier)
        summaries.append(counterpart)
    by_rule = []
    by_source = []
    for column, target in [("rule_id", by_rule), ("source", by_source)]:
        for key, group in details.groupby(column, sort=True):
            metric = summarize_observations(group[["correct", "cost_usd", "model_latency_s"]].rename(
                columns={"model_latency_s": "latency_s"}))
            complete = metric["correct_observed"] == len(group)
            target.append({column: key, "scope_rows": len(group),
                "correct_count": int(group.correct.eq(True).sum()),
                "accuracy": metric["accuracy"] if complete else None,
                "correct_observed": metric["correct_observed"],
                "correct_missing": len(group) - metric["correct_observed"],
                "cost_total_usd": metric["cost_usd"],
                "cost_missing": metric["cost_missing"],
                "known_cost_subtotal_usd": metric["known_cost_subtotal_usd"],
                **{f"tier{i}_calls": int(group.tier.eq(tier).sum()) for i, tier in enumerate(TIERS)}})
    # Include empty branches explicitly so absence never disappears from the audit.
    rules = pd.DataFrame([{"rule_id": rule["rule_id"], "priority": i + 1,
                           "tier": TIERS[rule["tier_index"]]}
                          for i, rule in enumerate(rule_spec()["rules"])])
    by_rule = rules.merge(pd.DataFrame(by_rule), on="rule_id", how="left", validate="one_to_one")
    for field in ["scope_rows", "correct_count", "correct_observed", "correct_missing", "cost_missing",
                  "tier0_calls", "tier1_calls", "tier2_calls"]:
        by_rule[field] = by_rule[field].fillna(0).astype(int)
    return {"summary": pd.DataFrame([row for frame in summaries for row in frame.to_dict("records")]).rename(columns={"cost_usd": "cost_total_usd"}), "routes": details,
            "by_rule": by_rule, "by_source": pd.DataFrame(by_source)}


def build_rule_development(audit_path, expected_audit_sha256, *, measure_overhead=False):
    """Bind to the existing reviewed train70 audit, validating its upstream pins."""
    audit_path = Path(audit_path).resolve()
    feature_audit, feature_tables = build_question_feature_audit(audit_path, expected_audit_sha256)
    prior = json.loads(audit_path.read_text())
    rows = feature_tables["features"][["id", "source", "split", "group_id", "question", "question_sha256"]].copy()
    observations = pd.DataFrame(prior["tables"]["response_observations"])
    expected = {(identifier, tier) for identifier in rows.id for tier in TIERS}
    if (len(observations) != len(expected) or observations.duplicated(["id", "tier"]).any()
            or set(zip(observations.id, observations.tier)) != expected):
        raise ValueError("Expected exactly the pinned 210 train70 response slots")
    for tier in TIERS:
        selected = observations[observations.tier.eq(tier)].set_index("id").loc[rows.id]
        if (selected.source.tolist() != rows.source.tolist()
                or not selected.recorded_latency_scope.eq(LATENCY_SCOPE).all()):
            raise ValueError("Response identity or latency scope drift")
        for field in ["correct", "cost_usd", "latency_s"]:
            rows[field + "_" + tier] = selected[field].tolist()
        rows["latency_scope_" + tier] = LATENCY_SCOPE
    tables = rule_replay_tables(rows, measure_overhead=measure_overhead)
    if tables["routes"].question_sha256.tolist() != rows.question_sha256.tolist():
        raise ValueError("Question hash or row order drift")
    spec = rule_spec()
    runtime = ["src/routers/rule.py", "src/features.py", "src/routers/base.py", "eval/simulate.py",
               "src/rule_routing.py", "scripts/audit_rule_router.py"]
    report = dict(task_id="ROUTER-01/R1-DEVELOPMENT", status="TRAIN70_R1_DEVELOPMENT_ONLY",
        seed=42, split="train", scope_rows=len(rows), scope_groups=int(rows.group_id.nunique()),
        dataset_version=feature_audit["dataset_version"], dataset_sha256=feature_audit["dataset_sha256"],
        input_audit=dict(path=str(audit_path), sha256=expected_audit_sha256),
        upstream_pins=prior["input_pins"],
        runtime_pins=[dict(path=path, sha256=digest(path)) for path in runtime],
        rule_spec=spec, rule_spec_sha256=sha256(json.dumps(spec, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        measurement_enabled=measure_overhead, measured_dispatches=len(rows) if measure_overhead else 0,
        threshold=.5, threshold_semantics="validated_but_fixed_policy_does_not_depend_on_threshold",
        calibrated_correctness_probabilities=False, rule_tuning_runs=0, model_training_runs=0,
        provider_requests=0, generation_calls=0, heldout_metrics=None, billed_cost_usd=None,
        limitations=["Fixed heuristic chosen before replay metrics; cutoffs are assumptions, not empirical optima",
            "Train70 development scope only; no fitting, calibration, tuning or generalization claim",
            "Repeated train observations informed earlier EDA; these results are not independent validation",
            "Costs are logged model estimates, not billing or total local hardware cost",
            "Logged latency includes collection limiter/counting/retries; measured route overhead is separate",
            "Fixed dispatch is not a probability-threshold confidence curve",
            "No production labels or model/router weights exported"],
        tables={name: records(table) for name, table in tables.items()})
    return report, tables
