"""Offline permutation contracts; production is exercised, not reimplemented."""
from collections import Counter
import importlib.util
from itertools import product
from pathlib import Path
import socket
import sys
import types

import pandas as pd
import pytest

from examples import self_consistency_tie_order_offline as example
from src.routers.cascade import majority_consensus


@pytest.fixture(autouse=True)
def block_default_client_and_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("default client/network forbidden in offline example")

    client = types.ModuleType("src.llm_client")
    client.__getattr__ = forbidden
    monkeypatch.setitem(sys.modules, "src.llm_client", client)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)


def test_import_is_inert(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("import must not sample or build a table")

    monkeypatch.setattr(pd, "DataFrame", forbidden)
    monkeypatch.setattr("src.routers.cascade.majority_consensus", forbidden)
    monkeypatch.setattr("src.routers.cascade.run_self_consistency_cascade", forbidden)
    spec = importlib.util.spec_from_file_location("tie_order_import_probe", example.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)


def test_real_helpers_called_for_every_order(monkeypatch):
    helper_calls, cascade_calls = [], []
    helper, cascade = example.majority_consensus, example.run_self_consistency_cascade

    def observed_helper(*args, **kwargs):
        helper_calls.append((args, kwargs))
        return helper(*args, **kwargs)

    def observed_cascade(*args, **kwargs):
        cascade_calls.append(kwargs)
        return cascade(*args, **kwargs)

    monkeypatch.setattr(example, "majority_consensus", observed_helper)
    monkeypatch.setattr(example, "run_self_consistency_cascade", observed_cascade)
    output = example.run_example()
    assert isinstance(output["table"], pd.DataFrame)
    assert len(helper_calls) == len(cascade_calls) == len(output["table"]) == 19


@pytest.mark.parametrize("scenario,size,answer,tier,calls", [
    ("unique_majority_k3", 3, "11", "local", 3),
    ("unique_majority_k4", 4, "11", "local", 4),
    ("threshold_tie_k4", 6, None, "local", 4),
    ("below_threshold_k3", 6, "99", "flash", 6),
])
def test_all_distinct_orders_and_exact_traces(scenario, size, answer, tier, calls):
    output = example.run_example()
    table = output["table"]
    rows = table[table.scenario == scenario]
    assert len(rows) == rows.order.nunique() == size
    assert set(rows.final_tier) == {tier}
    assert set(rows.calls_count) == {calls}
    assert rows.correctness.isna().all()
    assert rows.cost_usd.isna().all() and rows.latency_s.isna().all()
    traces = {item["row_id"]: item["result"] for item in output["traces"]}
    for row in rows.itertuples():
        assert Counter(row.order) == Counter(row.vote_multiset)
        assert row.k == len(row.order) and row.min_votes == 2
        expected = row.order[0] if scenario == "threshold_tie_k4" else answer
        assert row.answer == expected
        assert row.local_consensus == (None if tier == "flash" else expected)
        result = traces[row.row_id]
        expected_responses = list(row.order) + (["99"] * row.k if tier == "flash" else [])
        expected_tiers = ["local"] * row.k + (["flash"] * row.k if tier == "flash" else [])
        assert [step["response"] for step in result["trace"]] == expected_responses
        assert result["tiers_invoked"] == expected_tiers
        assert len(result["trace"]) == calls
    if scenario == "threshold_tie_k4":
        assert rows.answer.value_counts().to_dict() == {"11": 3, "22": 3}
        assert majority_consensus(["11", "22", "22", "11"]) == "11"


def test_k3_two_vote_threshold_cannot_have_two_qualifying_answers():
    for votes in product(("11", "22", "33", ""), repeat=3):
        counts = Counter(vote for vote in votes if vote)
        qualifying = [answer for answer, count in counts.items() if count >= 2]
        assert len(qualifying) <= 1
        assert majority_consensus(votes, min_votes=2) == (qualifying[0] if qualifying else None)


def test_repeatability_and_readme_exists():
    left, right = example.run_example(), example.run_example()
    pd.testing.assert_frame_equal(left["table"], right["table"])
    assert left["traces"] == right["traces"]
    assert left["input_sha256"] == right["input_sha256"]
    assert len(left["input_sha256"]) == 64
    assert Path(example.__file__).with_name("self_consistency_tie_order_README.md").is_file()
