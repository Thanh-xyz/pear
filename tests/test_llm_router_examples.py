"""Synthetic-only provenance tests; no real snapshot or API access."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from eval.llm_router_examples import validate_examples
from src.routers.llm_router import build_difficulty_prompt


@pytest.fixture
def inputs():
    examples = [
        {"id": f"synthetic-{i}", "question": rf"Đề {i}: $\frac{{x}}{{2}}$\n", "difficulty": d, "reason": "synthetic"}
        for i, d in enumerate((1, 2, 3, 3, 4, 5))
    ]
    records = [{"id": e["id"], "question": e["question"], "split": "train"} for e in examples]
    metadata = {"snapshot_id": "synthetic-only", "sha256": sha256(json.dumps(records).encode()).hexdigest()}
    return records, examples, metadata


def audit(inputs):
    records, examples, snapshot = inputs
    return validate_examples(iter(records), iter(examples), snapshot=snapshot)


def codes(report):
    return {f["code"] for f in report["findings"]}


def test_pass_hashes_trace_and_no_mutation(inputs):
    before = deepcopy(inputs)
    report = audit(inputs)
    assert inputs == before
    assert report["status"] == "PASS"
    assert report["n_findings"] == 0
    assert report["n_unique_example_ids"] == 6
    assert report["snapshot"] == inputs[2]
    assert report["snapshot_digest_verified"] is False
    assert report["difficulty_distribution"] == {"easy": 2, "medium": 2, "hard": 2}
    for row, example in zip(report["examples"], inputs[1], strict=True):
        assert row["question_sha256"] == sha256(example["question"].encode("utf-8")).hexdigest()
        assert row["snapshot_question_sha256"] == row["question_sha256"]
        assert row["split"] == "train" and row["question_exact_match"] is True
    json.dumps(report, allow_nan=False)


def test_missing_id(inputs):
    inputs[0].pop()
    assert "missing_snapshot_id_match" in codes(audit(inputs))


def test_duplicate_snapshot_id_even_if_conflicting_split(inputs):
    inputs[0].append({**inputs[0][0], "split": "test"})
    assert "duplicate_snapshot_id" in codes(audit(inputs))


def test_duplicate_example_id(inputs):
    inputs[1][1]["id"] = inputs[1][0]["id"]
    assert "duplicate_example_id" in codes(audit(inputs))


@pytest.mark.parametrize("split", ["val", "test", "Train", "train ", None])
def test_train_only(inputs, split):
    inputs[0][0]["split"] = split
    assert "not_train" in codes(audit(inputs))


@pytest.mark.parametrize("suffix", [" ", "\n", "²", "\\"])
def test_no_question_normalization(inputs, suffix):
    inputs[0][0]["question"] += suffix
    report = audit(inputs)
    assert "question_mismatch" in codes(report)
    assert report["examples"][0]["question_sha256"] != report["examples"][0]["snapshot_question_sha256"]


def test_no_unicode_normalization(inputs):
    inputs[0][0]["question"] = "é"
    inputs[1][0]["question"] = "e\u0301"
    assert "question_mismatch" in codes(audit(inputs))


@pytest.mark.parametrize("difficulty", [True, False, 0, 6, -1, 3.0, "3", None])
def test_invalid_difficulty(inputs, difficulty):
    inputs[1][0]["difficulty"] = difficulty
    assert "invalid_difficulty" in codes(audit(inputs))


def test_unbalanced_valid_difficulties(inputs):
    inputs[1][0]["difficulty"] = 3
    assert "difficulty_distribution" in codes(audit(inputs))


@pytest.mark.parametrize("count", [0, 5, 7])
def test_exactly_six(inputs, count):
    inputs[1][:] = (inputs[1] + [deepcopy(inputs[1][0])])[:count]
    assert "example_count" in codes(audit(inputs))


@pytest.mark.parametrize("metadata", [None, {}, {"snapshot_id": "x"}, {"sha256": "a" * 64}, {"snapshot_id": " ", "sha256": "bad"}])
def test_missing_provenance_fails(inputs, metadata):
    report = validate_examples(inputs[0], inputs[1], snapshot=metadata)
    assert report["status"] == "FAIL"
    assert codes(report) & {"missing_snapshot_id", "missing_or_invalid_snapshot_sha256"}


def test_gold_is_ignored_and_never_rendered(inputs):
    before = audit(inputs)
    prompt = build_difficulty_prompt("query", examples=inputs[1])
    for item in inputs[0] + inputs[1]:
        item.update(gold="SECRET_ANSWER", answer="SECRET_ANSWER", solution="SECRET_ANSWER")
    inputs[2]["gold"] = "SECRET_ANSWER"
    assert audit(inputs) == before
    assert build_difficulty_prompt("query", examples=inputs[1]) == prompt
    assert "SECRET_ANSWER" not in prompt + json.dumps(audit(inputs))


@pytest.mark.parametrize("field,value,expected", [
    ("id", [], "invalid_example_id"),
    ("question", None, "invalid_example_question"),
])
def test_malformed_example_fields(inputs, field, value, expected):
    inputs[1][0][field] = value
    assert expected in codes(audit(inputs))


def test_malformed_records_and_examples_fail_closed(inputs):
    inputs[0].extend([None, {"id": []}])
    inputs[1][0] = None
    assert {"invalid_record", "invalid_record_id", "invalid_example"} <= codes(audit(inputs))
