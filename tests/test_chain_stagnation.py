"""Synthetic offline contract and metamorphic checks for AP230."""
from copy import deepcopy
import hashlib
import json
import random
import socket

import pytest

from eval.chain_stagnation import main, summarize_chain_stagnation as summarize
from examples.chain_stagnation_offline import run_example, synthetic_records


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network forbidden in offline AP230 tests")
    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def record(texts=("A", "A"), **changes):
    row = synthetic_records()[1]
    row["traces"] = row["traces"][:1]
    for attempt, text in enumerate(texts, 1):
        row["traces"] += [dict(step="solve", attempt=attempt, text=text),
                          dict(step="verify", attempt=attempt,
                               parsed_json={"hop_le": attempt == len(texts)})]
    row.update(total_calls=len(row["traces"]), verify_loops=len(texts))
    row.update(changes)
    return row


@pytest.mark.parametrize("texts,kinds", [(("A", "A"), ["consecutive_repeat"]),
    (("A", "B", "A"), ["return_to_earlier"]), (("A", "B", "C"), []),
    (("A", "A", "A"), ["consecutive_repeat"] * 2),
    (("A", "B", "A", "A"), ["return_to_earlier", "consecutive_repeat"]),
    ((None, "", "  "), []), (("A", " A", "A"), ["return_to_earlier"]),
    (("é", "e\u0301"), [])])
def test_frozen_patterns(texts, kinds):
    row = record(texts)
    before = deepcopy(row)
    result = summarize([row])
    trace = result["trajectories"][0]
    assert [f["kind"] for f in trace["findings"]] == kinds
    assert result["rows"][0]["n_findings"] == len(kinds)
    assert result["rows"][0]["n_records_with_findings"] == bool(kinds)
    assert row == before
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_positions_hash_privacy_and_no_correctness_inference():
    row = record(("PRIVATE_SOLVE",) * 3, correct=False)
    row["traces"].append(dict(step="tutor", attempt=1, text="PRIVATE_TUTOR"))
    row.update(config="C3", total_calls=8)
    report = summarize([row])
    item = report["trajectories"][0]
    assert item["complete_observation"]
    assert [(f["previous_position"], f["position"], f["attempt"])
            for f in item["findings"]] == [(1, 3, 2), (3, 5, 3)]
    assert item["findings"][0]["text_sha256"] == hashlib.sha256(b"PRIVATE_SOLVE").hexdigest()
    assert "PRIVATE" not in json.dumps(report)
    row["correct"] = True
    assert summarize([row]) == report


@pytest.mark.parametrize("bad", [None, "", " \n", 3, False, {}, []])
def test_missing_text_not_repetition(bad):
    report = summarize([record((bad, bad))])
    item = report["trajectories"][0]
    assert item["n_observed_solve"] == 0
    assert not item["sufficient_observation"]
    assert not item["findings"]


def test_partial_observation_and_slot_adjacency():
    item = summarize([record(("A", None, "A"))])["trajectories"][0]
    assert item["sufficient_observation"] and not item["complete_observation"]
    assert item["n_unobserved_solve"] == 1
    assert item["findings"][0]["kind"] == "return_to_earlier"
    row = record()
    row["traces"][-2]["error"] = "PRIVATE_ERROR"
    row["traces"].pop()  # Real failed Solve terminates before Verify.
    row.update(total_calls=4, verify_loops=1, error="step_error", final_text=None)
    item = summarize([row])["trajectories"][0]
    assert item["n_observed_solve"] == 1 and not item["findings"]


@pytest.mark.parametrize("traces", [None, [], "bad", [None]])
def test_missing_or_malformed_trace(traces):
    item = summarize([record(traces=traces)])["trajectories"][0]
    assert not item["sufficient_observation"] and not item["findings"]


def test_malformed_order_not_compared():
    row = record()
    row["traces"][3]["attempt"] = True
    item = summarize([row])["trajectories"][0]
    assert not item["structurally_comparable"] and not item["findings"]


@pytest.mark.parametrize("total", [None, 99])
def test_call_coverage(total):
    item = summarize([record(total_calls=total)])["trajectories"][0]
    assert item["sufficient_observation"] and not item["complete_observation"]
    assert len(item["findings"]) == 1


def test_identity_isolation_permutation_and_validation():
    rows = [record(("A",), id="one"), record(("A",), id="two"),
            record(("A",), config="C2-mix"), record(("A",), mode="hint"),
            record(("A",), mode="full"), record(("A",), split="test")]
    before = deepcopy(rows)
    expected = summarize(rows)
    assert len(expected["rows"]) == 5
    assert all(not r["findings"] for r in expected["trajectories"])
    for seed in range(5):
        shuffled = deepcopy(rows)
        random.Random(seed).shuffle(shuffled)
        assert summarize(shuffled) == expected
    assert rows == before
    with pytest.raises(ValueError, match="duplicate"):
        summarize([record(), record()])
    with pytest.raises(ValueError):
        summarize([record(correct=True, error="failed")])


@pytest.mark.parametrize("config,step", [("C0", "solve_zero_shot"), ("C1", "solve_cot")])
def test_direct_not_retry_observation(config, step):
    row = record(config=config, traces=[dict(step=step, attempt=1, text="A")],
                 total_calls=1, verify_loops=0)
    item = summarize([row])["trajectories"][0]
    assert not item["sufficient_observation"] and not item["findings"]


def test_example_and_cli_strict_json(tmp_path, capsys):
    result = run_example()
    assert result["n_records"] == 4
    group = result["rows"][0]
    assert (group["n_sufficient_observation"], group["n_complete_observation"],
            group["n_findings"], group["n_consecutive_repeat"],
            group["n_return_to_earlier"]) == (3, 3, 2, 1, 1)
    path = tmp_path / "fixture.jsonl"
    path.write_text("\n".join(json.dumps(r, allow_nan=False) for r in synthetic_records()))
    assert main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == result
    for invalid in ('{"id":"x","id":"y"}', '{"cost_usd":NaN}'):
        path.write_text(invalid)
        with pytest.raises(ValueError, match="Invalid JSON"):
            main([str(path)])
    assert summarize([])["rows"] == []
