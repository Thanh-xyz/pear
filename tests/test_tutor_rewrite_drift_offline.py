from copy import deepcopy
import json
import socket
from unittest.mock import patch

import pytest

from examples import tutor_rewrite_drift_offline as demo


@pytest.fixture
def payload():
    return demo.run_example()


def test_real_chain_and_locked_upstream(payload):
    assert len(payload["rows"]) == 24
    assert len(payload["pairs"]) == 6
    assert all(pair["upstream_equal"] for pair in payload["pairs"])
    for pair in payload["pairs"]:
        runs = [r for r in payload["runs"] if r["case_id"] == pair["case_id"]
                and r["config"] == pair["config"]]
        assert len(runs) == 4
        assert all(r["result"]["traces"][:3] == runs[0]["result"]["traces"][:3] for r in runs)
        assert all(r["ledger"][:3] == runs[0]["ledger"][:3] for r in runs)
        full = [r for r in runs if r["arm"] != "hint"]
        assert all(r["ledger"] == full[0]["ledger"] for r in full)


def test_oracle_not_verify_and_errors_not_wrong(payload):
    for row in payload["rows"]:
        assert row["verify_passed"] is True
        assert row["solved_text_correct"] is (row["case_id"] != "verify_false_positive")
        if row["arm"] == "preserve":
            assert row["final_text_correct"] is True
        elif row["arm"] == "drift":
            assert row["final_text_correct"] is False
            assert row["correctness_lost"] is (row["case_id"] != "verify_false_positive")
        else:
            assert row["final_text_correct"] is None
            assert row["correctness_lost"] is None
        if row["arm"] == "empty":
            assert row["tutor_error"] == "tutor_invalid_text"
            assert row["final_text"] is None
        if row["arm"] == "hint":
            assert row["tutor_error"] is None
            assert "Đáp án:" not in row["final_text"]


def test_accounting_and_pandas_null(payload):
    for run, row in zip(payload["runs"], payload["rows"]):
        accounts = run["accounting"]
        assert [accounts[k]["calls"] for k in ("pre_tutor", "tutor", "total")] == [3, 1, 4]
        assert row["total_calls"] == 4 and row["tutor_calls"] == 1
        for metric in demo.METRICS:
            if row["case_id"] == "unknown_usage":
                assert all(accounts[stage][metric] is None for stage in accounts)
            else:
                assert accounts["total"][metric] == pytest.approx(
                    accounts["pre_tutor"][metric] + accounts["tutor"][metric])
    table = demo.results_table(payload)
    assert table.shape[0] == 24
    assert table[table.arm == "empty"].final_text_correct.tolist() == [None] * 6
    assert table[table.case_id == "unknown_usage"].tutor_cost_usd.tolist() == [None] * 8


def test_fixture_integrity_and_strict_roundtrip(payload):
    assert payload["fixture_sha256"] == "ac665968f55b613bff17a717a897b4851575ff7eb300c2fb0886bbb65e2875d2"
    original = demo.fixed_fixture()
    snapshot = deepcopy(original)
    with patch.object(demo, "fixed_fixture", return_value=original):
        assert demo.run_example() == payload
    assert original == snapshot
    assert payload["fixture_sha256"] == demo.digest(snapshot)
    assert json.loads(demo.strict_json(payload)) == payload
    with pytest.raises(ValueError):
        demo.strict_json({"bad": float("nan")})


def test_default_client_and_network_blocked():
    actual = demo.run_chain
    calls = []

    def probe(*args, **kwargs):
        assert kwargs["client_factory"] is not None
        from src.chains.chain import _default_client_factory
        with pytest.raises(RuntimeError, match="forbids"):
            _default_client_factory("pro")
        with pytest.raises(RuntimeError, match="forbids"):
            socket.create_connection(("example.invalid", 443))
        with socket.socket() as connection:
            with pytest.raises(RuntimeError, match="forbids"):
                connection.connect(("127.0.0.1", 443))
        calls.append(True)
        return actual(*args, **kwargs)

    with patch.object(demo, "run_chain", side_effect=probe):
        demo.run_example()
    assert len(calls) == 24
