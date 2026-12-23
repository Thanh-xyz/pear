"""Independent membership, actual fit, and reproducibility checks for AP349."""
import json
import socket

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from examples import learning_curve_nested_membership_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Network forbidden")
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    monkeypatch.setattr(socket, "create_connection", deny)


def test_membership_and_full_groups():
    report = example.run_example()
    train = pd.DataFrame(report["fixture"]["train"])
    evaluation = pd.DataFrame(report["fixture"]["evaluation"])
    plans = example.schedules(train.group_id.unique())["independent"]
    removed = set(plans[0]) - set(plans[1])
    assert set(train.loc[train.coordinate_scale == 8.0, "group_id"]) == removed
    assert train.groupby("group_id").coordinate_scale.nunique().eq(1).all()
    assert train.loc[~train.group_id.isin(removed), "coordinate_scale"].eq(1).all()
    assert evaluation.coordinate_scale.eq(1).all()
    for name in ("nested", "independent"):
        levels = [m for m in report["manifests"] if m["schedule"] == name]
        assert [m["n_train_groups"] for m in levels] == [2, 5, 10, 20]
        assert [m["n_train_rows"] for m in levels] == [16, 40, 80, 160]
        for m in levels:
            expected = train[train.group_id.isin(m["group_ids"])]
            assert m["members"] == expected[["id", "group_id"]].to_dict("records")
            assert set(m["ids"]).isdisjoint(evaluation.id)
            assert set(m["group_ids"]).isdisjoint(evaluation.group_id)
            assert m["evaluation_ids"] == evaluation.id.tolist()
            assert m["evaluation_input_sha256"] == report["evaluation_input_sha256"]
        for before, after in zip(levels, levels[1:]):
            transition = next(t for t in report["transitions"] if t["schedule"] == name
                              and t["to_fraction"] == after["fraction"])
            for key, field in (("groups", "group_ids"), ("ids", "ids")):
                left, right = set(before[field]), set(after[field])
                assert transition[f"retained_{key}"] == sorted(left & right)
                assert transition[f"added_{key}"] == sorted(right - left)
                assert transition[f"dropped_{key}"] == sorted(left - right)
                for operation in ("retained", "added", "dropped"):
                    assert transition[f"n_{operation}_{key}"] == len(transition[f"{operation}_{key}"])
            if name == "nested":
                assert set(before["group_ids"]) < set(after["group_ids"])
    assert any(t["n_dropped_groups"] > 0 for t in report["transitions"]
               if t["schedule"] == "independent")


def test_real_fits_fixed_parameters_and_scores(monkeypatch):
    original = LogisticRegression.fit
    calls = []

    def spy(self, X, y, *args, **kwargs):
        calls.append((self.get_params(), len(X)))
        return original(self, X, y, *args, **kwargs)

    monkeypatch.setattr(LogisticRegression, "fit", spy)
    report = example.run_example()
    assert len(calls) == 33 == report["binary_head_fit_count"]
    assert report["router_fit_count"] == 11
    assert all(config == calls[0][0] for config, _ in calls)
    assert calls[0][0]["random_state"] == 42
    for m in report["manifests"]:
        assert len(m["coefficients"]) == 3
        assert len(m["heldout_probabilities"]) == 48
    witnesses = [w for w in report["witnesses"] if w["composition_effect_witness"]]
    assert witnesses
    assert any(abs(w["removal_delta"]) > .01 for w in witnesses)
    for w in report["witnesses"]:
        assert w["observed_delta"] == pytest.approx(w["addition_only_delta"] + w["removal_delta"])
        if w["to_fraction"] == 1.0:
            assert w["removal_delta"] == pytest.approx(0)
    # The control is a separately trained union, never a fabricated score.
    train = pd.DataFrame(report["fixture"]["train"])
    levels = [m for m in report["manifests"] if m["schedule"] == "independent"]
    controls = [m for m in report["manifests"] if m["schedule"] == "independent_union_control"]
    for before, after, control in zip(levels, levels[1:], controls):
        groups = set(before["group_ids"]) | set(after["group_ids"])
        assert set(control["group_ids"]) == groups
        assert control["ids"] == train[train.group_id.isin(groups)].id.tolist()


def test_reproducible_json_and_prediction_recomputation(tmp_path):
    first = example.run_example(tmp_path / "a")
    second = example.run_example(tmp_path / "b")
    assert first == second
    assert (tmp_path / "a/replay.json").read_bytes() == (tmp_path / "b/replay.json").read_bytes()
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    assert first["fixture_sha256"] == example.content_hash(first["fixture"])
    train = pd.DataFrame(first["fixture"]["train"])
    evaluation = pd.DataFrame(first["fixture"]["evaluation"])
    manifest = first["manifests"][0]
    router = example.FixedRouter([]).fit(train[train.id.isin(manifest["ids"])])
    np.testing.assert_allclose(router.predict_proba(evaluation.question),
                               manifest["heldout_probabilities"], rtol=0, atol=0)
    assert first["review_status"] == "not_reviewed"
