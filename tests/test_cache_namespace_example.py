"""Offline example contract, including persisted per-request accounting."""
import sqlite3
from unittest.mock import Mock

import pytest

from examples.cache_namespace_offline import QUESTION, deterministic_encoder, run_matrix
from proxy.pipeline import question_sha256
from src.chains import chain


@pytest.mark.parametrize("mode_order", [("full", "hint"), ("hint", "full")])
def test_namespace_matrix_and_persisted_accounting(tmp_path, monkeypatch, mode_order):
    forbidden = Mock(side_effect=AssertionError("Default factory/network forbidden"))
    monkeypatch.setattr(chain, "_default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    path = tmp_path / "requests.sqlite"
    report = run_matrix(db_path=str(path), mode_order=mode_order)
    forbidden.assert_not_called()
    rows = report["rows"]
    assert len(rows) == 16
    assert len(report["model_calls"]) == len(report["factory_calls"]) == 11
    assert report["factory_calls"] == [c["tier"] for c in report["model_calls"]]
    assert report["router_calls"] == [([QUESTION], 0.5)] * 2
    previous = {}
    model_total = router_total = 0
    for row, record in zip(rows, report["records"], strict=True):
        mode, label = row["mode"], row["label"]
        assert row["error"] is None
        assert f"[SYNTHETIC {mode} " in row["answer"]
        assert ("Đáp án: 47" in row["answer"]) == (mode == "full")
        assert record["question_hash"] == question_sha256(QUESTION)
        for key in ("mode", "tier", "cached", "tokens_in", "tokens_out", "thinking_tokens", "route_reason", "error"):
            assert record[key] == row[key]
        assert record["cost"] == row["cost_usd"]
        assert row["latency_ms"] >= row["router_ms"] >= 0
        hit = label in ("auto_repeat", "auto_after_force")
        assert row["cached"] is hit
        assert row["router_calls_delta"] == int(label == "auto_cold")
        model_total += row["model_calls_delta"]
        router_total += row["router_calls_delta"]
        assert row["model_calls_total"] == model_total
        assert row["router_calls_total"] == router_total
        if hit:
            prior = previous[mode]
            assert (row["answer"], row["tier"]) == (prior["answer"], prior["tier"])
            assert row["model_calls_delta"] == 0
            assert row["tokens_in"] == row["tokens_out"] == row["thinking_tokens"] == 0
            assert row["cost_usd"] == row["router_ms"] == 0
            assert row["route_reason"] == "cache_hit:exact"
            assert row["trace"] == [{"step": "cache_hit", "match_type": "exact", "similarity": 1.0}]
        else:
            tier = row["force_tier"] or "local"
            assert row["tier"] == tier
            count = 4 if (mode, tier) == ("hint", "pro") else 1
            assert row["model_calls_delta"] == count
            assert (row["tokens_in"], row["tokens_out"], row["thinking_tokens"]) == (10 * count, 4 * count, count)
            assert row["cost_usd"] == pytest.approx(0.01 * count)
            assert len(row["trace"]) == count
            if label == "forced":
                assert row["router_ms"] == 0
                assert row["route_reason"] == f"forced:{tier}"
                assert row["answer"] != previous[mode]["answer"]
            previous[mode] = row
    stats = report["stats"]
    assert stats["total_requests"] == len(report["records"]) == 16
    assert stats["cache_hits"] == 8
    assert stats["cache_hit_rate"] == 0.5
    assert stats["tier_counts"] == {"local": 8, "flash": 4, "pro": 4}
    assert stats["unknown_cost_requests"] == 0
    assert stats["total_cost_usd"] == stats["known_cost_usd"] == pytest.approx(0.11)
    with sqlite3.connect(path) as db:
        persisted = db.execute("SELECT mode, tier, cached, tokens_in, tokens_out, thinking_tokens, cost FROM requests ORDER BY id").fetchall()
    assert persisted == [tuple(r[k] for k in ("mode", "tier", "cached", "tokens_in", "tokens_out", "thinking_tokens", "cost")) for r in report["records"]]
    assert sum(r[3] for r in persisted) == 110
    assert sum(r[4] for r in persisted) == 44
    assert sum(r[5] for r in persisted) == 11


def test_encoder_is_deterministic():
    assert deterministic_encoder(QUESTION) == deterministic_encoder(QUESTION)
    assert deterministic_encoder(QUESTION) != deterministic_encoder("12 + 36")


def test_invalid_mode_order():
    with pytest.raises(ValueError, match="mode_order"):
        run_matrix(mode_order=("full", "full"))
