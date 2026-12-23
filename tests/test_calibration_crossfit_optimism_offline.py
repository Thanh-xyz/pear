"""Grouped synthetic optimism, membership and confirmation-label controls."""
from copy import deepcopy
import importlib
import json
import socket

import numpy as np
import pytest


@pytest.fixture
def harness(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Network forbidden in AP348")
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, deny)
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, deny)
    return importlib.import_module("examples.calibration_crossfit_optimism_offline")


def test_locked_optimism_and_same_edges(harness):
    result = harness.run_control()
    inside, oof, confirmation = result["summary"]
    assert [(r["n_rows"], r["n_groups"]) for r in result["summary"]] == [(72, 24), (72, 24), (120, 40)]
    assert inside["brier"] == pytest.approx(1 / 6)
    assert inside["ece"] == pytest.approx(0, abs=1e-12)
    for outside in (oof, confirmation):
        assert inside["brier"] < outside["brier"]
        assert inside["ece"] < outside["ece"]
    # This is a locked counterexample, NOT a universal improvement theorem.
    edges = result["manifest"]["bin_edges"]
    for summary in result["summary"]:
        bins = [b for b in result["bins"] if b["evaluation"] == summary["evaluation"]]
        assert [b["lower"] for b in bins] + [bins[-1]["upper"]] == edges
        assert sum(b["count"] for b in bins) == summary["n_rows"]
        rows = [r for r in result["predictions"] if r["evaluation"] == summary["evaluation"]]
        assert summary["brier"] == pytest.approx(np.mean([(r["prediction"] - r["label"]) ** 2 for r in rows]))


def test_fit_boundary_and_exact_oof_coverage(harness, monkeypatch):
    original = harness.fit_tier_calibrator
    calls = []
    def spy(scores, labels, method):
        calls.append((scores, labels, method))
        return original(scores, labels, method=method)
    monkeypatch.setattr(harness, "fit_tier_calibrator", spy)
    result = harness.run_control()
    manifest = result["manifest"]
    assert len(calls) == 5
    assert set(manifest["oof_counts"].values()) == {1}
    assert set(manifest["oof_counts"]) == set(manifest["calibration"]["ids"])
    fixture_by_id = {r["id"]: r for r in manifest["fixture"]}
    confirmation = manifest["confirmation_locked"]
    all_eval = []
    for fold, call in zip(manifest["folds"], calls):
        train, evaluation = fold["fit"], fold["evaluation"]
        assert not set(train["groups"]) & set(evaluation["groups"])
        assert not set(train["groups"]) & set(confirmation["groups"])
        assert not set(train["ids"]) & set(evaluation["ids"])
        assert set(train["ids"]) | set(evaluation["ids"]) == set(manifest["calibration"]["ids"])
        train_rows = [fixture_by_id[i] for i in train["ids"]]
        assert call == ([r["score"] for r in train_rows], [r["label"] for r in train_rows], "isotonic")
        assert fold["fit_sha256"] == harness.digest(train_rows)
        all_eval.extend(evaluation["ids"])
    assert sorted(all_eval) == sorted(manifest["calibration"]["ids"])
    final_rows = [fixture_by_id[i] for i in manifest["calibration"]["ids"]]
    assert calls[-1] == ([r["score"] for r in final_rows], [r["label"] for r in final_rows], "isotonic")


def test_confirmation_label_negative_control(harness):
    fixture = harness.make_fixture()
    before = deepcopy(fixture)
    baseline = harness.run_control(fixture)
    assert fixture == before
    for row in fixture:
        if row["split"] == "confirmation":
            row["label"] = 1 - row["label"]
    changed = harness.run_control(fixture)
    for key in ("folds", "final_state", "final_fit_sha256", "oof_counts", "confirmation_locked"):
        assert changed["manifest"][key] == baseline["manifest"][key]
    assert [r["prediction"] for r in changed["predictions"]] == [r["prediction"] for r in baseline["predictions"]]
    assert changed["summary"][:2] == baseline["summary"][:2]
    assert changed["summary"][2]["brier"] != baseline["summary"][2]["brier"]


@pytest.mark.parametrize("corruption", ["duplicate", "fold", "split", "missing_fold"])
def test_rejects_broken_membership(harness, corruption):
    rows = harness.make_fixture()
    if corruption == "duplicate":
        rows[1]["id"] = rows[0]["id"]
    elif corruption == "fold":
        rows[1]["fold"] = (rows[0]["fold"] + 1) % 4
    elif corruption == "split":
        rows[-1]["group_id"] = rows[0]["group_id"]
    else:
        rows = [r for r in rows if r["fold"] != 0]
    with pytest.raises(ValueError):
        harness.run_control(rows)


def test_reproducible_fixture_manifest_tables(harness, tmp_path):
    assert harness.make_fixture() == harness.make_fixture()
    assert harness.make_fixture(349) != harness.make_fixture()
    first, second = tmp_path / "first", tmp_path / "second"
    baseline = harness.run_control()
    assert baseline == harness.run_control()
    harness.export_control(first, baseline)
    harness.export_control(second)
    for name in ("manifest.json", "results.json", "summary.csv", "bins.csv", "predictions.csv"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    assert json.loads((first / "results.json").read_text()) == baseline
    assert baseline["manifest"]["fixture_sha256"] == harness.digest(harness.make_fixture())
