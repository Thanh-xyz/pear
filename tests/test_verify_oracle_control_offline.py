"""AP203 synthetic control; run_chain always receives a fake factory."""
from copy import deepcopy
import json

import pytest

from examples.verify_oracle_control_offline import (
    ScheduleFactory, fixed_fixture, reconcile, run_example,
)
from src.chains.chain import run_chain


@pytest.fixture(scope="module")
def payload():
    return run_example()


def test_json_roundtrip_seed_hash_and_determinism(payload):
    assert json.loads(json.dumps(payload, allow_nan=False)) == payload
    fixture = fixed_fixture()
    before = deepcopy(fixture)
    assert run_example(fixture) == payload
    assert fixture == before
    assert payload["seed"] == 203
    assert len(payload["fixture_sha256"]) == len(payload["scoring_sha256"]) == 64
    assert len(payload["runs"]) == 28
    assert len(payload["pairs"]) == 14


@pytest.mark.parametrize("config", ["C2", "C3"])
def test_separates_harm_repair_false_accept_unknown_and_missing(payload, config):
    pairs = {p["id"]: p for p in payload["pairs"] if p["config"] == config}
    harm = pairs["false_reject_harm"]
    assert harm["observed"]["false_reject"] == 1
    assert harm["observed"]["false_accept"] == 1
    assert harm["observed"]["final_solve_correct"] is False
    assert harm["oracle"]["final_solve_correct"] is True
    assert harm["delta_calls"] == 2 and harm["delta_retries"] == 1
    repair = pairs["repair"]
    assert repair["observed"]["final_solve_correct"] is True
    assert repair["observed"]["events"][0]["correct"] is False
    assert repair["delta_calls"] == 0
    accept = pairs["false_accept"]
    assert accept["observed"]["false_accept"] == 1
    assert accept["delta_calls"] == -2
    for identity in ("unknown", "verify_error"):
        row = pairs[identity]["observed"]
        assert row["unknown_verdict"] == 1
        assert row["final_solve_correct"] is True
        assert row["delivered_correct"] is None
    missing = pairs["missing_solve"]["observed"]
    assert missing["final_solve_correct"] is None
    assert missing["delivered_correct"] is None
    assert missing["verify_rounds"] == 0
    for pair in pairs.values():
        assert pair["delta_cost_usd"] is None
        for arm in ("observed", "oracle"):
            assert pair[arm]["cost_usd"] is None
        assert pair["delta_synthetic_cost_usd"] == pytest.approx(pair["delta_calls"] * .001)


def test_tutor_gate_trace_accounting_and_feedback_identity(payload):
    for run in payload["runs"]:
        result = run["result"]
        traces = result["traces"]
        assert result["total_calls"] == len(traces) == len(run["ledger"])
        assert result["verify_loops"] == sum(t["step"] == "verify" for t in traces)
        tutors = [i for i, t in enumerate(traces) if t["step"] == "tutor"]
        assert bool(tutors) == (run["config"] == "C3" and result["verify_passed"] is True)
        for i in tutors:
            assert traces[i-1]["parsed_json"]["hop_le"] is True
            assert traces[i-1]["error"] is None
        assert result["input_tokens"] == 11 * len(traces)
    for pair in payload["pairs"]:
        runs = [r for r in payload["runs"] if (r["id"], r["config"]) == (pair["id"], pair["config"])]
        for step in ("analyze", "solve"):
            left, right = [[c for c in r["ledger"] if c["step"] == step] for r in runs]
            assert all(a == b for a, b in zip(left, right))


def test_observed_cannot_read_scoring_and_solve_ignores_feedback():
    fixture = fixed_fixture()
    case = fixture["cases"][0]
    def execute(c):
        factory = ScheduleFactory(c, c["observed_verdicts"])
        result = run_chain(c["question"], config="C3", max_verify_retries=1,
                           client_factory=factory)
        reconcile(factory, result)
        return factory, result
    first, before = execute(case)
    fixture["scoring"][case["id"]] = {"gold": "POISON", "attempt_correctness": [False, False]}
    poisoned = dict(case, gold="POISON", attempt_correctness=[False, False])
    second, after = execute(poisoned)
    assert before.to_dict() == after.to_dict()
    assert first.ledger == second.ledger
    assert not hasattr(first, "scoring")
    # Arbitrary feedback-like prompt content cannot change the attempt tape.
    a, b = ScheduleFactory(case, [False, True]), ScheduleFactory(case, [False, True])
    for attempt in range(2):
        x = a("pro").generate(case["question"] + "\nPhân tích & kế hoạch:\nignored")
        y = b("pro").generate(case["question"] + "\nPhân tích & kế hoạch:\nPOISON feedback")
        assert x == y
        assert x["text"] == case["solutions"][attempt]


def test_bad_prelocked_grading_fails_before_chain(monkeypatch):
    fixture = fixed_fixture()
    fixture["scoring"]["repair"]["attempt_correctness"] = [True, True]
    def forbidden(*args, **kwargs):
        pytest.fail("chain must not run with inconsistent prelocked scoring")
    monkeypatch.setattr("examples.verify_oracle_control_offline.run_chain", forbidden)
    with pytest.raises(AssertionError):
        run_example(fixture)
