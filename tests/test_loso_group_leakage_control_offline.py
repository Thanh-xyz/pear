"""Actual fitting and paired group-leakage mechanism checks; no network."""
import json
import socket

import pandas as pd
import pytest
from sklearn.metrics import accuracy_score

from examples import loso_group_leakage_control_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, forbidden)


def test_actual_fit_membership_pairing_metrics_and_artifact(tmp_path, monkeypatch):
    observed, helper_calls = [], []
    original_fit = example.GroupClassifier.fit
    helper = example.run_loso_ablation

    def fit(self, train):
        observed.append((self, train.copy(deep=True)))
        return original_fit(self, train)

    def spy(frame, factory, *, evaluator):
        helper_calls.append(True)
        return helper(frame, factory, evaluator=evaluator)

    monkeypatch.setattr(example.GroupClassifier, "fit", fit)
    monkeypatch.setattr(example, "run_loso_ablation", spy)
    frame = example.build_fixture()
    frame.index = [7] * len(frame)
    before = frame.copy(deep=True)
    report = example.run_example(tmp_path, frame=frame)
    pd.testing.assert_frame_equal(frame, before)
    assert helper_calls == [True]
    assert len(frame) == 36 and frame.source.nunique() == 4
    assert report["n_fits"] == len(observed) == 8
    assert len({id(model) for model, _ in observed}) == 8
    assert len({id(model.classifier) for model, _ in observed}) == 8
    assert report["synthetic_only"] and report["invalid_for_reporting"]
    assert json.loads((tmp_path / "report.json").read_text()) == report
    assert report["report_sha256"] == example.content_hash(
        {k: v for k, v in report.items() if k != "report_sha256"})
    assert report["fixture_sha256"] == example.content_hash(report["fixture"])
    for pair in report["pairs"]:
        policies = report["folds"][pair["held_out_source"]]
        standard, control = policies["standard"], policies["leaky_control"]
        assert standard["eval_rows"] == control["eval_rows"]
        assert standard["evaluation_sha256"] == control["evaluation_sha256"]
        assert standard["n_train"] == 21 and control["n_train"] == 27
        assert standard["accuracy"] == pytest.approx(1 / 3)
        assert control["accuracy"] == pytest.approx(7 / 9)
        assert pair["accuracy_delta_control_minus_standard"] == pytest.approx(4 / 9)
        for policy, fold in policies.items():
            assert fold["synthetic_only"] and fold["invalid_for_reporting"]
            train, evaluation = pd.DataFrame(fold["fit_rows"]), pd.DataFrame(fold["eval_rows"])
            model, actual = next((m, t) for m, t in observed if m.fit_rows == fold["fit_rows"])
            assert actual.sort_values("id").to_dict("records") == fold["fit_rows"]
            assert train.id.tolist() == fold["fit_ids"]
            assert set(train.source).isdisjoint(evaluation.source)
            assert set(train.id).isdisjoint(evaluation.id)
            overlap = set(train.group_id) & set(evaluation.group_id)
            assert sorted(overlap) == fold["overlap_groups"]
            assert fold["n_overlap_groups"] == (0 if policy == "standard" else 6)
            leaking = train.loc[train.group_id.isin(overlap)]
            assert fold["leaking_fit_ids"] == leaking.id.tolist()
            assert fold["n_leaking_fit_rows"] == len(leaking)
            assert fold["n_affected_eval_rows"] == int(evaluation.group_id.isin(overlap).sum())
            expected = frame.loc[frame.source.ne(pair["held_out_source"])]
            if policy == "standard":
                expected = expected.loc[~expected.group_id.isin(evaluation.group_id)]
            assert set(expected.id) == set(train.id)
            assert fold["purged_ids"] == sorted(set(frame.id) - set(train.id) - set(evaluation.id))
            predictions = model.predict(evaluation).tolist()
            assert predictions == [row["prediction"] for row in fold["predictions"]]
            assert fold["accuracy"] == accuracy_score(evaluation.target, predictions)
            assert fold["fit_input_sha256"] == example.content_hash(fold["fit_rows"])
            assert fold["model_sha256"] == example.content_hash(model.model_state)
        for row in pair["by_id"]:
            for policy in ("standard", "leaky_control"):
                pred = next(p for p in policies[policy]["predictions"] if p["id"] == row["id"])
                assert row[policy] == pred["prediction"] and row["target"] == pred["target"]


def test_heldout_targets_do_not_enter_either_model_and_training_positive_control():
    frame = example.build_fixture()
    first = example.run_example(frame=frame)
    held = frame.source.eq("synthetic-A")
    frame.loc[held, "target"] = frame.loc[held, "target"].map({"1": "2", "2": "3", "3": "1"})
    second = example.run_example(frame=frame)
    for policy in ("standard", "leaky_control"):
        left = first["folds"]["synthetic-A"][policy]
        right = second["folds"]["synthetic-A"][policy]
        for key in ("fit_rows", "fit_input_sha256", "model_state", "model_sha256"):
            assert left[key] == right[key]
        assert [p["prediction"] for p in left["predictions"]] == [p["prediction"] for p in right["predictions"]]
        assert left["evaluation_sha256"] != right["evaluation_sha256"]
        train = pd.DataFrame(left["fit_rows"])
        train["target"] = train.target.map({"1": "2", "2": "3", "3": "1"})
        changed = example.GroupClassifier().fit(train)
        assert example.content_hash(changed.model_state) != left["model_sha256"]
    assert first["folds"]["synthetic-A"]["leaky_control"]["accuracy"] != second["folds"]["synthetic-A"]["leaky_control"]["accuracy"]


def test_row_order_and_duplicate_index_do_not_change_id_pairs_or_models():
    frame = example.build_fixture()
    first = example.run_example(frame=frame)
    shuffled = frame.sample(frac=1, random_state=232)
    shuffled.index = [42] * len(shuffled)
    assert first == example.run_example(frame=shuffled)
    assert first == example.run_example(frame=frame.iloc[::-1])


@pytest.mark.parametrize("invalid", ["duplicate_id", "missing_group", "sources", "target", "real_source"])
def test_invalid_input_rejected_before_fitting(invalid, monkeypatch):
    frame = example.build_fixture()
    if invalid == "duplicate_id":
        frame.loc[1, "id"] = frame.loc[0, "id"]
    elif invalid == "missing_group":
        frame.loc[0, "group_id"] = None
    elif invalid == "sources":
        frame = frame.loc[frame.source.ne("synthetic-D")]
    elif invalid == "target":
        frame.loc[0, "target"] = "unknown"
    else:
        frame.loc[frame.source.eq("synthetic-A"), "source"] = "real-source"

    def forbidden(*args, **kwargs):
        raise AssertionError("invalid input must not fit")
    monkeypatch.setattr(example.GroupClassifier, "fit", forbidden)
    with pytest.raises(ValueError):
        example.run_example(frame=frame)
