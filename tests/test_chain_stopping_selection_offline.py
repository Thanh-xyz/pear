"""AP321 independent hand ledger and metamorphic stopping-selection checks."""
from dataclasses import replace
import json

import pytest

from examples import chain_stopping_selection_offline as experiment


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network/default model forbidden")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def test_selection_witness_and_same_id_comparison():
    result = experiment.run_example()
    assert len(result["rows"]) == 12
    low, early, late = result["observed"]
    assert (low["n"], low["correctness_known"], low["accuracy"]) == (6, 5, .4)
    assert early["ids"] == ["easy-a", "easy-b"]
    assert (early["accuracy"], early["total_latency_s"]) == (1., 8.)
    assert (late["n"], late["correctness_known"], late["accuracy"]) == (4, 3, 1/3)
    assert late["correctness_unknown"] == 1 and late["correctness_coverage"] == .75
    assert late["total_latency_s"] == 28.
    assert set(early["ids"]).isdisjoint(late["ids"])
    assert result["paired_summary"] == {
        "n": 6, "correctness_pairs": 5, "correctness_unknown_pairs": 1,
        "accuracy_delta": .2, "total_latency_delta_s": 12.}
    rescued = next(p for p in result["paired"] if p["id"] == "hard-rescue")
    assert rescued["correct_0"] is False and rescued["correct_1"] is True
    assert sum(p["correct_delta"] == 1 for p in result["paired"]) == 1
    assert [(h["budget"], h["verify_loops"], h["n"]) for h in result["histogram"]] == [
        (0, 1, 6), (1, 1, 2), (1, 2, 4)]


def test_trace_call_count_and_hand_ledger():
    result = experiment.run_example()
    # Hand ledger: every initial path A(1)+S(2)+V(1)=4 seconds/3 calls.
    # Four hard IDs at budget 1 add S(2)+V(1)=3 seconds/2 calls.
    for run in result["runs"]:
        extended = run["id"].startswith("hard-") and run["budget"] == 1
        steps = ["analyze", "solve", "verify"] + (["solve", "verify"] if extended else [])
        latencies = [1., 2., 1.] + ([2., 1.] if extended else [])
        chain, ledger = run["result"], run["ledger"]
        assert chain["total_calls"] == len(ledger) == (5 if extended else 3)
        assert chain["verify_loops"] == (2 if extended else 1)
        assert chain["latency_s"] == (7. if extended else 4.)
        assert [t["step"] for t in chain["traces"]] == steps
        assert [t["text"] for t in chain["traces"]] == [c["response"]["text"] for c in ledger]
        assert [t["latency_s"] for t in chain["traces"]] == latencies
        assert chain["cost_usd"] is None
        if extended:
            assert "fixed feedback" in ledger[3]["prompt"]
    assert sum(r["result"]["total_calls"] for r in result["runs"]) == 44
    assert sum(r["result"]["latency_s"] for r in result["runs"]) == 60.
    for case in experiment.TAPE:
        a, b = [r for r in result["runs"] if r["id"] == case.id]
        assert a["ledger"] == b["ledger"][:3]


def test_oracle_cannot_change_trace_or_stopping():
    base = experiment.run_example()
    changed = experiment.run_example(oracle={key: False for key in experiment.ORACLE})
    assert changed["runs"] == base["runs"]
    assert changed["histogram"] == base["histogram"]
    assert changed["tape_sha256"] == base["tape_sha256"]
    assert changed["oracle_sha256"] != base["oracle_sha256"]
    assert changed["observed"] != base["observed"]


def test_permutation_and_repeat_are_identical():
    assert experiment.run_example(tuple(reversed(experiment.TAPE))) == experiment.run_example()


def test_unknown_latency_and_oracle_never_drop_ids():
    cases = (replace(experiment.TAPE[0], latency=(None, 2., 1., 2., 1.)),) + experiment.TAPE[1:]
    result = experiment.run_example(cases, oracle={})
    assert len(result["rows"]) == 12 and len(result["paired"]) == 6
    assert all(r["accuracy"] is None for r in result["observed"])
    assert result["observed"][0]["total_latency_s"] is None
    assert result["observed"][0]["latency_known"] == 5
    assert result["paired_summary"]["total_latency_delta_s"] is None
    assert result["paired_summary"]["accuracy_delta"] is None
    json.dumps(result, allow_nan=False)


def test_duplicate_identity_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        experiment.run_example(experiment.TAPE + (experiment.TAPE[0],))
