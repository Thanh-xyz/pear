"""AP219: lost suffix facts, not accuracy of PhoBERT or its true tokenizer."""
import hashlib
import sys

import pytest

from examples.phobert_truncation_offline import question_cases, run_truncation
from src.routers.phobert import PhoBERTRouter


@pytest.fixture(scope="module")
def result():
    before = {name: sys.modules.get(name) for name in ("torch", "transformers", "onnxruntime")}
    value = run_truncation()
    assert all(sys.modules.get(name) is module for name, module in before.items())
    return value


@pytest.mark.parametrize("backend", ["pytorch", "onnx"])
@pytest.mark.parametrize("position,index", [("before", 5), ("boundary", 6), ("after", 7)])
def test_fact_boundary_and_window_recovery(result, backend, position, index):
    details = result["details"]
    pair = details[(details.backend == backend) & (details.position == position)]
    for limit in (8, 10):
        a, b = pair[pair.max_length == limit].to_dict(orient="records")
        assert a["question"].split()[:index - 1] == b["question"].split()[:index - 1]
        assert a["question"].split()[index - 1] == "2"
        assert b["question"].split()[index - 1] == "9"
        assert a["question_sha256"] != b["question_sha256"]
        visible = index <= limit - 2
        assert a["fact_retained"] == b["fact_retained"] == visible
        assert (a["model_input"] == b["model_input"]) == (not visible)
        assert [a["routing_tier"], b["routing_tier"]] == ([0, 1] if visible else [2, 2])
        for row in (a, b):
            assert row["original_tokens"] == len(row["question"].split()) + 2 == 10
            assert row["retained_tokens"] == limit
            assert row["dropped_tokens"] == 10 - limit
            assert row["model_input"]["input_ids"][0] == 1
            assert row["model_input"]["input_ids"][-1] == 2
            assert row["question_sha256"] == hashlib.sha256(row["question"].encode()).hexdigest()


def test_loader_traces_and_unchanged_questions(result):
    assert len(result["details"]) == 24
    originals = {case["question_id"]: case["question"] for case in question_cases()}
    for trace in result["traces"]:
        assert trace["loads"] == (["tokenizer", "model"] if trace["backend"] == "pytorch"
                                   else ["tokenizer", "session"])
        assert [len(call["batch"]) for call in trace["token_calls"]] == [4, 2]
        assert [text for call in trace["token_calls"] for text in call["batch"]] == list(originals.values())
        assert all(call["max_length"] == trace["max_length"] for call in trace["token_calls"])
        assert all(call["return_tensors"] == ("pt" if trace["backend"] == "pytorch" else "np")
                   for call in trace["token_calls"])
        assert len(trace["feeds"]) == 6
    assert PhoBERTRouter().max_length == 256
    assert result["real_accuracy"] is result["real_latency_ms"] is None


def test_backend_parity(result):
    rows = result["details"]
    columns = ["question_id", "max_length", "model_input", "routing_tier"]
    assert rows[rows.backend == "pytorch"][columns].to_dict("records") == (
        rows[rows.backend == "onnx"][columns].to_dict("records"))
