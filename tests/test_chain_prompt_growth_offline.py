"""AP344: real rendered-input accounting, not a tokenizer or model benchmark."""
from copy import deepcopy
import json

import pytest

from examples.chain_prompt_growth_offline import (
    TELEMETRY, expected_payloads, partition_prompt, run_example, run_scenario, sha256, size,
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP344 forbids network and default model clients")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.socket.connect_ex", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def test_schedules_capture_every_prompt_and_reconcile():
    payload = run_example()
    assert payload["calls"] == 30
    assert [r["result"]["total_calls"] for r in payload["runs"]] == [4, 6, 10, 10]
    for run in payload["runs"]:
        case = run["case"]
        for row in run["ledger"]:
            assert row["prompt_sha256"] == sha256(row["prompt"])
            assert size(row["prompt"]) == {m: row[m] for m in run["totals"]}
            assert row["utf8_bytes"] > row["unicode_characters"]
            assert case["question"] in row["prompt"]
            for metric in run["totals"]:
                assert sum(p[metric] for p in row["components"].values()) == row[metric]
            for i, feedback in enumerate(case["feedback"], start=2):
                assert (feedback in row["prompt"]) == (row["step"] == "solve" and row["attempt"] == i)
            if row["step"] == "solve":
                assert json.dumps(case["analysis"], ensure_ascii=False) in row["prompt"]
            if row["step"] in ("verify", "tutor"):
                i = row["attempt"] - 1 if row["step"] == "verify" else -1
                assert case["solutions"][i] in row["prompt"]


def test_same_calls_different_input_not_token_estimate():
    payload = run_example()
    short, long = payload["runs"][-2:]
    comparison = payload["comparison"]
    assert comparison["calls_each"] == 10
    for metric in short["totals"]:
        assert long["totals"][metric] > short["totals"][metric]
    for run in payload["runs"]:
        for key, value in TELEMETRY.items():
            assert run["result"][key] == pytest.approx(value * run["result"]["total_calls"])
        assert run["measured_real_tokens"] is None
        assert run["measured_real_cost_usd"] is None
        assert all(r["telemetry_origin"] == "synthetic_client_fixture" for r in run["ledger"])
    assert short["result"]["input_tokens"] == long["result"]["input_tokens"] == 110
    assert short["result"]["cost_usd"] == long["result"]["cost_usd"]


def test_missing_telemetry_remains_unknown():
    run = run_scenario("unknown", 1, 1, with_telemetry=False)
    assert all(run["result"][key] is None for key in TELEMETRY)
    assert all(row["telemetry_origin"] == "unknown" for row in run["ledger"])


def test_ledger_reproducible():
    assert run_example() == run_example()


@pytest.mark.parametrize("damage", ["missing", "stale", "duplicate", "overlap"])
def test_partition_rejects_bad_payloads(damage):
    run = run_example()["runs"][2]
    row = deepcopy(run["ledger"][5])  # Solve attempt 3
    prompt = row["prompt"]
    parts = expected_payloads(run["case"], row["step"], row["attempt"])
    if damage == "missing":
        prompt = prompt.replace(parts["question"], "")
    elif damage == "stale":
        prompt = prompt.replace(parts["feedback"], run["case"]["feedback"][0])
    elif damage == "duplicate":
        prompt += parts["feedback"]
    else:
        parts["solution"] = parts["question"][1:-1]
    with pytest.raises(AssertionError):
        partition_prompt(prompt, parts)
