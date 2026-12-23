"""Offline /stats renderer contract, independent of chat completion envelopes."""
from collections import UserDict
from copy import deepcopy
import socket

import pytest

from demo import ProxyDemoClient, format_stats_markdown


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/default HTTP forbidden")
    monkeypatch.setattr(ProxyDemoClient, "_http", forbidden)
    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)


def row(payload, label):
    prefix = f"| {label} | "
    return next(line[len(prefix):-2] for line in format_stats_markdown(payload).splitlines()
                if line.startswith(prefix))


BAD = [None, True, False, "0", "NaN", [], {}, float("nan"),
       float("inf"), -float("inf"), 10**400, -(10**400)]


@pytest.mark.parametrize("payload", [None, [], [1], "private payload", 1, True, 1.5])
def test_top_level_requires_mapping_without_echoing_payload(payload):
    assert format_stats_markdown(payload) == (
        "Không thể hiển thị thống kê: payload /stats không hợp lệ (unknown).")


@pytest.mark.parametrize("field", ["tier_counts", "tier_percentages"])
@pytest.mark.parametrize("value", [None, [], [1], "scalar", 7, False])
def test_nested_containers_do_not_crash_or_invent_zero(field, value):
    assert row({field: value}, "Tầng 0 · Local") == "unknown (unknown)"


@pytest.mark.parametrize("field,label", [
    ("total_requests", "Tổng yêu cầu"), ("cache_hits", "Cache hit"),
    ("unknown_cost_requests", "Yêu cầu chưa rõ chi phí"),
    ("tier_counts", "Tầng 0 · Local"),
])
@pytest.mark.parametrize("value", BAD + [-1, -0.5, 0.0, 1.0, 1.25])
def test_counts_require_nonnegative_builtin_integers(field, label, value):
    payload = {field: {"local": value} if field == "tier_counts" else value}
    assert row(payload, label) == ("unknown (unknown)" if field in ("cache_hits", "tier_counts") else "unknown")


@pytest.mark.parametrize("field,label", [
    ("total_cost_usd", "Tổng chi phí"), ("known_cost_usd", "Chi phí đã biết"),
    ("latency_ms_p50", "Độ trễ p50"), ("latency_ms_p95", "Độ trễ p95"),
])
@pytest.mark.parametrize("value", BAD + [-1, -0.5])
def test_measurements_reject_invalid_values(field, label, value):
    assert row({field: value}, label) == "unknown"


@pytest.mark.parametrize("value", BAD + [-1, -0.01, 1.01, 100])
def test_cache_rate_is_a_fraction(value):
    assert row({"cache_hit_rate": value}, "Cache hit") == "unknown (unknown)"


@pytest.mark.parametrize("value", BAD + [-1, -0.01, 100.01])
def test_tier_percentage_is_bounded(value):
    assert row({"tier_percentages": {"local": value}}, "Tầng 0 · Local") == "unknown (unknown)"


@pytest.mark.parametrize("field", ["estimated_savings_vs_always_pro_usd", "estimated_savings_pct"])
@pytest.mark.parametrize("value", BAD)
def test_savings_reject_nonfinite_or_non_numeric_values(field, value):
    assert row({field: value}, "Ước tính tiết kiệm so với luôn dùng Pro") == "unknown (unknown)"


def test_valid_payload_exact_rows_preserves_partial_cost_and_signed_savings():
    payload = {
        "total_requests": 4, "tier_counts": {"local": 0, "flash": 3, "pro": 1},
        "tier_percentages": {"local": 0, "flash": 75, "pro": 25},
        "total_cost_usd": None, "known_cost_usd": 0.0125, "unknown_cost_requests": 1,
        "latency_ms_p50": 0, "latency_ms_p95": 123.456, "cache_hits": 1,
        "cache_hit_rate": 0.25, "estimated_savings_vs_always_pro_usd": -0.02,
        "estimated_savings_pct": -150,
    }
    before = deepcopy(payload)
    assert format_stats_markdown(payload) == "\n".join([
        "| Chỉ số | Giá trị |", "|---|---:|", "| Tổng yêu cầu | 4 |",
        "| Tầng 0 · Local | 0 (0.00%) |", "| Tầng 1 · Flash | 3 (75.00%) |",
        "| Tầng 2 · Pro | 1 (25.00%) |", "| Tổng chi phí | unknown |",
        "| Chi phí đã biết | $0.01250000 |", "| Yêu cầu chưa rõ chi phí | 1 |",
        "| Độ trễ p50 | 0.00 ms |", "| Độ trễ p95 | 123.46 ms |",
        "| Cache hit | 1 (25.00%) |",
        "| Ước tính tiết kiệm so với luôn dùng Pro | $-0.02000000 (-150.00%) |",
    ])
    assert payload == before
    assert format_stats_markdown(UserDict(payload)) == format_stats_markdown(payload)


@pytest.mark.parametrize("rate,pct", [(0, 0), (1, 100)])
def test_inclusive_percentage_boundaries_and_nested_mapping(rate, pct):
    payload = UserDict(cache_hit_rate=rate, tier_counts=UserDict(local=0),
                       tier_percentages=UserDict(local=pct))
    assert row(payload, "Cache hit") == f"unknown ({pct:.2f}%)"
    assert row(payload, "Tầng 0 · Local") == f"0 ({pct:.2f}%)"


def test_finite_extremes_do_not_overflow_and_backend_is_not_recomputed():
    payload = {"total_requests": 2, "tier_counts": {"local": 5},
               "tier_percentages": {"local": 12.5}, "latency_ms_p50": 1e308,
               "estimated_savings_pct": -1e308, "cache_hit_rate": 1e308}
    assert row(payload, "Tầng 0 · Local") == "5 (12.50%)"
    assert row(payload, "Cache hit") == "unknown (unknown)"
    rendered = format_stats_markdown(payload).lower()
    assert "nan" not in rendered and "inf" not in rendered


def test_missing_and_zero_cost_remain_distinct():
    assert row({}, "Tổng chi phí") == "unknown"
    assert row({"total_cost_usd": 0}, "Tổng chi phí") == "$0.00000000"
    assert row({"known_cost_usd": 0}, "Chi phí đã biết") == "$0.00000000"
