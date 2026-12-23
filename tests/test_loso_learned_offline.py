"""Actual fitting, helper provenance and held-out target isolation (offline)."""
import json
import socket

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import accuracy_score, roc_auc_score

from examples import loso_learned_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)


def test_real_fit_helper_membership_metrics_and_artifacts(tmp_path, monkeypatch):
    frame = example.build_fixture()
    frame.index = [7] * len(frame)
    before = frame.copy(deep=True)
    helper = example.run_loso_ablation
    original_fit = example.LOSOLearnedRouter.fit
    observed, routers, helper_calls = [], [], []

    def fit(self, train):
        routers.append(self)
        observed.append(train.copy(deep=True))
        return original_fit(self, train)

    def spy(data, factory, *, evaluator):
        helper_calls.append(True)

        def evaluate(router, evaluation):
            router.observed_evaluation = evaluation.copy(deep=True)
            return evaluator(router, evaluation)

        return helper(data, factory, evaluator=evaluate)

    monkeypatch.setattr(example.LOSOLearnedRouter, "fit", fit)
    monkeypatch.setattr(example, "run_loso_ablation", spy)
    report = example.run_example(tmp_path / "artifacts", frame=frame)
    assert helper_calls == [True]
    assert len(routers) == len({id(router) for router in routers}) == 4
    assert len({id(head) for router in routers for head in router.heads}) == 12
    assert len(frame) == 96 and frame.id.is_unique
    assert frame.groupby("group_id").source.nunique().max() == 4
    for fold, result, train, router in zip(report["manifests"], report["results"], observed, routers, strict=True):
        evaluation = router.observed_evaluation
        assert fold["train"] == example.members(train)
        assert fold["eval"] == example.members(evaluation)
        assert fold["fit_rows"] == train.to_dict("records")
        assert fold["fit_input_sha256"] == example.content_hash(fold["fit_rows"])
        assert fold["evaluation_input_sha256"] == example.content_hash(fold["eval_rows"])
        assert set(train.source).isdisjoint(evaluation.source)
        assert set(train.group_id).isdisjoint(evaluation.group_id)
        assert [fold[key] for key in ("n_train", "n_eval", "n_overlap_dropped")] == [40, 24, 32]
        observed_ids = set(train.id) | set(evaluation.id)
        purged = frame.loc[~frame.id.isin(observed_ids)]
        assert fold["purged"] == example.members(purged)
        assert fold["purged_ids"] == purged.id.tolist()
        assert set(purged.group_id) <= set(evaluation.group_id)
        scores = np.asarray(fold["heldout_probabilities"])
        np.testing.assert_array_equal(scores, router.predict_proba(evaluation.question))
        assert fold["model_sha256"] == example.content_hash(fold["model_state"])
        for index, tier in enumerate(example.TIERS):
            target = evaluation[f"correct_{tier}"].astype(int)
            assert result[f"{tier}_accuracy"] == accuracy_score(target, scores[:, index] >= 0.5)
            assert result[f"{tier}_auc"] == roc_auc_score(target, scores[:, index])
    pd.testing.assert_frame_equal(frame, before)
    for name, expected in (("report", report), ("manifest", report["manifests"]), ("result", report["results"])):
        assert json.loads((tmp_path / f"artifacts/{name}.json").read_text()) == expected
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def test_heldout_target_intervention_preserves_only_that_folds_model(tmp_path):
    frame = example.build_fixture()
    first = example.run_example(tmp_path / "before", frame=frame)
    held = frame.source.eq("synthetic-A")
    for tier in example.TIERS:
        frame.loc[held, f"correct_{tier}"] = ~frame.loc[held, f"correct_{tier}"]
    second = example.run_example(tmp_path / "after", frame=frame)
    left, right = first["manifests"][0], second["manifests"][0]
    assert left["held_out_source"] == right["held_out_source"] == "synthetic-A"
    for key in ("fit_input_sha256", "model_sha256", "heldout_probabilities"):
        assert left[key] == right[key]
    assert first["results"][0]["local_accuracy"] != second["results"][0]["local_accuracy"]
    # Positive control: training-label intervention changes a fitted model.
    router = example.LOSOLearnedRouter().fit(pd.DataFrame(left["fit_rows"]))
    changed = pd.DataFrame(left["fit_rows"])
    for tier in example.TIERS:
        changed[f"correct_{tier}"] = ~changed[f"correct_{tier}"]
    other = example.LOSOLearnedRouter().fit(changed)
    assert router.capture["model_sha256"] != other.capture["model_sha256"]
    questions = pd.DataFrame(left["eval_rows"]).question
    assert np.max(np.abs(router.predict_proba(questions) - other.predict_proba(questions))) > 0.1


def test_reproducible_hashes_and_undefined_auc(tmp_path):
    first = example.run_example(tmp_path / "one")
    assert first == example.run_example(tmp_path / "two")
    assert first["fixture_sha256"] == example.content_hash(first["fixture"])
    assert first["report_sha256"] == example.content_hash({k: v for k, v in first.items() if k != "report_sha256"})
    for fold in first["manifests"]:
        assert fold["manifest_sha256"] == example.content_hash({k: v for k, v in fold.items() if k != "manifest_sha256"})
    assert first["fixture_sha256"] != example.run_example(seed=7)["fixture_sha256"]
    frame = example.build_fixture()
    frame.loc[frame.source.eq("synthetic-A"), "correct_pro"] = True
    report = example.run_example(tmp_path / "single-class", frame=frame)
    result = report["results"][0]
    assert result["pro_auc"] is None
    assert result["pro_auc_reason"] == "single_class_evaluation"
    assert report["apgr"] is report["billed_cost_usd"] is report["api_usage_tokens"] is None


@pytest.mark.parametrize("invalid", ["duplicate", "numeric_id", "missing_group", "sources"])
def test_reject_invalid_fixture(invalid):
    frame = example.build_fixture()
    if invalid == "duplicate":
        frame.loc[1, "id"] = frame.loc[0, "id"]
    elif invalid == "numeric_id":
        frame["id"] = range(len(frame))
    elif invalid == "missing_group":
        frame.loc[0, "group_id"] = None
    else:
        frame = frame.loc[frame.source.ne("synthetic-D")]
    with pytest.raises(ValueError):
        example.run_example(frame=frame)
