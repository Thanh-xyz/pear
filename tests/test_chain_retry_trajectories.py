"""Synthetic, offline tests only; no mathematical quality claims."""
from copy import deepcopy
import json
import random

import pandas as pd
import pytest

from eval.chain_retry_trajectories import main, summarize_chain_retry_trajectories as summarize


def trace(step, attempt=1, **changes):
    return dict(step=step, attempt=attempt, text="PRIVATE_OUTPUT", **changes)


def record(verdicts=(True,), **changes):
    traces = [trace("analyze")]
    for i, verdict in enumerate(verdicts, 1):
        traces += [trace("solve", i), trace("verify", i, parsed_json={"hop_le": verdict})]
    return dict(dict(id="001", split="val", config="C2", final_text="PRIVATE_OUTPUT",
                     traces=traces, total_calls=len(traces)), **changes)


@pytest.mark.parametrize("verdicts,terminal", [((True,), "pass_first"),
    ((False, True), "reject_then_pass"), ((False, False, False), "rejected_at_end"),
    (("false",), "unknown_verdict"), ((None,), "unknown_verdict"), ((1,), "unknown_verdict")])
def test_trajectories(verdicts, terminal):
    row = record(verdicts)
    before = deepcopy(row)
    result = summarize([row])
    item = result["trajectories"][0]
    assert item["terminal"] == terminal
    assert item["n_solve"] == item["n_verify"] == len(verdicts)
    assert item["retry_budget_exhausted"] is None
    assert sum(result["terminal_counts"].values()) == result["n_total"] == 1
    assert "PRIVATE_OUTPUT" not in json.dumps(result)
    assert row == before


@pytest.mark.parametrize("step", ["analyze", "solve", "verify", "tutor"])
def test_step_errors(step):
    row = record(config="C3")
    row["traces"].append(trace("tutor"))
    index = next(i for i, t in enumerate(row["traces"]) if t["step"] == step)
    row["traces"] = row["traces"][:index + 1]
    row["traces"][-1]["error"] = "PRIVATE_ERROR"
    row["total_calls"] = len(row["traces"])
    result = summarize([row])
    assert result["trajectories"][0]["terminal"] == "step_error"
    assert "PRIVATE_ERROR" not in json.dumps(result)


@pytest.mark.parametrize("config,step", [("C0", "solve_zero_shot"), ("C1", "solve_cot")])
def test_direct(config, step):
    row = record(config=config)
    row.update(traces=[trace(step)], total_calls=1)
    assert summarize([row])["trajectories"][0]["terminal"] == "no_verify"


def test_missing_coverage_and_record_error():
    rows = []
    for i, traces in enumerate((None, [], "bad")):
        row = record(id=str(i))
        row.update(traces=traces, total_calls=None)
        rows.append(row)
    row = record(id="mismatch")
    row["total_calls"] = 99
    rows.append(row)
    row = record(id="record_error", error="PRIVATE_ERROR", final_text=None)
    rows.append(row)
    result = summarize(rows)
    group = result["rows"][0]
    assert group["n_missing_trace"] == 3
    assert group["n_total_calls_unknown"] == 3
    assert group["n_total_calls_mismatch"] == 1
    assert result["terminal_counts"]["record_error"] == 1
    assert sum(group["terminal_counts"].values()) == 5


@pytest.mark.parametrize("mutation", ["reverse", "attempt", "duplicate", "null", "truncate", "continue"])
def test_bad_order_not_repaired(mutation):
    row = record()
    if mutation == "reverse":
        row["traces"].reverse()
    elif mutation == "attempt":
        row["traces"][1]["attempt"] = True
    elif mutation == "duplicate":
        row["traces"].append(deepcopy(row["traces"][-1]))
    elif mutation == "null":
        row["traces"][1] = None
    elif mutation == "truncate":
        row["traces"].pop()
    else:
        row["traces"] += [trace("solve", 2), trace("verify", 2, parsed_json={"hop_le": True})]
    assert summarize([row])["trajectories"][0]["terminal"] == "inconsistent_trace"


