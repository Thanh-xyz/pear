"""Offline runtime parity and accounting; any network attempt fails the test."""
from copy import deepcopy
import json
import socket

import pytest

from examples import c3_mode_pair_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Network/default client is forbidden in this offline example")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)


def test_reproducible_and_json_safe():
    first = example.run_example()
    assert first["fixture_sha256"] == "087d73366b5d7cce6e06db2c9c8ea839cc4f6a8046f76049e21676e1d3fab3f7"
    assert first == example.run_example()
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    assert len(first["pairs"]) == 4
    assert all(pair["pre_tutor_equal"] for pair in first["pairs"])
    assert len(example.accounting_table(first)) == 24


@pytest.mark.parametrize("question_id,steps", [
    ("first_pass", ["analyze", "solve", "verify", "tutor"]),
    ("repair_once", ["analyze", "solve", "verify", "solve", "verify", "tutor"]),
    ("retry_exhausted", ["analyze", "solve", "verify", "solve", "verify"]),
    ("unknown_telemetry", ["analyze", "solve", "verify", "tutor"]),
])
def test_pair_order_feedback_and_isolation(question_id, steps):
    runs = [run for run in example.run_example()["runs"] if run["question_id"] == question_id]
    assert len(runs) == 2
    for run in runs:
        assert [trace["step"] for trace in run["result"]["traces"]] == steps
        assert all("TUTOR_" not in entry["prompt"] for entry in run["ledger"])
        if question_id == "retry_exhausted":
            assert run["final_text"] is None and not run["success"]
            assert run["diagnostic_text"]
        else:
            assert run["success"]
            assert run["final_text"].startswith(f'TUTOR_{run["mode"]}_{question_id}:')
        if question_id in ("repair_once", "retry_exhausted"):
            assert f"FEEDBACK_{question_id}_1" in run["ledger"][3]["prompt"]
    assert runs[0]["ledger"][0] is not runs[1]["ledger"][0]


def test_stage_accounting_reconciles_and_unknowns_propagate():
    payload = example.run_example()
    for run in payload["runs"]:
        rows = {row["stage"]: row for row in payload["accounting"]
                if (row["question_id"], row["mode"]) == (run["question_id"], run["mode"])}
        for metric in example.METRICS:
            a, b, total = (rows[stage][metric] for stage in ("pre_tutor", "tutor", "total"))
            if a is None or b is None:
                assert total is None
            else:
                assert total == pytest.approx(a + b)
            assert run["result"][metric] == total
        if run["question_id"] == "unknown_telemetry":
            assert rows["pre_tutor"]["cost_usd"] is None
            assert rows["tutor"]["cost_usd"] is not None
            assert rows["tutor"]["thinking_tokens"] is None
            assert rows["total"]["thinking_tokens"] is None
        if not run["success"]:
            assert rows["tutor"]["calls"] == 0
            assert all(rows["tutor"][metric] == 0 for metric in example.METRICS)


def test_factory_and_fixtures_are_fresh():
    fixture = example.fixed_fixture()
    original = deepcopy(fixture)
    a = example.ScheduledFactory(fixture["cases"][0]["pre_tutor"])
    b = example.ScheduledFactory(fixture["cases"][0]["pre_tutor"])
    a("pro").generate("test prompt")
    a.schedule[0]["response"]["text"] = "mutated"
    assert not b.ledger and b.schedule[0]["response"]["text"] != "mutated"
    assert fixture == original == example.fixed_fixture()


def test_full_minus_hint_is_only_tutor_overhead():
    rows = example.run_example()["accounting"]
    for question_id in ("first_pass", "repair_once"):
        selected = {(row["mode"], row["stage"]): row for row in rows
                    if row["question_id"] == question_id}
        for metric in example.METRICS:
            delta = selected["full", "total"][metric] - selected["hint", "total"][metric]
            overhead = selected["full", "tutor"][metric] - selected["hint", "tutor"][metric]
            assert delta == pytest.approx(overhead)
