"""Hand references and offline contract for AP515."""
import json
import socket

import pytest

from examples.phobert_per_tier_calibration_offline import (
    export_control, fixture_hash, make_fixture, run_control,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Network forbidden in SYNTHETIC diagnostic")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def indexed():
    return {(r["scenario"], r["tier"]): r for r in run_control()["runs"]}


def test_hand_references_and_cancellation():
    runs = indexed()
    for tier, brier, ece in [("local", 1/16, 1/4), ("flash", 5/16, 1/4),
                              ("pro", 3/16, 0), ("pooled", 3/16, 0)]:
        r = runs["balanced", tier]
        assert r["brier"] == pytest.approx(brier)
        assert r["ece"] == pytest.approx(ece)
        assert r["n_valid"] == (24 if tier == "pooled" else 8)
        assert r["n_skipped"] == (3 if tier == "pooled" else 1)
        assert r["n_questions"] == 9
        assert sum(b["count"] for b in r["bins"]) == r["n_valid"]
        assert r["bins"][1]["mean_pred"] == 1/4
        assert r["unit"] == "question-tier copies"
    assert runs["balanced", "local"]["bins"][1]["frac_pos"] == 0
    assert runs["balanced", "flash"]["bins"][1]["frac_pos"] == 1/2


def test_composition_only_changes_multiplicity():
    runs = indexed()
    for tier in ("local", "flash", "pro"):
        a, b = runs["balanced", tier], runs["local_heavy", tier]
        assert (a["ece"], a["brier"]) == (b["ece"], b["brier"])
        assert b["n_valid"] == a["n_valid"] * (3 if tier == "local" else 1)
    pooled = runs["local_heavy", "pooled"]
    assert (pooled["n_total"], pooled["n_valid"], pooled["n_skipped"]) == (45, 40, 5)
    assert pooled["ece"] == pytest.approx(1/10)
    assert pooled["brier"] == pytest.approx(11/80)


def test_order_hash_and_no_mutation():
    rows = make_fixture()
    before = json.dumps(rows, sort_keys=True)
    assert run_control(rows) == run_control(list(reversed(rows)))
    assert fixture_hash(rows) == fixture_hash(list(reversed(rows)))
    assert json.dumps(rows, sort_keys=True) == before
    assert sum(r["score"] for r in rows[:3]) == 0.75
    rows[0]["score"] = 0.5
    assert fixture_hash(rows) != fixture_hash(make_fixture())


def test_missing_and_empty_not_wrong():
    result = run_control()
    pooled = result["runs"][3]
    assert (pooled["missing_score"], pooled["missing_outcome"]) == (2, 2)
    rows = make_fixture()
    for r in rows:
        r["outcome"] = None
    for r in run_control(rows)["runs"]:
        assert r["n_valid"] == 0
        assert r["ece"] is None and r["brier"] is None
        assert all(b["frac_pos"] is None for b in r["bins"])


def test_offline_export(tmp_path):
    summary, bins = export_control(tmp_path)
    assert len(summary) == 8 and len(bins) == 32
    assert (tmp_path / "reliability.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    result = json.loads((tmp_path / "results.json").read_text())
    assert result["manifest"]["synthetic_only"] is True
    assert result["manifest"]["review_status"] == "not_reviewed"
    assert result["manifest"]["seed"] is None
    json.dumps(result, allow_nan=False)
