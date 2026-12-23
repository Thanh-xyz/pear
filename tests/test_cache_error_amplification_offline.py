"""Offline accounting and payload-version regressions for AP535."""
import json
import socket

import pytest

from examples.cache_error_amplification_offline import digest, ratio, run_replay


@pytest.fixture
def replay(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("network forbidden in AP535")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    return run_replay()


def test_same_sources_different_blast_radius(replay):
    summaries = {s["scenario"]: s for s in replay["summary"]}
    for name, hits, total in [("low_reuse", 1, 2), ("high_reuse", 5, 6), ("high_reuse_repaired", 2, 3)]:
        row = summaries[name]
        assert row["requests"] == 8
        assert row["wrong_entry_versions_inserted"] == row["distinct_wrong_entry_ids"] == 1
        assert row["wrong_replay_hits"] == hits
        assert row["total_wrong_requests"] == total
        assert row["amplification_total_per_wrong_version"] == total


def test_reconcile_every_request_and_version(replay):
    assert len({r["request_id"] for r in replay["ledger"]}) == 32
    events = {e["origin_event_id"]: e for e in replay["events"]}
    for row in replay["ledger"]:
        event = events[row["origin_event_id"]]
        for key in ("origin_entry_id", "entry_version", "answer", "payload_sha256", "origin_request_id"):
            assert row[key] == event[key]
        if not row["hit"]:
            assert row["origin_request_id"] == row["request_id"]
    for s in replay["summary"]:
        rows = [r for r in replay["ledger"] if r["scenario"] == s["scenario"]]
        attributed = [a for a in replay["attribution"] if a["scenario"] == s["scenario"]]
        assert s["requests"] == s["hits"] + s["misses"] == len(rows)
        assert s["total_wrong_requests"] == s["wrong_replay_hits"] + s["wrong_source_requests"]
        assert sum(a["served_requests"] for a in attributed) == len(rows)
        assert sum(a["wrong_requests"] for a in attributed) == s["total_wrong_requests"]


def test_upsert_corrects_without_rewriting_past(replay):
    rows = [r for r in replay["ledger"] if r["scenario"] == "high_reuse_repaired" and r["origin_entry_id"] == "sum"]
    assert [r["entry_version"] for r in rows] == [1, 1, 1, 2, 2, 2]
    assert [r["request_wrong"] for r in rows] == [True] * 3 + [False] * 3
    assert len({r["payload_sha256"] for r in rows}) == 2
    assert all(r["origin_request_id"] is None for r in rows[3:])
    assert {r["match_type"] for r in rows[3:]} == {"exact", "semantic"}


def test_hit_kind_is_not_correctness(replay):
    hits = [r for r in replay["ledger"] if r["hit"]]
    for kind in ("exact", "semantic"):
        assert {r["request_wrong"] for r in hits if r["match_type"] == kind} == {True, False}


def test_zero_denominator_and_determinism(replay):
    clean = next(s for s in replay["summary"] if s["scenario"] == "clean_control")
    assert clean["wrong_entry_versions_inserted"] == clean["total_wrong_requests"] == 0
    assert clean["amplification_total_per_wrong_version"] is None
    assert clean["replay_hits_per_wrong_version"] is None
    assert ratio(0, 0) is None
    assert digest(replay) == digest(run_replay())
    json.dumps(replay, allow_nan=False)
