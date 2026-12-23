"""AP227 invariant and metamorphic tests; no real datasets or network."""
import importlib
import json
import socket

import numpy as np
import pandas as pd
import pytest

from examples import learning_curve_seed_sensitivity_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Network forbidden")
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket.socket, "connect_ex", deny)


def test_real_sampler_actual_fits_and_eval_lock(monkeypatch):
    train, evaluation = example.build_fixture()
    before = train.copy(deep=True), evaluation.copy(deep=True)
    fits, routers, calls, questions = [], [], [], []
    original_fit = example.FixedRouter.fit
    original_predict = example.FixedRouter.predict_proba
    helper = example.run_train_size_ablation

    def fit(self, frame):
        fits.append(frame.copy(deep=True))
        routers.append(self)
        return original_fit(self, frame)

    def predict(self, values):
        questions.append(list(values))
        return original_predict(self, values)

    def run(*args, **kwargs):
        calls.append(kwargs)
        return helper(*args, **kwargs)

    monkeypatch.setattr(example.FixedRouter, "fit", fit)
    monkeypatch.setattr(example.FixedRouter, "predict_proba", predict)
    monkeypatch.setattr(example, "run_train_size_ablation", run)
    report = example.run_example(train=train, evaluation=evaluation)
    assert [call["seed"] for call in calls] == list(example.SEEDS)
    assert all(call["fractions"] == example.FRACTIONS and "evaluator" not in call for call in calls)
    assert len(fits) == len(routers) == 20
    assert len({id(head) for router in routers for head in router.heads}) == 60
    assert questions == [evaluation.question.tolist()] * 20
    assert len(report["predictions"]) == 960
    for manifest, frame, router in zip(report["manifests"], fits, routers, strict=True):
        assert manifest["ids"] == frame.id.tolist()
        assert manifest["members"] == frame[["id", "group_id"]].to_dict("records")
        assert manifest["fit_input_sha256"] == example.content_hash(frame.to_dict("records"))
        assert manifest["fit_arrays_sha256"] == example.content_hash(manifest["fit_inputs"])
        assert manifest["fit_inputs"]["X"] == example.features(frame.question).tolist()
        for tier, head in zip(example.TIERS, router.heads, strict=True):
            assert manifest["fit_inputs"]["y_by_tier"][tier] == frame[f"correct_{tier}"].astype(int).tolist()
            assert head[-1].random_state == example.CLASSIFIER_SEED
            assert head[-1].C == 1.0 and head[-1].solver == "lbfgs" and head[-1].max_iter == 1000
        assert manifest["evaluation_ids"] == evaluation.id.tolist()
        assert manifest["evaluation_input_sha256"] == report["evaluation_input_sha256"]
        expected = {identity: dict(zip(example.TIERS, scores, strict=True)) for identity, scores
                    in zip(evaluation.id, manifest["heldout_probabilities"], strict=True)}
        actual = {row["id"]: row["probabilities"] for row in report["predictions"]
                  if row["sampling_seed"] == manifest["sampling_seed"] and row["fraction"] == manifest["fraction"]}
        assert actual == expected
        for col in ("id", "group_id", "question"):
            assert not set(frame[col]) & set(evaluation[col])
    for seed in example.SEEDS:
        previous = set()
        manifests = [row for row in report["manifests"] if row["sampling_seed"] == seed]
        for row, count in zip(manifests, (2, 5, 10, 20), strict=True):
            assert previous < set(row["group_ids"])
            previous = set(row["group_ids"])
            assert row["n_train_groups"] == count and row["n_train_rows"] == count * 8
        assert previous == set(train.group_id)
    full = [row for row in report["manifests"] if row["fraction"] == 1.0]
    for key in ("ids", "members", "fit_inputs", "heldout_probabilities", "classifier_parameters"):
        assert all(row[key] == full[0][key] for row in full)
    small = [row for row in report["manifests"] if row["fraction"] == 0.1]
    assert len({tuple(row["ids"]) for row in small}) > 1
    for row in report["summary"]:
        values = [metric[row["metric"]] for metric in report["metrics"]
                  if metric["fraction"] == row["fraction"] and metric[row["metric"]] is not None]
        assert row["n_defined"] == len(values)
        assert row["median"] == (float(np.median(values)) if values else None)
        assert row["min"] == (min(values) if values else None)
        assert row["max"] == (max(values) if values else None)
        assert "descriptive" in row["label"] and "not_population_CI" in row["label"]
    pd.testing.assert_frame_equal(train, before[0])
    pd.testing.assert_frame_equal(evaluation, before[1])


def test_eval_label_intervention_does_not_change_fit_or_predictions():
    train, evaluation = example.build_fixture()
    first = example.run_example(train=train, evaluation=evaluation)
    for tier in example.TIERS:
        evaluation[f"correct_{tier}"] = ~evaluation[f"correct_{tier}"]
    second = example.run_example(train=train, evaluation=evaluation)
    assert first["predictions"] == second["predictions"]
    for a, b in zip(first["manifests"], second["manifests"], strict=True):
        for key in ("ids", "members", "fit_inputs", "fit_input_sha256", "fit_arrays_sha256", "coefficients"):
            assert a[key] == b[key]
    assert first["metrics"] != second["metrics"]


def test_seed_order_reproducibility_artifacts_and_unknown(tmp_path):
    first = example.run_example(tmp_path / "a")
    second = example.run_example(tmp_path / "b", seeds=reversed(example.SEEDS))
    assert first == second
    for name in ("sensitivity.json", "metrics.csv", "summary.csv"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    train, evaluation = example.build_fixture()
    evaluation["correct_pro"] = True
    evaluation["cost_pro"] = None
    result = example.run_example(tmp_path / "unknown", train=train, evaluation=evaluation)
    assert all(row["pro_auc"] is None and row["apgr"] is None for row in result["metrics"])
    assert "unknown" in (tmp_path / "unknown/summary.csv").read_text()
    assert result["api_usage_tokens"] is None and result["billed_cost_usd"] is None


@pytest.mark.parametrize("column", ["id", "group_id", "question"])
def test_overlap_rejected(column):
    train, evaluation = example.build_fixture()
    evaluation.loc[0, column] = train.loc[0, column]
    with pytest.raises(ValueError, match="overlap"):
        example.run_example(train=train, evaluation=evaluation)


@pytest.mark.parametrize("seeds", [(1, 2), (1, 2, 3, 4, 4), (1, 2, 3, 4, -1)])
def test_invalid_seed_set(seeds):
    with pytest.raises(ValueError, match="five unique"):
        example.run_example(seeds=seeds)


def test_import_is_inert(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("Import must not execute ablation or write files")
    with monkeypatch.context() as context:
        context.setattr("eval.ablation.run_train_size_ablation", deny)
        context.setattr("pathlib.Path.write_text", deny)
        importlib.reload(example)
    importlib.reload(example)
