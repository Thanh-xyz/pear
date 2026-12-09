import hashlib
import json

import pandas as pd
import pytest

from src.features import FEATURE_COLUMNS, extract_question_features
from src.labeling import LATENCY_SCOPE, TIERS
from src.r1_tree_development import build_r1_tree_development


QUESTIONS = [
    "Tính 2 + 2.",
    "Chứng minh tam giác ABC cân.",
] * 35


def _write_inputs(tmp_path, *, incomplete=False):
    tmp_path.mkdir(parents=True, exist_ok=True)
    feature_rows = []
    for index, question in enumerate(QUESTIONS):
        features = extract_question_features([question]).iloc[0].to_dict()
        feature_rows.append({
            "id": f"synthetic-{index}", "source": "source-a" if index % 2 == 0 else "source-b",
            "split": "train", "group_id": f"group-{min(index, 68)}",
            **features,
            "question_sha256": hashlib.sha256(question.encode()).hexdigest(),
            "question": question,
        })
    feature_frame = pd.DataFrame(feature_rows,
        columns=["id", "source", "split", "group_id", *FEATURE_COLUMNS,
                 "question_sha256", "question"])
    feature_csv = tmp_path / "features.csv"
    feature_frame.to_csv(feature_csv, index=False)

    audit = {
        "status": "TEXT_FEATURES_PREPARATION_ONLY",
        "scope_rows": 70,
        "scope_groups": 69,
        "split": "train",
        "dataset_version": "synthetic-test-only",
        "dataset_sha256": "a" * 64,
        "tables": {"features": feature_frame.to_dict("records")},
    }
    audit_path = tmp_path / "feature-audit.json"
    audit_path.write_text(json.dumps(audit))

    response_rows = []
    for index in range(70):
        local = index % 2 == 0
        flash = index % 2 == 1
        pro = True
        for tier, correct in zip(TIERS, (local, flash, pro)):
            response_rows.append({
                "id": f"synthetic-{index}", "source": "source-a" if index % 2 == 0 else "source-b",
                "tier": tier, "correct": correct, "cost_usd": 0.0001,
                "latency_s": 1.0, "recorded_latency_scope": LATENCY_SCOPE,
            })
    if incomplete:
        response_rows.pop()
    response_path = tmp_path / "responses.csv"
    pd.DataFrame(response_rows).to_csv(response_path, index=False)
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    return audit_path, sha(audit_path), feature_csv, sha(feature_csv), response_path, sha(response_path)


def test_shared_development_audit_is_train_only_group_oof_and_leakage_safe(tmp_path):
    inputs = _write_inputs(tmp_path)
    audit, tables, model = build_r1_tree_development(*inputs)

    assert audit["status"] == "TRAIN70_R1_TREE_DEVELOPMENT_ONLY"
    assert audit["scope_rows"] == 70 and audit["scope_groups"] == 69
    assert audit["feature_columns"] == list(FEATURE_COLUMNS)
    assert audit["provider_requests"] == audit["generation_calls"] == 0
    assert audit["heldout_metrics"] is None
    assert len(tables["support"]) == 3
    assert len(tables["group_oof_folds"]) == 5
    assert tables["group_oof_folds"].cross_split_groups.eq(0).all()
    assert len(tables["routes"]) == 70
    assert tables["routes"].preview_status.eq("not_reviewed").all()
    assert {"id", "source", "group_id", "question", "gold", "label"}.isdisjoint(model.feature_names_in_)
    assert set(model.estimators_) == set(TIERS)
    assert all(estimator.max_depth == 4 for estimator in model.estimators_.values())


def test_hash_drift_and_incomplete_response_matrix_are_rejected(tmp_path):
    inputs = list(_write_inputs(tmp_path / "hash"))
    with pytest.raises(ValueError, match="response observations hash drift"):
        build_r1_tree_development(*inputs[:-1], "0" * 64)

    incomplete_inputs = _write_inputs(tmp_path / "incomplete", incomplete=True)
    with pytest.raises(ValueError, match="exactly 210 response slots"):
        build_r1_tree_development(*incomplete_inputs)


@pytest.mark.parametrize("bad_value", ["garbage", 2])
def test_nonbinary_response_is_not_silently_correct(tmp_path, bad_value):
    inputs = list(_write_inputs(tmp_path))
    responses = pd.read_csv(inputs[4]).astype({"correct": object})
    responses.loc[0, "correct"] = bad_value
    responses.to_csv(inputs[4], index=False)
    inputs[5] = hashlib.sha256(inputs[4].read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="correctness must be boolean or 0/1"):
        build_r1_tree_development(*inputs)


@pytest.mark.parametrize("field,value,error", [
    ("question", "Changed text.", "question hash drift"),
    (FEATURE_COLUMNS[0], 99999, "feature value drift"),
])
def test_feature_lineage_is_checked_beyond_external_file_hash(tmp_path, field, value, error):
    inputs = list(_write_inputs(tmp_path))
    rows = pd.read_csv(inputs[2])
    rows.loc[0, field] = value
    rows.to_csv(inputs[2], index=False)
    inputs[3] = hashlib.sha256(inputs[2].read_bytes()).hexdigest()
    with pytest.raises(ValueError, match=error):
        build_r1_tree_development(*inputs)


def test_cli_serializes_tables_and_reloads_same_router(tmp_path, capsys):
    import joblib
    from scripts.audit_r1_tree import main

    inputs = _write_inputs(tmp_path / "inputs")
    output = tmp_path / "analysis"
    names = ("feature-audit", "feature-audit-sha256", "feature-csv", "feature-csv-sha256",
             "response-observations", "response-observations-sha256")
    argv = [arg for name, value in zip(names, inputs) for arg in ("--" + name, str(value))]
    assert main(argv + ["--output-dir", str(output)]) == 0
    audit = json.loads(capsys.readouterr().out)
    assert audit == json.loads((output / "audit.json").read_text())
    assert len(list(output.glob("*.csv"))) == 8
    router = joblib.load(output / "models/r1_tree_router.joblib")
    shared, _, fitted = build_r1_tree_development(*inputs)
    assert audit == shared
    assert (router.predict_proba(QUESTIONS) == fitted.predict_proba(QUESTIONS)).all()
    with pytest.raises(ValueError, match="overwrite"):
        main(argv + ["--output-dir", str(output)])
