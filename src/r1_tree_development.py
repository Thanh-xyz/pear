"""Train-only R1 decision-tree diagnostics on the pinned train70 observations."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from src.features import FEATURE_COLUMNS, extract_question_features
from src.labeling import LATENCY_SCOPE, TIERS
from src.routers.tree import DecisionTreeRouter, TARGET_COLUMNS

TREE_VERSION = "r1-independent-trees-v1"
THRESHOLD = 0.5


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def _check_hash(path, expected, label):
    path = Path(path).resolve()
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"{label} hash drift: {path}")
    return path


def _records(frame):
    return json.loads(frame.to_json(orient="records", force_ascii=False, double_precision=15))


def _display_path(path):
    path = Path(path).resolve()
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def _validate_inputs(feature_audit_path, feature_audit_sha256, feature_csv_path,
                     feature_csv_sha256, response_path, response_sha256):
    feature_audit_path = _check_hash(feature_audit_path, feature_audit_sha256, "feature audit")
    feature_csv_path = _check_hash(feature_csv_path, feature_csv_sha256, "feature CSV")
    response_path = _check_hash(response_path, response_sha256, "response observations")
    audit = json.loads(feature_audit_path.read_text())
    if (audit.get("status") != "TEXT_FEATURES_PREPARATION_ONLY"
            or audit.get("scope_rows") != 70 or audit.get("scope_groups") != 69
            or audit.get("split") != "train"):
        raise ValueError("Expected the pinned train70 feature audit")
    features = pd.read_csv(feature_csv_path, dtype={"id": str, "source": str,
                                                      "split": str, "group_id": str,
                                                      "question_sha256": str, "question": str})
    responses = pd.read_csv(response_path, dtype={"id": str, "source": str, "tier": str})
    missing_features = set(["id", "source", "split", "group_id", "question_sha256", "question", *FEATURE_COLUMNS]) - set(features)
    if missing_features:
        raise ValueError("Feature CSV missing columns: " + ", ".join(sorted(missing_features)))
    if (len(features) != 70 or features.id.nunique() != 70 or not features.split.eq("train").all()
            or features.group_id.nunique() != 69):
        raise ValueError("Expected 70 unique train IDs and 69 groups")
    if features["id"].duplicated().any():
        raise ValueError("Feature IDs must be unique")
    if features.columns.tolist() != ["id", "source", "split", "group_id", *FEATURE_COLUMNS,
                                     "question_sha256", "question"]:
        raise ValueError("Feature CSV columns/order differ from the pinned feature contract")
    audit_features = pd.DataFrame(audit["tables"]["features"])
    if (audit_features.id.astype(str).tolist() != features.id.tolist()
            or audit_features.question_sha256.tolist() != features.question_sha256.tolist()
            or audit_features.group_id.tolist() != features.group_id.tolist()
            or audit_features.source.tolist() != features.source.tolist()):
        raise ValueError("Feature CSV rows differ from the pinned feature audit")
    if (features[["id", "source", "split", "group_id", "question", "question_sha256"]].isna().any().any()
            or not features.question.map(lambda value: isinstance(value, str) and bool(value.strip())).all()
            or features.question.map(lambda value: sha256(value.encode()).hexdigest()).tolist()
            != features.question_sha256.tolist()):
        raise ValueError("Missing identity or question hash drift")
    expected_features = extract_question_features(features.question.tolist())
    for column in FEATURE_COLUMNS:
        actual = pd.to_numeric(features[column], errors="coerce").to_numpy(dtype=float)
        expected = expected_features[column].to_numpy(dtype=float)
        if not np.array_equal(actual, expected):
            raise ValueError(f"Question feature value drift: {column}")
    if (audit_features.question.tolist() != features.question.tolist()
            or audit_features.split.tolist() != features.split.tolist()
            or not audit_features.loc[:, FEATURE_COLUMNS].equals(features.loc[:, FEATURE_COLUMNS])):
        raise ValueError("Feature values differ from the pinned feature audit")
    expected_slots = {(identifier, tier) for identifier in features.id for tier in TIERS}
    if (len(responses) != 210 or responses.duplicated(["id", "tier"]).any()
            or set(zip(responses.id, responses.tier)) != expected_slots):
        raise ValueError("Expected exactly 210 response slots")
    if set(responses.tier) != set(TIERS) or responses.correct.isna().any():
        raise ValueError("Responses must contain nonmissing local/flash/pro correctness")
    if not responses.correct.map(lambda value: isinstance(value, (bool, np.bool_))
                                or (isinstance(value, (int, float)) and value in (0, 1))).all():
        raise ValueError("Response correctness must be boolean or 0/1")
    if not responses.recorded_latency_scope.eq(LATENCY_SCOPE).all():
        raise ValueError("Response latency scope drift")
    for tier in TIERS:
        group = responses[responses.tier.eq(tier)].set_index("id").loc[features.id]
        if group.source.tolist() != features.source.tolist():
            raise ValueError("Response source identity drift")
        features["correct_" + tier] = group.correct.astype(bool).tolist()
        features["cost_" + tier] = pd.to_numeric(group.cost_usd, errors="coerce").tolist()
        features["latency_" + tier] = pd.to_numeric(group.latency_s, errors="coerce").tolist()
    return audit, features, responses, (feature_audit_path, feature_csv_path, response_path)


def _fit(rows):
    return DecisionTreeRouter(max_depth=4, random_state=42).fit(rows[["question", *TARGET_COLUMNS]])


def _scores(router, rows):
    return router.predict_proba(rows.question.tolist())


def _dispatch(scores, threshold=THRESHOLD):
    scores = np.asarray(scores, dtype=float)
    result = []
    for row in scores:
        eligible = np.flatnonzero(row >= threshold)
        result.append(int(eligible[0]) if len(eligible) else 2)
    return np.asarray(result, dtype=int)


def _route_metrics(rows, selected, evaluation):
    selected = np.asarray(selected, dtype=int)
    correct = np.array([bool(rows.iloc[i]["correct_" + TIERS[t]]) for i, t in enumerate(selected)])
    costs = np.array([rows.iloc[i]["cost_" + TIERS[t]] for i, t in enumerate(selected)], dtype=float)
    latencies = np.array([rows.iloc[i]["latency_" + TIERS[t]] for i, t in enumerate(selected)], dtype=float)
    known_cost = costs[np.isfinite(costs)]
    known_latency = latencies[np.isfinite(latencies)]
    total = float(known_cost.sum()) if len(known_cost) == len(costs) else None
    return dict(policy=evaluation, evaluation=evaluation, scope_rows=len(rows),
        correct_count=int(correct.sum()), correct_observed=int(correct.size),
        accuracy=float(correct.mean()) if len(correct) else None,
        cost_total_usd=total,
        cost_mean_usd=(total / len(costs)) if total is not None and len(costs) else None,
        cost_missing=int(len(costs) - len(known_cost)),
        latency_observed=int(len(known_latency)), latency_missing=int(len(latencies) - len(known_latency)),
        tier0_calls=int((selected == 0).sum()), tier1_calls=int((selected == 1).sum()),
        tier2_calls=int((selected == 2).sum()), tier0_share=float((selected == 0).mean()),
        tier1_share=float((selected == 1).mean()), tier2_share=float((selected == 2).mean()))


def _baseline_rows(rows):
    result = []
    for index, tier in enumerate(TIERS):
        result.append(_route_metrics(rows, np.full(len(rows), index), "B" + str(index) + "_" + tier))
    return result


def _tree_metrics(rows, scores, evaluation):
    return _route_metrics(rows, _dispatch(scores), evaluation)


def _oof_scores(rows):
    groups = rows.group_id.to_numpy()
    if len(np.unique(groups)) < 5:
        raise ValueError("Need at least five groups for GroupKFold")
    scores = np.empty((len(rows), 3), dtype=float)
    folds = []
    splitter = GroupKFold(n_splits=5)
    for fold, (train_index, test_index) in enumerate(splitter.split(rows, groups=groups), start=1):
        train_groups = set(rows.iloc[train_index].group_id)
        test_groups = set(rows.iloc[test_index].group_id)
        if train_groups & test_groups:
            raise ValueError("GroupKFold split crossed a problem group")
        router = _fit(rows.iloc[train_index].reset_index(drop=True))
        scores[test_index] = _scores(router, rows.iloc[test_index].reset_index(drop=True))
        folds.append(dict(fold=fold, train_rows=len(train_index), test_rows=len(test_index),
                          train_groups=len(train_groups), test_groups=len(test_groups),
                          cross_split_groups=0))
    return scores, pd.DataFrame(folds)


def build_r1_tree_development(feature_audit_path, expected_feature_audit_sha256,
                              feature_csv_path, expected_feature_csv_sha256,
                              response_observations_path, expected_response_observations_sha256,
                              *, measure_overhead=False):
    feature_audit, rows, responses, paths = _validate_inputs(
        feature_audit_path, expected_feature_audit_sha256, feature_csv_path,
        expected_feature_csv_sha256, response_observations_path,
        expected_response_observations_sha256)
    model = _fit(rows)
    in_scores = _scores(model, rows)
    oof_scores, folds = _oof_scores(rows)
    in_selected = _dispatch(in_scores)
    oof_selected = _dispatch(oof_scores)
    measured_overhead = np.full(len(rows), np.nan)
    if measure_overhead:
        for index, question in enumerate(rows.question.tolist()):
            started = perf_counter()
            _dispatch(model.predict_proba([question]))
            measured_overhead[index] = perf_counter() - started

    routes = rows[["id", "source", "split", "group_id", "question_sha256"]].copy()
    for index, tier in enumerate(TIERS):
        routes["p_" + tier + "_in_sample"] = in_scores[:, index]
        routes["p_" + tier + "_group_oof"] = oof_scores[:, index]
    routes["selected_tier_in_sample"] = [TIERS[index] for index in in_selected]
    routes["selected_tier_group_oof"] = [TIERS[index] for index in oof_selected]
    for tier in TIERS:
        routes["correct_" + tier] = rows["correct_" + tier].astype(bool).tolist()
    routes["correct_in_sample"] = [bool(rows.iloc[i]["correct_" + TIERS[t]]) for i, t in enumerate(in_selected)]
    routes["correct_group_oof"] = [bool(rows.iloc[i]["correct_" + TIERS[t]]) for i, t in enumerate(oof_selected)]
    routes["cost_in_sample_usd"] = [rows.iloc[i]["cost_" + TIERS[t]] for i, t in enumerate(in_selected)]
    routes["cost_group_oof_usd"] = [rows.iloc[i]["cost_" + TIERS[t]] for i, t in enumerate(oof_selected)]
    routes["router_overhead_s"] = measured_overhead
    routes["preview_status"] = "not_reviewed"

    support = []
    fit_metrics = []
    importance = []
    rules = []
    for index, tier in enumerate(TIERS):
        target = rows["correct_" + tier].astype(bool)
        support.append(dict(tier=tier, scope_rows=len(rows), correct=int(target.sum()),
                            incorrect=int((~target).sum()), groups=int(rows.group_id.nunique())))
        predicted = in_scores[:, index] >= THRESHOLD
        fit_metrics.append(dict(tier=tier, evaluation="in_sample", scope_rows=len(rows),
            correct=int(target.sum()), incorrect=int((~target).sum()),
            threshold=THRESHOLD, positive_score_count=int(predicted.sum()),
            accuracy=float((predicted == target.to_numpy()).mean()),
            brier_score=float(np.mean((in_scores[:, index] - target.to_numpy(dtype=float)) ** 2))))
        estimator = model.estimators_[tier]
        for feature, value in zip(FEATURE_COLUMNS, estimator.feature_importances_):
            importance.append(dict(tier=tier, feature=feature, importance=float(value)))
        from sklearn.tree import export_text
        rules.append(dict(tier=tier, max_depth=model.max_depth,
                          tree_node_count=int(estimator.tree_.node_count),
                          rules_text=export_text(estimator, feature_names=list(FEATURE_COLUMNS))))
    baseline = _baseline_rows(rows)
    baseline += [_tree_metrics(rows, in_scores, "R1_tree_in_sample_tau_0.5"),
                 _tree_metrics(rows, oof_scores, "R1_tree_group_oof_tau_0.5")]
    group_oof = []
    for tier_index, tier in enumerate(TIERS):
        target = rows["correct_" + tier].to_numpy(dtype=bool)
        prediction = oof_scores[:, tier_index] >= THRESHOLD
        tn = int((~prediction & ~target).sum())
        fp = int((prediction & ~target).sum())
        fn = int((~prediction & target).sum())
        tp = int((prediction & target).sum())
        group_oof.append(dict(tier=tier, scope_rows=len(rows), target_correct=int(target.sum()),
                              target_incorrect=int((~target).sum()), positive_score_count=int(prediction.sum()),
                              true_positive=tp, true_negative=tn, false_positive=fp, false_negative=fn,
                              accuracy=float((prediction == target).mean()),
                              score_mean=float(oof_scores[:, tier_index].mean()),
                              brier_score=float(np.mean((oof_scores[:, tier_index] - target) ** 2)),
                              folds=5, groups=int(rows.group_id.nunique())))

    tables = {"support": pd.DataFrame(support), "fit_metrics": pd.DataFrame(fit_metrics),
              "group_oof_metrics": pd.DataFrame(group_oof), "group_oof_folds": folds,
              "routes": routes, "baseline_comparison": pd.DataFrame(baseline),
              "feature_importance": pd.DataFrame(importance), "tree_rules": pd.DataFrame(rules)}
    runtime = ["src/routers/tree.py", "src/features.py", "src/routers/base.py",
               "src/r1_tree_development.py", "scripts/audit_r1_tree.py"]
    report = dict(task_id="ROUTER-01/R1-TREE-DEVELOPMENT", status="TRAIN70_R1_TREE_DEVELOPMENT_ONLY",
        tree_version=TREE_VERSION, seed=42, split="train", scope_rows=len(rows),
        scope_groups=int(rows.group_id.nunique()), feature_count=len(FEATURE_COLUMNS),
        max_depth=4, threshold=THRESHOLD, final_estimators=3,
        group_kfold_splits=5, cross_validation_estimator_fits=15,
        dataset_version=feature_audit["dataset_version"], dataset_sha256=feature_audit["dataset_sha256"],
        feature_audit=dict(path=str(paths[0]), sha256=expected_feature_audit_sha256),
        feature_csv=dict(path=str(paths[1]), sha256=expected_feature_csv_sha256),
        response_observations=dict(path=str(paths[2]), sha256=expected_response_observations_sha256),
        target_columns=list(TARGET_COLUMNS), feature_columns=list(FEATURE_COLUMNS),
        input_pins=[dict(path=_display_path(path), sha256=digest(path)) for path in paths],
        runtime_pins=[dict(path=path, sha256=digest(path)) for path in runtime],
        measurement_enabled=bool(measure_overhead), measured_dispatches=int(measure_overhead * len(rows)),
        model_training_runs=18, provider_requests=0, generation_calls=0, heldout_metrics=None,
        canonical_label_export=False, calibrated_correctness_probabilities=False,
        limitations=["Train70 development diagnostics only; no val/test/generalization claim",
                     "Per-tier tree scores are uncalibrated leaf fractions, not calibrated probabilities",
                     "Existing reviewed observations were used as targets; no new semantic review",
                     "Cheapest-correct labels remain diagnostic and are not exported canonically",
                     "Costs are logged estimates; billed/hardware cost unknown"],
        tables={name: _records(table) for name, table in tables.items()})
    return report, tables, model
