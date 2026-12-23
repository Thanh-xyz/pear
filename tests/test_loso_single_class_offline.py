"""Offline AUC domain, denominators, actual fit and isolation regressions."""
import json
import socket

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from examples import loso_single_class_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, forbidden)


def test_fitted_membership_and_auc_domain(monkeypatch):
    observed, routers = [], []
    original = example.FittedBinaryClassifier.fit

    def fit(self, train):
        observed.append(train.copy(deep=True))
        routers.append(self)
        return original(self, train)

    monkeypatch.setattr(example.FittedBinaryClassifier, "fit", fit)
    frame = example.build_fixture()
    frame.index = [7] * len(frame)
    before = frame.copy(deep=True)
    report = example.run_example(frame=frame)
    pd.testing.assert_frame_equal(frame, before)
    assert len({id(router) for router in routers}) == 4
    for fold, train, router in zip(report["folds"], observed, routers, strict=True):
        evaluation = pd.DataFrame(fold["eval_rows"])
        assert fold["train"] == example.members(train)
        assert fold["eval"] == example.members(evaluation)
        assert len(train) + len(evaluation) == len(frame)
        for key in ("id", "group_id", "source"):
            assert set(train[key]).isdisjoint(evaluation[key])
        assert fold["n_train_classes"] == train.target.nunique() == 2
        assert fold["n_eval_classes"] == evaluation.target.nunique()
        assert sum(fold["eval_class_counts"].values()) == len(evaluation)
        np.testing.assert_array_equal(fold["scores"], router.model.predict_proba(evaluation[["x"]])[:, 1])
        if evaluation.target.nunique() == 1:
            assert fold["auc"] is None
            assert fold["auc_reason"] == "single_class_evaluation"
        else:
            assert fold["auc"] == roc_auc_score(evaluation.target, fold["scores"])
            assert fold["auc_reason"] is None


def test_coverage_and_distinct_estimands():
    report = example.run_example()
    summary = report["summary"]
    assert summary["total_folds"] == 4
    assert summary["valid_auc_folds"] == summary["undefined_auc_folds"] == 2
    assert summary["total_eval_rows"] == 28
    assert summary["valid_auc_eval_rows"] == 18
    assert summary["undefined_auc_eval_rows"] == 10
    assert summary["fold_coverage"] == 0.5
    assert summary["row_coverage"] == 18 / 28
    valid = [f["auc"] for f in report["folds"] if f["auc"] is not None]
    assert summary["macro_valid_fold_auc"] == np.mean(valid)
    assert summary["macro_valid_fold_auc"] != sum(valid) / 4  # no null -> zero
    oof = report["oof"]
    assert len({row["id"] for row in oof}) == 28
    assert summary["pooled_oof_auc"] == roc_auc_score([r["target"] for r in oof], [r["score"] for r in oof])
    assert not np.isclose(summary["pooled_oof_auc"], summary["macro_valid_fold_auc"])


def test_seed_serialization_and_input_hash(tmp_path):
    first = example.run_example(tmp_path)
    assert first == example.run_example()
    assert first == json.loads((tmp_path / "report.json").read_text())
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    assert first["fixture_sha256"] == example.content_hash(first["fixture"])
    assert first["report_sha256"] == example.content_hash({k: v for k, v in first.items() if k != "report_sha256"})
    assert first["fixture_sha256"] != example.run_example(seed=7)["fixture_sha256"]


def test_eval_label_intervention_leaves_heldout_model_unchanged():
    frame = example.build_fixture()
    first = example.run_example(frame=frame)
    frame.loc[frame.source.eq("synthetic-A"), "target"] = 1
    second = example.run_example(frame=frame)
    left, right = first["folds"][0], second["folds"][0]
    assert left["fit_input_sha256"] == right["fit_input_sha256"]
    assert left["scores"] == right["scores"]
    assert left["eval_class_counts"] != right["eval_class_counts"]


def test_all_single_class_eval_has_no_macro_auc():
    frame = example.build_fixture()
    frame["target"] = frame.source.isin(["synthetic-B", "synthetic-D"]).astype(int)
    summary = example.run_example(frame=frame)["summary"]
    assert summary["valid_auc_folds"] == summary["valid_auc_eval_rows"] == 0
    assert summary["macro_valid_fold_auc"] is None
    assert summary["macro_auc_reason"] == "no_valid_auc_folds"
    assert np.isfinite(summary["pooled_oof_auc"])
