"""AP323: multi-round handoff plus negative controls for the prompt oracle."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from examples.verify_feedback_handoff_offline import reconcile, run_example


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP323 forbids default clients and network")

    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def test_all_config_transitions_and_exact_handoff():
    payload = run_example()
    assert payload["invocations"] == 8 and payload["calls"] == 56
    assert {tuple(r["pair"]) for r in payload["runs"]} == {
        ("C2", "C2"), ("C2", "C2-mix"), ("C2-mix", "C2"), ("C2-mix", "C2-mix")}
    for run in payload["runs"]:
        calls, case = run["calls"], run["case"]
        assert case["feedback"][0] in calls[3]["prompt"]
        assert case["feedback"][1] in calls[5]["prompt"]
        assert case["feedback"][0] not in calls[5]["prompt"]
        # Acceptance is scripted despite a final answer of 3 to 2+3: no scoring claim.
        assert run["result"]["verify_passed"] is True
        assert run["result"]["cost_usd"] is None


@pytest.mark.parametrize("damage", ["stale", "accumulate", "missing", "cross_question",
                                     "wrong_tier", "stale_solution", "rendered_braces"])
def test_oracle_rejects_corrupted_transport_records(damage):
    run = deepcopy(run_example()["runs"][3])
    calls, case = run["calls"], run["case"]
    first, second = case["feedback"]
    if damage == "stale":
        calls[5]["prompt"] = calls[5]["prompt"].replace(second, first)
    elif damage == "accumulate":
        calls[5]["prompt"] += first
    elif damage == "missing":
        calls[5]["prompt"] = calls[5]["prompt"].replace(second, "")
    elif damage == "cross_question":
        calls[1]["prompt"] += "AP323_A_ERROR_1"
    elif damage == "wrong_tier":
        calls[3]["tier"] = "flash"
    elif damage == "stale_solution":
        calls[6]["prompt"] = calls[6]["prompt"].replace(case["solutions"][2], case["solutions"][0])
    else:
        calls[5]["prompt"] = calls[5]["prompt"].replace("{question}", case["question"])
    data = run["result"]
    data["traces"] = [SimpleNamespace(**t) for t in data["traces"]]
    with pytest.raises(AssertionError):
        reconcile(case, run["config"], calls, SimpleNamespace(**data), "AP323_A")
