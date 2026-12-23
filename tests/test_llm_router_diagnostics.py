"""Offline-only contracts; explicit factories and network/default-client guards."""
from copy import deepcopy
from pathlib import Path
import re
import socket

import numpy as np
import pytest

from eval.llm_router_diagnostics import summarize_llm_router_observations


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)


def record(**changes):
    row = {"id": "001", "source": "a", "split": "synthetic", "chosen_tier": 2,
           "observation": {"router_tier": "local", "difficulty": 5,
                           "parse_error": False, "error": None,
                           "cost_usd": 0.0, "latency_s": 0.0}}
    row.update(changes)
    return row


def test_readme_fake_local_flash_runs_all_failure_paths():
    text = Path("examples/llm_router_diagnostics_README.md").read_text()
    namespace = {}
    exec(compile(re.search(r"```python\n(.*?)```", text, re.S).group(1), "README", "exec"), namespace)
    table = namespace["table"]
    assert len(table) == 2
    for row in table.to_dict("records"):
        assert row["n_total"] == 6
        assert row["n_valid_rating"] == 4
        assert row["n_parse_error"] == row["n_client_error"] == 1
        assert row["n_fallback"] == 2
        for name in ("valid_rating", "parse_error", "client_error", "fallback"):
            assert row[f"{name}_denominator"] == 6
            assert row[f"{name}_rate"] == row[f"n_{name}"] / 6
        assert row["cost_usd_known_subtotal"] == pytest.approx(0.04)
        assert row["cost_usd_unknown_count"] == 2
        assert row["cost_usd_strict_total"] is None
        assert row["latency_s_coverage"] == 5 / 6
        assert row["input_tokens_unknown_count"] == 6
        assert row["input_tokens_known_subtotal"] is None
        expected = 0.2 if row["router_tier"] == "local" else 0.4
        assert row["latency_s_p50"] == row["latency_s_p95"] == expected


def test_scopes_duplicates_string_ids_and_input_immutability():
    a = record()
    b = record(source="b")
    c = record(split="other")
    d = record()
    d["observation"]["router_tier"] = "flash"
    records = [a, b, c, d]
    original = deepcopy(records)
    table = summarize_llm_router_observations(records)
    assert len(table) == 4 and table.n_total.tolist() == [1] * 4
    assert table.n_fallback.tolist() == [0] * 4
    assert records == original
    with pytest.raises(ValueError, match="Duplicate ID"):
        summarize_llm_router_observations([a, deepcopy(a)])
    for invalid in (1, None, "", " "):
        with pytest.raises(ValueError, match="id"):
            summarize_llm_router_observations([record(id=invalid)])


@pytest.mark.parametrize("field", ["cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens"])
@pytest.mark.parametrize("bad", [True, np.bool_(False), -1, float("nan"), float("inf"), -float("inf"), "0"])
def test_reject_malformed_measurements(field, bad):
    row = record()
    row["observation"][field] = bad
    with pytest.raises(ValueError, match="measurement"):
        summarize_llm_router_observations([row])


def test_partial_and_all_unknown_telemetry_percentiles_and_separate_tokens():
    rows = [record(id=str(i)) for i in range(3)]
    for row, latency, cost in zip(rows, [1.0, 3.0, None], [0.0, 0.1, None]):
        row["observation"].update(latency_s=latency, cost_usd=cost,
                                  input_tokens=5, output_tokens=3, thinking_tokens=2)
    row = summarize_llm_router_observations(rows).iloc[0]
    assert row.cost_usd_known_count == 2 and row.cost_usd_unknown_count == 1
    assert row.cost_usd_known_subtotal == 0.1 and row.cost_usd_strict_total is None
    assert row.latency_s_p50 == 2.0 and row.latency_s_p95 == pytest.approx(2.9)
    assert row.latency_s_coverage == 2 / 3
    assert row.output_tokens_strict_total == 9 and row.thinking_tokens_strict_total == 6
    unknown = record()
    unknown["observation"].update(cost_usd=None, latency_s=None)
    row = summarize_llm_router_observations([unknown]).iloc[0]
    assert row.cost_usd_known_subtotal is row.cost_usd_strict_total is None
    assert row.latency_s_p50 is row.latency_s_p95 is None
    assert row.latency_s_coverage == 0


def test_known_zero_empty_schema_and_integer_tokens():
    row = summarize_llm_router_observations([record()]).iloc[0]
    assert row.cost_usd_strict_total == row.latency_s_p95 == 0.0
    assert row.cost_usd_unknown_count == 0 and row.latency_s_coverage == 1
    table = summarize_llm_router_observations([])
    assert table.empty and "n_fallback" in table and "limitation" in table.attrs
    item = record()
    item["observation"]["input_tokens"] = 1.5
    with pytest.raises(ValueError):
        summarize_llm_router_observations([item])


@pytest.mark.parametrize("change", [
    {"difficulty": True}, {"difficulty": 6}, {"difficulty": 3.0},
    {"difficulty": None}, {"parse_error": 1}, {"error": ""},
    {"parse_error": True}, {"error": "TimeoutError"},
    {"difficulty": None, "parse_error": True, "error": "TimeoutError"},
    {"router_tier": "unknown"},
])
def test_reject_inconsistent_observations(change):
    item = record()
    item["observation"].update(change)
    with pytest.raises(ValueError):
        summarize_llm_router_observations([item])


@pytest.mark.parametrize("chosen", [True, "pro", -1, 3, None])
def test_reject_invalid_chosen_tier(chosen):
    with pytest.raises(ValueError):
        summarize_llm_router_observations([record(chosen_tier=chosen)])


def test_fallback_requires_pro_and_error_details_not_exposed():
    item = record(chosen_tier=0)
    item["observation"].update(difficulty=None, error="private-detail")
    with pytest.raises(ValueError, match="Pro fallback"):
        summarize_llm_router_observations([item])
    item["chosen_tier"] = 2
    table = summarize_llm_router_observations([item])
    assert table.iloc[0].n_client_error == table.iloc[0].n_fallback == 1
    assert "private-detail" not in table.to_json()
    del item["observation"]["parse_error"]
    with pytest.raises(ValueError, match="Missing"):
        summarize_llm_router_observations([item])
