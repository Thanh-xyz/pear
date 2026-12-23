"""AP328: real fitting, deterministic provenance, and leakage metamorphisms."""
import socket

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from examples.feature_regularization_control_offline import (
    BASE_C, COPIES, SEED, digest, make_fixture, run_experiment,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("AP328 must remain offline")
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)


def test_real_fit_and_regularization_control(monkeypatch):
    original = LogisticRegression.fit
    calls = []

    def recording_fit(head, X, y, *args, **kwargs):
        calls.append((head, X.copy(), y.copy()))
        return original(head, X, y, *args, **kwargs)

    monkeypatch.setattr(LogisticRegression, "fit", recording_fit)
    result = run_experiment()
    train, evaluation = make_fixture()
    assert result["passed"] and all(result["checks"].values())
    assert len(calls) == 3 and len({id(c[0]) for c in calls}) == 3
    assert [r["n_features"] for r in result["metrics"]] == [3, 12, 12]
    assert [r["C"] for r in result["metrics"]] == [BASE_C, BASE_C, BASE_C / COPIES]
    for (name, fit), (head, X, y) in zip(result["fits"].items(), calls):
        assert head.random_state == SEED
        assert head.penalty == "l2" and not head.fit_intercept
        assert head.solver == "lbfgs"
        assert X.shape[0] == 120 and len(y) == 120
        np.testing.assert_array_equal(y, train.target)
        np.testing.assert_array_equal(X, np.tile(train[["x0", "x1", "x2"]], (1, fit["copies"])))
        np.testing.assert_array_equal(X, fit["fit_inputs"]["X"])
        assert fit["fit_sha256"] == digest(fit["fit_inputs"])
        assert fit["fit_inputs"]["ids"] == train.id.tolist()
        assert len(fit["probabilities"]) == len(evaluation) == 80
        assert fit["convergence_warnings"] == []
        assert max(fit["n_iter"]) < head.max_iter
        np.testing.assert_allclose(head.coef_.reshape(1, fit["copies"], 3).sum(axis=1),
                                   fit["effective_coef"], rtol=0, atol=0)
    assert result["fixture_sha256"] == digest(result["fixture"])


@pytest.mark.parametrize("change", ["drop", "invert", "arbitrary"])
def test_evaluation_labels_cannot_affect_any_result(change):
    train, evaluation = make_fixture()
    before_train, before_eval = train.copy(deep=True), evaluation.copy(deep=True)
    baseline = run_experiment(train, evaluation)
    if change == "drop":
        evaluation = evaluation.drop(columns="target")
    elif change == "invert":
        evaluation["target"] = np.where(evaluation.target == "positive", "negative", "positive")
    else:
        evaluation["target"] = "NOT_A_TRAIN_CLASS"
    assert run_experiment(train, evaluation) == baseline
    pd.testing.assert_frame_equal(train, before_train)
    assert "target" in before_eval


def test_eval_feature_perturbation_preserves_fit_and_train_labels_matter():
    train, evaluation = make_fixture()
    baseline = run_experiment(train, evaluation)
    modified_eval = evaluation.copy(deep=True)
    modified_eval["x0"] += 10
    changed = run_experiment(train, modified_eval)
    for name in baseline["fits"]:
        a, b = baseline["fits"][name], changed["fits"][name]
        for field in ("fit_inputs", "fit_sha256", "coef", "effective_coef", "parameters", "n_iter"):
            assert a[field] == b[field]
        assert a["probabilities"] != b["probabilities"]
    train["target"] = np.roll(train.target, 1)
    assert run_experiment(train, evaluation)["fits"]["baseline"]["coef"] != baseline["fits"]["baseline"]["coef"]


@pytest.mark.parametrize("column", ["id", "group_id", "question"])
def test_cross_split_overlap_rejected(column):
    train, evaluation = make_fixture()
    evaluation.loc[0, column] = train.loc[0, column]
    with pytest.raises(ValueError, match="overlap"):
        run_experiment(train, evaluation)


def test_reproducible_and_inputs_unchanged():
    train, evaluation = make_fixture()
    before = (train.copy(deep=True), evaluation.copy(deep=True))
    assert run_experiment(train, evaluation) == run_experiment()
    pd.testing.assert_frame_equal(train, before[0])
    pd.testing.assert_frame_equal(evaluation, before[1])
