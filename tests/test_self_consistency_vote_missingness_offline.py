"""Hand-computed synthetic witnesses; forbid network and external data reads."""
import builtins
import io
import json
import socket

import pandas as pd
import pytest

from examples.self_consistency_vote_missingness_offline import fixed_fixture, run_example, tier_table
from src.routers.cascade import _answer, majority_consensus


@pytest.fixture
def output(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network or dataset IO forbidden in offline example")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(io, "open", forbidden)
    for name in ("read_csv", "read_json", "read_parquet", "read_pickle", "read_sql"):
        monkeypatch.setattr(pd, name, forbidden)
    return run_example()


def local_rows(output):
    return {r["id"]: r for r in output["rows"] if r["tier"] == "local"}


def test_selective_missingness_manual(output):
    good, bad = output["selection"]
    assert [s["missing_votes"] for s in (good, bad)] == [1, 1]
    assert [s["observed_correct_votes"] for s in (good, bad)] == [2, 1]
    assert [s["observed_denominator"] for s in (good, bad)] == [2, 2]
    assert good["observed_vote_accuracy"] == 1
    assert bad["observed_vote_accuracy"] == .5
    assert good["selection_bias"] == pytest.approx(1 / 3)
    assert bad["selection_bias"] == pytest.approx(-1 / 6)
    assert good["local_accepted"] is True and bad["local_accepted"] is False
    assert good["final_correct"] is bad["final_correct"] is True
    fixture = fixed_fixture()
    for case in fixture["cases"][:2]:
        assert all(v is None or v == latent for v, latent in zip(case["local"], fixture["latent_votes"]))


def test_single_vote_does_not_lower_threshold(output):
    row = local_rows(output)["singleton"]
    assert row["requested_calls"] == row["observed_calls"] == 3
    assert row["extractable_votes"] == row["matching_votes"] == 1
    assert row["agreement_denominator"] == 1 and row["agreement_fraction"] == 1
    assert row["extraction_coverage"] == row["matching_requested_fraction"] == 1 / 3
    assert row["accepted"] is False and row["escalated"] is True
    assert majority_consensus(["42", "", None], min_votes=2) is None
    run = next(r["result"] for r in output["runs"] if r["id"] == "singleton")
    assert run["final_tier"] == "flash" and run["calls_count"] == 6
    assert run["latency_s"] == 9 and run["cost_usd"] is None


def test_zero_unknown_and_raw_text_fallback(output):
    local = local_rows(output)
    zero = local["unextractable"]
    assert zero["extractable_votes"] == zero["matching_votes"] == 0
    assert zero["agreement_fraction"] is zero["observed_vote_accuracy"] is None
    assert zero["winner_correct"] is zero["final_correct"] is None
    run = next(r["result"] for r in output["runs"] if r["id"] == "unextractable")
    assert run["calls_count"] == 9 and run["latency_s"] == 21
    assert run["final_tier"] == "pro" and run["answer"] is None
    assert local["unknown_gold"]["accepted"] is True
    for field in ("correct_votes", "winner_correct", "final_correct", "observed_vote_accuracy"):
        assert local["unknown_gold"][field] is None
    assert _answer({}) is None
    assert _answer("no numeric result available") is not None
    assert local["prose_fallback"]["extractable_votes"] == 1


def test_table_reconciliation_and_reproducibility(output):
    table = tier_table(output)
    assert isinstance(table, pd.DataFrame)
    assert table.to_dict("records") == output["rows"]
    for row in output["rows"]:
        assert row["accepted"] == (row["matching_votes"] >= 2)
        assert row["cumulative_cost_usd"] is None
    terminal = table[(table.id == "unextractable") & (table.tier == "pro")].iloc[0]
    assert terminal.pro_fallback is True and terminal.accepted is terminal.escalated is False
    assert output == run_example()
    fixture = fixed_fixture()
    fixture["cases"][0]["local"][0] = "changed"
    assert fixed_fixture() == output["fixture"]
    json.dumps(output, allow_nan=False)
