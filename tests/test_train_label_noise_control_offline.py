"""Train-only perturbation, real fits, locked evaluation and offline isolation."""
import importlib
import json
import socket
import sys

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from examples import train_label_noise_control_offline as example


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default model client forbidden")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    # Any accidental default-client import fails, including lazy imports.
    monkeypatch.setitem(sys.modules, "src.llm_client", None)


def test_import_is_inert(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Import executed fitting or writing")
    with monkeypatch.context() as context:
        context.setattr(LogisticRegression, "fit", forbidden)
        context.setattr("pathlib.Path.write_text", forbidden)
        importlib.reload(example)


def test_fit_inputs_membership_and_manifest(monkeypatch):
    train, evaluation = example.make_fixture()
    before = train.copy(deep=True), evaluation.copy(deep=True)
    fits, models, locked = [], [], []
    real_fit, real_plan = example.fit_classifier, example.build_plan

    def plan(*args):
        result = real_plan(*args)
        locked.append(example.digest(result))
        return result

    def fit(matrix, targets, *, seed):
        assert len(locked) == 1  # whole plan exists before first fit
        fits.append((matrix.copy(), targets.copy(), seed))
        model = real_fit(matrix, targets, seed=seed)
        models.append(model)
        assert isinstance(model[-1], LogisticRegression)
        return model

    monkeypatch.setattr(example, "build_plan", plan)
    monkeypatch.setattr(example, "fit_classifier", fit)
    report = example.run_fixture(train, evaluation)
    assert report["total_fit_calls"] == len(fits) == 12
    assert len({id(model) for model in models}) == 12
    assert locked == [report["plan_sha256"]]
    previous = set()
    for start, n_train in zip(range(0, 12, 3), (16, 40, 80, 160), strict=True):
        cells = report["plan"]["cells"][start:start + 3]
        clean = pd.DataFrame(cells[0]["fit_rows"])
        assert previous < set(clean.id)
        previous = set(clean.id)
        selected_sets = []
        for offset, cell in enumerate(cells):
            index = start + offset
            noisy = pd.DataFrame(cell["fit_rows"])
            pd.testing.assert_frame_equal(clean.drop(columns="target"), noisy.drop(columns="target"))
            np.testing.assert_array_equal(fits[start][0], fits[index][0])
            np.testing.assert_array_equal(fits[index][1], noisy.target)
            np.testing.assert_array_equal(fits[index][0], example.features(noisy.question))
            assert fits[index][2] == example.SEED
            assert len(noisy) == n_train and cell["train_ids"] == clean.id.tolist()
            assert cell["fit_rows_sha256"] == example.digest(cell["fit_rows"])
            changes = cell["changes"]
            assert len(changes) == cell["n_changed_labels"] == int(n_train * cell["noise_rate"])
            changed_ids = set(clean.loc[clean.target != noisy.target, "id"])
            assert changed_ids == {change["id"] for change in changes}
            selected_sets.append(changed_ids)
            for change in changes:
                assert change["before_sha256"] == example.digest(change["before"])
                assert change["after_sha256"] == example.digest(change["after"])
                assert change["before"]["target"] != change["after"]["target"]
            result = report["results"][index]
            assert result["fit_calls"] == 1 and result["n_eval"] == 48
            assert result["accuracy"] == result["n_correct"] / result["n_eval"]
            np.testing.assert_array_equal(models[index][0].mean_, fits[index][0].mean(axis=0))
            assert len(result["predictions"]) == len(result["probabilities_positive"]) == 48
        assert selected_sets[0] < selected_sets[1] < selected_sets[2]
    pd.testing.assert_frame_equal(train, before[0])
    pd.testing.assert_frame_equal(evaluation, before[1])
    # Genuine target intervention affects fitted state, not an ID/prediction table.
    assert report["results"][0]["fitted_state_sha256"] != report["results"][2]["fitted_state_sha256"]


def test_eval_labels_do_not_affect_fit_or_predictions():
    train, evaluation = example.make_fixture()
    first = example.run_fixture(train, evaluation)
    changed = evaluation.copy(deep=True)
    changed["target"] = changed.target.map(dict(zip(example.LABELS, reversed(example.LABELS))))
    second = example.run_fixture(train, changed)
    for a, b in zip(first["results"], second["results"], strict=True):
        for key in ("fitted_state", "fitted_state_sha256", "predictions", "probabilities_positive",
                    "fit_features_sha256", "fit_targets_sha256"):
            assert a[key] == b[key]
        assert a["n_correct"] + b["n_correct"] == a["n_eval"]
    assert first["plan"]["cells"] == second["plan"]["cells"]


def test_strict_json_reproducibility_and_unknown_auc(tmp_path):
    first = example.run_example(tmp_path)
    assert first == example.run_example()
    assert json.loads((tmp_path / "noise_control.json").read_text()) == first
    assert json.loads(example.canonical_json(first), parse_constant=lambda s: pytest.fail(s)) == first
    assert first["usage"] is None and first["cost_usd"] is None
    train, evaluation = example.make_fixture()
    evaluation["target"] = example.LABELS[0]
    assert all(row["roc_auc"] is None for row in example.run_fixture(train, evaluation)["results"])
    assert len(pd.read_csv(tmp_path / "metrics.csv")) == 12
    assert first["fixture_sha256"] == example.digest(first["fixture"])


@pytest.mark.parametrize("column", ["id", "group_id", "question"])
def test_overlap_rejected(column):
    train, evaluation = example.make_fixture()
    evaluation.loc[0, column] = train.loc[0, column]
    with pytest.raises(ValueError, match="overlap"):
        example.run_fixture(train, evaluation)


def test_invalid_features_rejected():
    with pytest.raises(ValueError, match="coordinates"):
        example.features(["not toy coordinates"])
    with pytest.raises(ValueError, match="Nonfinite"):
        example.features(["x=" + "9" * 400 + " y=0"])
