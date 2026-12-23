"""Offline end-to-end wiring, schedule and independent ledger regression."""
from copy import deepcopy

import pytest

from examples.chain_mix_policy_offline import (
    ScheduledFactory, comparison_tables, fixed_fixture, fixture_hash, run_example,
)
from src.chains.chain import run_chain


@pytest.fixture(autouse=True)
def forbid_default(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Default client must never be called")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)


def test_reproducible_fixture_and_complete_run():
    before = fixed_fixture()
    payload = run_example()
    assert payload == run_example()
    assert before == fixed_fixture()
    assert fixture_hash(before) == payload["fixture_sha256"]
    assert payload["fixture_sha256"] == "8ab1ad94382b69173034dd66641ee882910fa66bc3aaf482327d5fd99e0a87a8"
    assert len(payload["rows"]) == 10
    assert len(payload["paired"]) == 5
    assert sum(len(run["ledger"]) for run in payload["runs"]) == 46
    for run in payload["runs"]:
        expected = ["pro" if run["config"] == "C2" or call["step"] == "solve"
                    else "flash" for call in run["ledger"]]
        assert [call["actual_tier"] for call in run["ledger"]] == expected


def test_unknown_paired_denominators_and_no_advantage_assumption():
    payload = run_example()
    pairs = {row["id"]: row for row in payload["paired"]}
    assert pairs["mix_not_cheaper"]["mix_minus_c2_cost_usd"] > 0
    assert pairs["mix_not_cheaper"]["C2-mix_verify_passed"] is True
    assert pairs["mix_not_cheaper"]["C2-mix_correct"] is False
    assert pairs["retry_exhausted"]["C2_correct"] is True
    assert pairs["retry_exhausted"]["C2_verify_passed"] is False
    for config in ("C2", "C2-mix"):
        assert pairs["repair_once"][config + "_verify_loops"] == 2
        assert pairs["retry_exhausted"][config + "_verify_loops"] == 3
        for key in ("cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens"):
            assert pairs["missing_telemetry"][config + "_" + key] is None
            assert pairs["missing_telemetry"][config + "_" + key + "_unknown_calls"] == 1
    for row in payload["summary"]:
        assert row["n"] == row["correctness_known_n"] == 5
        assert row["cost_known_n"] == row["latency_known_n"] == 4
        assert row["cost_unknown_n"] == row["latency_unknown_n"] == 1
    c2, mix = payload["summary"]
    assert c2["accuracy"] == 1.0
    assert mix["accuracy"] == .6
    assert c2["mean_cost_known_usd"] == pytest.approx(.45)
    assert mix["mean_cost_known_usd"] == pytest.approx(.2575)
    assert c2["verify_loops_total"] == 8
    assert mix["verify_loops_total"] == 10
    assert c2["synthetic_latency_p50_s"] == pytest.approx(4.)
    assert c2["synthetic_latency_p95_s"] == pytest.approx(6.7)
    assert mix["synthetic_latency_p50_s"] == pytest.approx(3.2)
    assert mix["synthetic_latency_p95_s"] == pytest.approx(3.8)
    paired, _ = comparison_tables(payload)
    assert paired.loc[paired.id == "missing_telemetry", "mix_minus_c2_cost_usd"].iloc[0] is None


def test_retry_feedback_and_metadata_totals():
    payload = run_example()
    for run in payload["runs"]:
        for index, call in enumerate(run["ledger"]):
            if call["step"] == "solve" and call["attempt"] > 1:
                assert f"Sửa phép cộng vòng {call['attempt'] - 1}" in call["prompt"]
        if run["id"] == "first_pass":
            assert run["result"]["input_tokens"] == 60
            assert run["result"]["output_tokens"] == 30
            assert run["result"]["thinking_tokens"] == 6
            assert run["result"]["cost_usd"] == pytest.approx(.3 if run["config"] == "C2" else .12)
            assert run["result"]["latency_s"] == pytest.approx(3. if run["config"] == "C2" else 1.4)


@pytest.mark.parametrize("tamper", ["tier", "attempt", "cost", "unused"])
def test_independent_reconciliation_rejects_trace_or_dispatch_drift(tamper):
    case = fixed_fixture()["cases"][0]
    factory = ScheduledFactory(case["question"], case["schedules"]["C2"])
    result = run_chain(case["question"], config="C2", client_factory=factory)
    if tamper == "tier":
        factory.ledger[0]["actual_tier"] = "flash"
    elif tamper == "attempt":
        result.traces[1].attempt = 2
    elif tamper == "cost":
        result.cost_usd = 0
    else:
        factory.schedule.append(deepcopy(factory.schedule[-1]))
    with pytest.raises(AssertionError):
        factory.reconcile(result)
