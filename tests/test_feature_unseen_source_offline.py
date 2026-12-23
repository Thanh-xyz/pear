"""AP238: real fitting, evaluator scope spy and unseen-source metamorphism."""
from copy import deepcopy
import json
import pickle
import socket

import numpy as np
import pandas as pd
import pytest

from eval.feature_ablation import run_embedding_feature_ablation
from examples.feature_unseen_source_offline import (
    RecordingHead, digest, make_fixture, run_example, write_artifacts,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("AP238 forbids network")
    for obj, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                      (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(obj, name, forbidden)


@pytest.fixture
def run():
    return run_example()


@pytest.mark.parametrize("condition", ["unseen_renamed", "unseen_permuted"])
def test_unknown_rename_invariance(run, condition):
    first = run["results"]["unseen_baseline"]
    other = run["results"][condition]
    assert first.source_vocabulary == other.source_vocabulary == ("known-0", "known-1")
    before, after = run["conditions"]["unseen_baseline"], run["conditions"][condition]
    assert (before.source != after.source).all()
    pd.testing.assert_frame_equal(before.drop(columns="source"), after.drop(columns="source"))
    for name, variant in first.variants.items():
        changed = other.variants[name]
        assert pickle.dumps(variant.head) == pickle.dumps(changed.head)
        assert variant.head.n_iter_.max() < variant.head.max_iter
        assert variant.feature_names == changed.feature_names
        np.testing.assert_array_equal(variant.train_features, changed.train_features)
        np.testing.assert_array_equal(variant.eval_features, changed.eval_features)
        np.testing.assert_array_equal(variant.head.predict(variant.eval_features),
                                      changed.head.predict(changed.eval_features))
    for result in (first, other):
        np.testing.assert_array_equal(result.variants["embedding_manual_source"].eval_features[:, -2:],
                                      np.zeros((6, 2)))


def test_known_control_activates_only_correct_column(run):
    base = run["results"]["unseen_baseline"]
    control = run["results"]["known_control"]
    for name, variant in control.variants.items():
        before = base.variants[name]
        assert pickle.dumps(variant.head) == pickle.dumps(before.head)
        if variant.diagnostic_only:
            expected = np.zeros((6, 2))
            expected[0, 1] = 1
            np.testing.assert_array_equal(variant.eval_features[:, -2:], expected)
            np.testing.assert_array_equal(variant.eval_features[:, :-2], before.eval_features[:, :-2])
        else:
            np.testing.assert_array_equal(variant.eval_features, before.eval_features)
    # Deliberately no assertion about accuracy improving/degrading.


def test_fit_without_eval_targets_and_spy_order_nonmutation():
    train, evaluation, embeddings = make_fixture()
    evaluation = evaluation.drop(columns="target")  # labels unavailable throughout fitting
    snapshots = (train.copy(deep=True), evaluation.copy(deep=True), deepcopy(embeddings))
    seen = []

    def spy(head, X, frame):
        assert "target" not in frame
        assert frame.id.tolist() == evaluation.id.tolist()
        assert head.fit_calls_ == 1
        np.testing.assert_array_equal(head.fit_y_, train.target.to_numpy())
        np.testing.assert_array_equal(head.fit_X_[:, :2], [embeddings[k] for k in train.id])
        np.testing.assert_array_equal(X[:, :2], [embeddings[k] for k in evaluation.id])
        seen.append(frame.id.tolist())
        # The evaluator receives copies, including X; hostile mutation cannot leak.
        frame.iloc[0, 0] = "mutated-copy"
        X[:] = -999
        return {"synthetic_rows_scored": len(frame)}

    result = run_embedding_feature_ablation(train, evaluation, embeddings, target_col="target",
        evaluator=spy, head=RecordingHead(max_iter=2000), seed=238)
    assert seen == [evaluation.id.tolist()] * 3
    for variant in result.variants.values():
        np.testing.assert_array_equal(variant.eval_features[:, :2], [embeddings[k] for k in evaluation.id])
    pd.testing.assert_frame_equal(train, snapshots[0])
    pd.testing.assert_frame_equal(evaluation, snapshots[1])
    assert embeddings == snapshots[2]
    for col in ("id", "group_id", "question"):
        assert set(train[col]).isdisjoint(evaluation[col])


def test_report_and_artifact_contract(run, tmp_path):
    report = run["report"]
    assert report["fixture_sha256"] == digest(run["fixture"])
    assert len(report["metrics"]) == 12
    assert len(report["evaluator_audits"]) == 12
    for row in report["metrics"]:
        assert row["same_fitted_head"] and row["same_train_features"]
        assert row["diagnostic_only"] == (row["variant"] == "embedding_manual_source")
        assert (row["n_known"], row["n_unseen"]) == (
            (1, 5) if row["condition"] == "known_control" else (0, 6))
        assert 0 <= row["synthetic_target_accuracy"] <= 1
        if row["condition"] != "known_control":
            assert row["same_eval_features"] and row["changed_predictions"] == 0
    write_artifacts(tmp_path, run)
    import hashlib
    for name, checksum in json.loads((tmp_path / "manifest.json").read_text()).items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == checksum
    assert json.loads((tmp_path / "report.json").read_text()) == report
