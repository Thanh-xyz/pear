"""Offline tests of learned toy heads, fit membership and evaluation lock."""
import importlib
import json
import socket

import numpy as np
import pandas as pd
import pytest

from examples import train_size_learned_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, forbidden)


def test_import_has_no_execution_or_writes(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("import side effect")
    with monkeypatch.context() as context:
        context.setattr("eval.ablation.run_train_size_ablation", forbidden)
        context.setattr("pathlib.Path.write_text", forbidden)
        importlib.reload(example)
    importlib.reload(example)


def test_fit_membership_evaluation_lock_and_real_heads(tmp_path, monkeypatch):
    train, evaluation = example.build_fixture()
    originals = train.copy(deep=True), evaluation.copy(deep=True)
    monkeypatch.setattr(example, "build_fixture", lambda seed: (train, evaluation))
    fits, routers, evaluated, calls = [], [], [], []
    original_fit = example.LearnedRouter.fit
    original_predict = example.LearnedRouter.predict_proba
    helper = example.run_train_size_ablation

    def fit(self, frame):
        fits.append(frame.copy(deep=True))
        routers.append(self)
        return original_fit(self, frame)

    def predict(self, questions):
        evaluated.append(list(questions))
        return original_predict(self, questions)

    def run(*args, **kwargs):
        calls.append(kwargs)
        return helper(*args, **kwargs)

    monkeypatch.setattr(example.LearnedRouter, "fit", fit)
    monkeypatch.setattr(example.LearnedRouter, "predict_proba", predict)
    monkeypatch.setattr(example, "run_train_size_ablation", run)
    report = example.run_example(tmp_path)
    assert len(calls) == 1 and "evaluator" not in calls[0]
    assert len(fits) == len(routers) == 4
    assert len({id(head) for router in routers for head in router.heads}) == 12
    assert evaluated == [evaluation.question.tolist()] * 4
    previous = set()
    for manifest, frame, groups in zip(report["manifests"], fits, (2, 5, 10, 20), strict=True):
        assert manifest["seed"] == 42
        assert manifest["n_train_groups"] == groups
        assert manifest["n_train_rows"] == len(frame) == groups * 8
        assert manifest["ids"] == frame.id.tolist()
        assert manifest["members"] == frame[["id", "group_id"]].to_dict("records")
        assert manifest["fit_input_sha256"] == example.content_hash(frame.to_dict("records"))
        assert previous < set(frame.id)
        previous = set(frame.id)
        expected = train.loc[train.group_id.isin(manifest["group_ids"])]
        pd.testing.assert_frame_equal(frame, expected)
        for tier in example.TIERS:
            assert set(frame[f"correct_{tier}"]) == {False, True}
            assert all(value > 0 for value in manifest["class_counts"][tier].values())
        assert manifest["evaluation_ids"] == evaluation.id.tolist()
        assert manifest["evaluation_input_sha256"] == report["evaluation_input_sha256"]
        assert manifest["prediction_questions_sha256"] == example.content_hash(evaluation.question.tolist())
        scores = np.asarray(manifest["heldout_probabilities"])
        assert scores.shape == (48, 3)
        assert np.isfinite(scores).all() and ((scores >= 0) & (scores <= 1)).all()
        assert not np.allclose(scores.sum(axis=1), 1)
    assert previous == set(train.id)
    pd.testing.assert_frame_equal(train, originals[0])
    pd.testing.assert_frame_equal(evaluation, originals[1])
    table = pd.read_csv(tmp_path / "metrics.csv")
    assert table.n_train_rows.tolist() == [16, 40, 80, 160]
    assert {"local_auc", "flash_auc", "pro_auc", "apgr", "cpt_50", "cpt_80"} <= set(table)
    assert all(row["local_auc"] is not None for row in report["results"])


def test_target_intervention_changes_heldout_probabilities():
    train, evaluation = example.build_fixture()
    changed = train.copy(deep=True)
    for tier in example.TIERS:
        changed[f"correct_{tier}"] = ~changed[f"correct_{tier}"]
    first = example.LearnedRouter().fit(train).predict_proba(evaluation.question)
    second = example.LearnedRouter().fit(changed).predict_proba(evaluation.question)
    assert np.max(np.abs(first - second)) > 0.1
    np.testing.assert_allclose(first + second, 1, atol=1e-8)


def test_reproducible_strict_json_seed_and_unknown(tmp_path, monkeypatch):
    first = example.run_example(tmp_path / "one")
    assert first == example.run_example(tmp_path / "two")
    assert (tmp_path / "one/learned_ablation.json").read_bytes() == (tmp_path / "two/learned_ablation.json").read_bytes()
    def forbidden(value):
        pytest.fail(f"nonfinite {value}")
    assert json.loads(json.dumps(first, allow_nan=False), parse_constant=forbidden) == first
    other = example.run_example(seed=7)
    assert other["train_input_sha256"] != first["train_input_sha256"]
    assert other["manifests"][0]["ids"] != first["manifests"][0]["ids"]
    train, evaluation = example.build_fixture()
    evaluation["correct_pro"] = True  # undefined one-class AUC
    evaluation["cost_pro"] = None  # unavailable cost-derived metrics
    monkeypatch.setattr(example, "build_fixture", lambda seed: (train, evaluation))
    unknown = example.run_example(tmp_path / "unknown")
    assert all(row["pro_auc"] is None and row["apgr"] is None for row in unknown["results"])
    assert "unknown" in (tmp_path / "unknown/metrics.csv").read_text()
    assert unknown["api_usage_tokens"] is None and unknown["billed_cost_usd"] is None


@pytest.mark.parametrize("column", ["id", "group_id", "question"])
def test_overlap_rejected(column):
    train, evaluation = example.build_fixture()
    value = train.iloc[0][column]
    if column == "question":
        value = "  " + value.upper().replace(" ", "  ") + "  "
    evaluation.loc[0, column] = value
    with pytest.raises(ValueError, match="overlap"):
        example.validate_scope(train, evaluation)


def test_single_class_fit_rejected():
    train, _ = example.build_fixture()
    train["correct_flash"] = True
    with pytest.raises(ValueError, match="Both classes required"):
        example.LearnedRouter().fit(train)
