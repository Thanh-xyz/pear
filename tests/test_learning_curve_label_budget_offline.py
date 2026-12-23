"""AP505: budget accounting, not additional seed/nesting controls."""
import json
import math
import socket

import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from examples import learning_curve_label_budget_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Network forbidden")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)


def test_actual_fit_budget_and_disjoint_fixture(monkeypatch):
    original = LogisticRegression.fit
    fits = []

    def spy(self, X, y, *args, **kwargs):
        fits.append((len(X), self.random_state, list(y)))
        return original(self, X, y, *args, **kwargs)

    monkeypatch.setattr(LogisticRegression, "fit", spy)
    report = example.run_example()
    train, evaluation = example.build_fixture()
    assert train.group_id.nunique() == 12
    assert train.groupby("group_id").size().nunique() == 12
    for field in ("id", "group_id", "question"):
        assert set(train[field]).isdisjoint(evaluation[field])
    # Split prefixes cannot serve as evidence of independent content.
    def content_without_prefix(frame):
        return {q.split(" item ", 1)[1] for q in frame.question}

    def feature_label_pairs(frame):
        return set(zip(example.features(frame.question).ravel(), frame.label))

    assert content_without_prefix(train).isdisjoint(content_without_prefix(evaluation))
    assert feature_label_pairs(train).isdisjoint(feature_label_pairs(evaluation))
    assert len(fits) == 4
    assert [m[0] for m in fits] == [m["n_train_rows"] for m in report["manifests"]]
    assert all(m[1] == 42 for m in fits)
    assert [r["fraction"] for r in report["results"]] == [.1, .25, .5, 1.]
    for manifest, fit in zip(report["manifests"], fits):
        expected = train[train.group_id.isin(manifest["group_ids"])]
        assert manifest["members"] == expected[["id", "group_id"]].to_dict("records")
        assert manifest["ids"] == expected.id.tolist()
        assert fit[2] == expected.label.tolist()
        assert manifest["fit_input_sha256"] == example.content_hash(expected.to_dict("records"))
        assert manifest["n_train_groups"] == math.ceil(manifest["fraction"] * 12)
        assert manifest["n_train_rows"] == manifest["row_label_budget"] == len(expected)
        assert manifest["actual_row_fraction"] == len(expected) / len(train)
        assert manifest["actual_group_fraction"] == len(manifest["group_ids"]) / 12
        assert manifest["evaluation_ids"] == evaluation.id.tolist()
        correct = sum(p == y for p, y in zip(manifest["predictions"], evaluation.label))
        assert manifest["accuracy"] == correct / len(evaluation)
    quarter = report["results"][1]
    assert quarter["actual_group_fraction"] == .25
    assert quarter["actual_row_fraction"] != .25
    assert report["results"][-1]["actual_row_fraction"] == 1.


def test_reproducible_export_and_prediction_replay(tmp_path):
    first = example.run_example(tmp_path / "one")
    second = example.run_example(tmp_path / "two")
    assert first == second
    assert first["fixture_sha256"] == example.content_hash(first["fixture"])
    assert first["review_status"] == "not_reviewed"
    assert json.loads((tmp_path / "one/replay.json").read_text()) == first
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "one/budgets.csv"),
                                  pd.DataFrame(first["results"]), check_exact=False)
    train, evaluation = example.build_fixture()
    for manifest in first["manifests"]:
        router = example.BudgetRouter([]).fit(train[train.id.isin(manifest["ids"])])
        assert router.model.predict(example.features(evaluation.question)).tolist() == manifest["predictions"]


def test_two_axes_use_same_measured_scores():
    import matplotlib.pyplot as plt
    report = example.run_example()
    figure = example.plot_budgets(report)
    assert len(figure.axes) == 2
    for axis, field in zip(figure.axes, ("n_train_groups", "n_train_rows")):
        assert list(axis.lines[0].get_xdata()) == [r[field] for r in report["results"]]
        assert list(axis.lines[0].get_ydata()) == [r["accuracy"] for r in report["results"]]
        assert axis.get_xlabel() and axis.get_ylabel() and axis.get_legend()
    plt.close(figure)
