"""Production-metric sensitivity checks on a literal synthetic fixture only."""
from copy import deepcopy
import importlib
import json
import socket

import pytest


@pytest.fixture
def harness(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Network forbidden in AP294")

    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket.socket, "connect_ex", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    return importlib.import_module("examples.calibration_binning_sensitivity_offline")


def test_hand_computed_counterexample_and_invariants(harness):
    fixture = harness.make_fixture()
    before = deepcopy(fixture)
    result = harness.run_control(fixture)
    assert fixture == before
    assert result == harness.run_control(fixture)
    runs = result["runs"]
    assert [r["n_bins"] for r in runs] == [1, 2, 4, 8]
    assert [r["ece"] for r in runs] == pytest.approx([.1, .2, .3, .3])
    assert [r["mce"] for r in runs] == pytest.approx([.1, .375, .75, .75])
    assert runs[1]["ece"] > runs[0]["ece"]
    assert len({r["brier"] for r in runs}) == 1
    for run in runs:
        assert run["brier"] == pytest.approx(7 / 40)
        assert (run["n_total"], run["n_valid"], run["n_skipped"]) == (6, 5, 1)
        assert sum(b["count"] for b in run["bins"]) == run["n_valid"]
        assert run["input_sha256"] == harness.vector_hash(before)
    assert result["manifest"]["fixture"] == before
    assert result["manifest"]["input_sha256"] == harness.vector_hash(before)
    assert result["manifest"]["input_sha256"] == (
        "abb8830f62112383ad6a2682f9058a6cca820cb520471f3bb193636011351437")


def test_endpoints_internal_edges_empty_bins_and_missing(harness):
    runs = harness.run_control()["runs"]
    assert [b["count"] for b in runs[1]["bins"]] == [2, 3]
    assert [b["count"] for b in runs[2]["bins"]] == [1, 1, 1, 2]
    bins = runs[3]["bins"]
    assert [b["count"] for b in bins] == [1, 0, 1, 0, 1, 0, 1, 1]
    assert [bins[i]["mean_pred"] for i in (0, 2, 4, 6, 7)] == [0, .25, .5, .75, 1]
    for row in bins:
        if row["count"] == 0:
            assert all(row[key] is None for key in ("mean_pred", "frac_pos", "abs_gap"))


def test_calls_real_metric_without_mutation(harness, monkeypatch):
    from eval.plots import compute_reliability_bins

    calls = []

    def spy(y_true, y_prob, n_bins):
        calls.append((deepcopy(y_true), deepcopy(y_prob), n_bins))
        return compute_reliability_bins(y_true, y_prob, n_bins=n_bins)

    monkeypatch.setattr(harness, "compute_reliability_bins", spy)
    fixture = harness.make_fixture()
    harness.run_control(fixture)
    assert calls == [(fixture["y_true"], fixture["y_prob"], n) for n in (1, 2, 4, 8)]


def test_export_reproducible_strict_json_and_tables(harness, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    summary, bins = harness.export_control(first)
    harness.export_control(second)
    assert len(summary) == 4
    assert len(bins) == 15
    for name in ("manifest.json", "results.json", "summary.csv", "bins.csv"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    result = json.loads((first / "results.json").read_text())
    assert result == harness.run_control()
    assert "null" in (first / "bins.csv").read_text()
    assert harness.vector_hash(harness.make_fixture()) == result["manifest"]["input_sha256"]