def test_c3_policy_markers_and_tutor():
    for value, marker, terminal in ((False, "verify_failed", "rejected_at_end"),
                                     (None, "verify_unknown", "unknown_verdict")):
        row = record((value,), config="C3")
        row["traces"][-1]["error"] = marker
        assert summarize([row])["trajectories"][0]["terminal"] == terminal
    row = record(config="C3")
    assert summarize([row])["trajectories"][0]["terminal"] == "inconsistent_trace"
    row["traces"].append(trace("tutor"))
    row["total_calls"] += 1
    assert summarize([row])["trajectories"][0]["terminal"] == "pass_first"


def test_permutation_identity_scope_and_no_final_grade_inference():
    rows = [record(), record(config="C2-mix"), record(split="test"),
            record(mode="hint"), record(mode="full"), record(id="002", correct=False)]
    before = deepcopy(rows)
    expected = summarize(rows)
    assert len(expected["rows"]) == 5
    assert len(pd.DataFrame(expected["trajectories"])) == 6
    for seed in range(6):
        random.Random(seed).shuffle(rows)
        assert summarize(rows) == expected
    assert sorted(r["id"] for r in rows) == sorted(r["id"] for r in before)
    with pytest.raises(ValueError, match="duplicate"):
        summarize([record(), record()])
    with pytest.raises(ValueError):
        summarize([record(correct=True, error="failed")])


@pytest.fixture
def producer_c3_record():
    """Actual offline producer outcomes plus the corresponding chain traces."""
    from scripts.run_chains import _run_one
    from src.chains.chain import run_chain

    def make(verify_response, config="C3"):
        class Client:
            def __init__(self):
                self.responses = iter([
                    {"text": '{"dang_bai":"sum","kien_thuc":["sum"],"ke_hoach":["add"]}'},
                    {"text": "PRIVATE_OUTPUT"}, verify_response,
                ])

            def generate(self, prompt):
                return next(self.responses)

        def options():
            client = Client()
            return dict(client_factory=lambda tier: client, max_verify_retries=0)

        row = dict(id="001", split="val", label=3, question="Synthetic", answer="42")
        produced = _run_one(row, config, grader=None, **options())
        assert produced["error"] == "step_error"
        assert produced["final_text"] is None and produced["correct"] is None
        # _run_one exports aggregate telemetry but not traces; attach the
        # matching run_chain traces without changing the producer's outcomes.
        produced["traces"] = run_chain(row["question"], config=config, **options()).to_dict()["traces"]
        return produced

    return make


@pytest.mark.parametrize("config", ["C3", "C3-mix"])
@pytest.mark.parametrize("text,terminal", [('{"hop_le":false}', "rejected_at_end"),
                                           ("bad", "unknown_verdict")])
def test_producer_aggregate_policy_error(producer_c3_record, config, text, terminal):
    row = producer_c3_record({"text": text}, config)
    result = summarize([row])
    assert result["trajectories"][0]["terminal"] == terminal
    assert result["trajectories"][0]["step_errors"] == []
    assert sum(result["terminal_counts"].values()) == 1
    for independent_error in ("grader_ValueError", "transport_timeout", "missing_answer"):
        independent = dict(row, error=independent_error)
        assert summarize([independent])["trajectories"][0]["terminal"] == "record_error"


def test_producer_transport_error_not_policy(producer_c3_record):
    row = producer_c3_record({"text": '{"hop_le":false}', "error": "verify_transport_TimeoutError"})
    item = summarize([row])["trajectories"][0]
    assert item["terminal"] == "step_error"
    assert item["verdict_sequence"] == ["unknown"]
    assert item["step_errors"] == [{"position": 2, "step": "verify"}]


def test_generic_record_error_without_policy_is_not_ignored():
    row = record(error="step_error", correct=None, final_text=None)
    assert summarize([row])["trajectories"][0]["terminal"] == "record_error"


def test_jsonl_cli_and_empty(tmp_path, capsys):
    assert summarize([])["n_total"] == 0
    path = tmp_path / "synthetic.jsonl"
    path.write_text(json.dumps(record()) + "\n")
    assert main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == summarize([record()])
    path.write_text('{"id":"x", "id":"y"}\n')
    with pytest.raises(ValueError, match="Invalid JSON"):
        main([str(path)])
