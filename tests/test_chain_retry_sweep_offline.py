"""AP189 budget pairing, isolation, scoring and strict accounting contracts."""
from copy import deepcopy

import pytest

from examples import chain_retry_sweep_offline as sweep


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline experiment attempted network/default transport")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


@pytest.fixture
def payload():
    return sweep.run_example()


def row(payload, case, budget, config="C2"):
    return next(r for r in payload["rows"] if (r["id"], r["budget"], r["config"]) ==
                (case, budget, config))


def test_complete_paired_grid_and_prefixes(payload):
    assert len(payload["rows"]) == len(payload["runs"]) == 42
    assert payload["prefix_checks"] == 28
    assert len({(r["id"], r["config"], r["budget"]) for r in payload["rows"]}) == 42
    damaged = deepcopy(payload["runs"])
    damaged[1]["ledger"][0]["prompt"] += "changed"
    with pytest.raises(AssertionError):
        sweep.check_prefixes(damaged)


@pytest.mark.parametrize("config", sweep.CONFIGS)
def test_benefit_plateau_and_false_accept(payload, config):
    assert [row(payload, "repair", b, config)["correct"] for b in sweep.BUDGETS] == [False, True, True]
    assert [row(payload, "late_repair", b, config)["correct"] for b in sweep.BUDGETS] == [False, False, True]
    stubborn = [row(payload, "stubborn", b, config) for b in sweep.BUDGETS]
    assert [r["total_calls"] for r in stubborn] == [3, 5, 7]
    assert [r["verify_loops"] for r in stubborn] == [1, 2, 3]
    assert all(r["correct"] is False and r["verify_passed"] is False for r in stubborn)
    assert stubborn[0]["cost_usd"] < stubborn[1]["cost_usd"] < stubborn[2]["cost_usd"]
    assert all(row(payload, "false_accept", b, config)["verify_passed"] is True and
               row(payload, "false_accept", b, config)["correct"] is False for b in sweep.BUDGETS)
    assert all(row(payload, "immediate", b, config)["total_calls"] == 3 for b in sweep.BUDGETS)


def test_error_and_missing_not_zero_or_wrong(payload):
    for case in ("malformed", "empty"):
        for budget in sweep.BUDGETS:
            r = row(payload, case, budget)
            assert r["errors"] and r["correct"] is None and r["verify_passed"] is None
            assert all(r[m] is None for m in sweep.METRICS)
    for summary in payload["summaries"]:
        assert summary["n"] == 7 and summary["scored"] == 5
        assert summary["cost_usd"] is None and summary["cost_per_question"] is None
        assert summary["latency_s"] is None and summary["latency_known"] == 5


def test_gold_cannot_drive_transport(monkeypatch, payload):
    monkeypatch.setattr(sweep, "GOLD", {key: "deliberately wrong" for key in sweep.GOLD})
    changed = sweep.run_example()
    assert changed["runs"] == payload["runs"]
    assert changed["fixture_sha256"] == payload["fixture_sha256"]
    assert changed["scoring_sha256"] != payload["scoring_sha256"]


def test_budget_order_and_repeated_execution_do_not_change_schedule(payload, monkeypatch):
    monkeypatch.setattr(sweep, "BUDGETS", (2, 0, 1))
    again = sweep.run_example()
    key = lambda r: (r["id"], r["config"], r["budget"])
    assert sorted(again["runs"], key=key) == sorted(payload["runs"], key=key)


def test_ledger_trace_and_summary_reconcile(payload):
    for run in payload["runs"]:
        result, ledger = run["result"], run["ledger"]
        assert result["total_calls"] == len(ledger) == len(result["traces"])
        for metric in sweep.METRICS:
            expected = sweep.strict_sum([c["response"][metric] for c in ledger])
            assert result[metric] is None if expected is None else result[metric] == pytest.approx(expected)
    for summary in payload["summaries"]:
        selected = [r for r in payload["rows"] if r["config"] == summary["config"] and
                    r["budget"] == summary["budget"]]
        assert summary["total_calls"] == sum(r["total_calls"] for r in selected)
        assert summary["correct"] == sum(r["correct"] is True for r in selected)
    assert sweep.strict_sum([1, None, 3]) is None


def test_correctness_not_required_to_be_monotonic():
    fixture = sweep.fixed_fixture()
    repair = next(c for c in fixture["cases"] if c["id"] == "repair")
    repair["schedule"]["solve"] = ["Đáp án: 4", "Đáp án: 3", "Đáp án: 3"]
    repair["schedule"]["verify"] = ['{"hop_le": false, "loi": "retry"}'] * 3
    result = sweep.run_example(fixture)
    assert [row(result, "repair", b)["correct"] for b in sweep.BUDGETS] == [True, False, False]
