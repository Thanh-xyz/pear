"""Network-blocked, synthetic-only evidence for actual ablation fit membership."""
import hashlib
import importlib
import json
import socket

import pandas as pd
import pytest

from examples import train_size_manifest_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def test_import_does_not_write_or_execute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    def forbidden(*args, **kwargs):
        pytest.fail("import must not call ablation")
    monkeypatch.setattr("eval.ablation.run_train_size_ablation", forbidden)
    with monkeypatch.context() as context:
        context.setattr("pathlib.Path.write_text", forbidden)
        importlib.reload(example)
    assert list(tmp_path.iterdir()) == []
    # Restore the imported symbol as well, regardless of pytest execution order.
    monkeypatch.undo()
    importlib.reload(example)


def test_actual_fit_membership_and_input_integrity(tmp_path, monkeypatch):
    train, evaluation = example.build_fixture()
    before_train, before_eval = train.copy(deep=True), evaluation.copy(deep=True)
    monkeypatch.setattr(example, "build_fixture", lambda: (train, evaluation))
    helper = example.run_train_size_ablation
    calls, fits = [], []
    original_fit = example.RecordingRouter.fit

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return helper(*args, **kwargs)

    def fit_spy(self, frame):
        fits.append(frame.copy(deep=True))
        return original_fit(self, frame)

    monkeypatch.setattr(example, "run_train_size_ablation", spy)
    monkeypatch.setattr(example.RecordingRouter, "fit", fit_spy)
    report = example.run_example(tmp_path / "manifest.json")
    assert len(calls) == 1 and "evaluator" not in calls[0]
    assert len(fits) == 4
    pd.testing.assert_frame_equal(train, before_train)
    pd.testing.assert_frame_equal(evaluation, before_eval)
    previous_ids, previous_groups = set(), set()
    for manifest, fit, fraction, groups in zip(
            report["manifests"], fits, [0.1, 0.25, 0.5, 1.0], [2, 5, 10, 20]):
        assert manifest["seed"] == 42 and manifest["fraction"] == fraction
        assert manifest["ids"] == fit.id.tolist()
        assert all(isinstance(value, str) for value in manifest["ids"] + manifest["group_ids"])
        assert manifest["members"] == fit[["id", "group_id"]].to_dict("records")
        selected_groups, ids = set(manifest["group_ids"]), set(manifest["ids"])
        assert previous_ids < ids and previous_groups < selected_groups
        assert selected_groups.isdisjoint(evaluation.group_id)
        expected = train.loc[train.group_id.isin(selected_groups)]
        pd.testing.assert_frame_equal(fit, expected)
        assert manifest["n_train_rows"] == len(expected)
        assert manifest["n_train_groups"] == groups == len(selected_groups)
        encoded = json.dumps(expected.to_dict("records"), ensure_ascii=False,
                             sort_keys=True, separators=(",", ":"), allow_nan=False)
        assert manifest["fit_input_sha256"] == hashlib.sha256(encoded.encode()).hexdigest()
        previous_ids, previous_groups = ids, selected_groups
    assert previous_ids == set(train.id)
    assert report["manifests"][-1]["fit_input_sha256"] == report["train_input_sha256"]


def test_reproducible_strict_json_and_seed_variation(tmp_path):
    path = tmp_path / "first.json"
    first = example.run_example(path)
    other_path = tmp_path / "second.json"
    assert first == example.run_example(other_path)
    assert path.read_bytes() == other_path.read_bytes()
    def forbidden_constant(value):
        pytest.fail(f"nonfinite JSON: {value}")
    assert json.loads(path.read_text(), parse_constant=forbidden_constant) == first
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    assert first["synthetic_only"] is True
    assert all(row["pro_auc"] is None for row in first["results"])
    assert all(row["local_auc"] is not None and row["apgr"] is not None
               for row in first["results"])
    different = example.run_example(tmp_path / "seed7.json", seed=7)
    assert first["fixture_sha256"] == different["fixture_sha256"]
    assert first["manifests"][0]["ids"] != different["manifests"][0]["ids"]
    assert first["fixture_sha256"] == example.content_hash(first["fixture"])
    assert first["evaluation_input_sha256"] == example.content_hash(first["fixture"]["evaluation"])
