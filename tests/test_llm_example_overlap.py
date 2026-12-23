"""Synthetic-only AP218 overlap contract tests; no dataset or API access."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from eval.llm_example_overlap import validate_example_overlap


@pytest.fixture
def inputs():
    examples = [
        {"id": f"00{i}", "question": f"Synthetic {i}: $x+1$", "difficulty": d}
        for i, d in enumerate((1, 2, 3, 3, 4, 5))
    ]
    records = [dict(e, split="train", group_id=f"g{i}") for i, e in enumerate(examples)]
    evaluation = [{"id": "010", "question": "Unseen question", "group_id": "other"}]
    snapshot = {"snapshot_id": "synthetic", "sha256": "a" * 64}
    return records, examples, evaluation, snapshot


def audit(inputs):
    records, examples, evaluation, snapshot = inputs
    return validate_example_overlap(iter(records), iter(examples), iter(evaluation), snapshot=snapshot)


def codes(report):
    return {f["code"] for f in report["findings"]}


def test_pass_pure_serializable_and_unverified(inputs):
    before = deepcopy(inputs)
    report = audit(inputs)
    assert report["status"] == "PASS" and report["overlap_checked"]
    assert report["snapshot_digest_verified"] is False
    assert report["provenance"]["snapshot_digest_verified"] is False
    assert inputs == before
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("field,code", [("id", "id_overlap"), ("question", "question_overlap"), ("group_id", "group_overlap")])
def test_distinct_overlap_kinds(inputs, field, code):
    inputs[2][0][field] = inputs[0][0][field]
    report = audit(inputs)
    assert report["status"] == "FAIL"
    assert codes(report) == {code}
    finding = report["findings"][0]
    assert finding["example_id"] == "000"
    assert finding["evaluation_id"] == inputs[2][0]["id"]
    assert finding["example_question_sha256"] == sha256(inputs[0][0]["question"].encode()).hexdigest()
    assert finding["evaluation_question_sha256"] == sha256(inputs[2][0]["question"].encode()).hexdigest()


def test_all_kinds_and_multiple_pairs_count_findings(inputs):
    inputs[2][:] = [dict(inputs[0][0]), dict(inputs[0][0], id="new")]
    report = audit(inputs)
    assert report["n_evaluation_records"] == 2
    assert report["n_findings"] == 5


@pytest.mark.parametrize("missing", [None, "", "  "])
def test_missing_groups_never_form_a_group(inputs, missing):
    for row in inputs[0] + inputs[2]:
        row["group_id"] = missing
    assert audit(inputs)["status"] == "PASS"
    assert audit(inputs)["group_coverage"] == {"n_examples_with_group": 0, "n_evaluation_with_group": 0}
    for row in inputs[0] + inputs[2]:
        row.pop("group_id")
    assert audit(inputs)["status"] == "PASS"


@pytest.mark.parametrize("bad_id", [None, 10, True, [], "", " ", "010 ", " 010"])
def test_ambiguous_evaluation_ids_rejected(inputs, bad_id):
    inputs[2][0]["id"] = bad_id
    report = audit(inputs)
    assert "invalid_evaluation_id" in codes(report)
    assert report["status"] == "FAIL" and not report["overlap_checked"]


def test_duplicate_eval_even_with_different_question(inputs):
    inputs[2].append(dict(inputs[2][0], question="Another question"))
    assert "duplicate_evaluation_id" in codes(audit(inputs))


def test_leading_zero_ids_are_distinct(inputs):
    inputs[2][0]["id"] = "0"
    assert audit(inputs)["status"] == "PASS"
    inputs[2][0]["id"] = "000"
    assert codes(audit(inputs)) == {"id_overlap"}


@pytest.mark.parametrize("question", [None, "", [], 1])
def test_bad_evaluation_question(inputs, question):
    inputs[2][0]["question"] = question
    assert "invalid_evaluation_question" in codes(audit(inputs))


def test_nonmapping_evaluation(inputs):
    inputs[2].append(None)
    assert "invalid_evaluation_record" in codes(audit(inputs))


@pytest.mark.parametrize("side", [0, 2])
@pytest.mark.parametrize("group", [[], 1, False, " g0 "])
def test_invalid_groups_fail_closed(inputs, side, group):
    inputs[side][0]["group_id"] = group
    assert "invalid_group_id" in codes(audit(inputs))


def test_group_comes_from_snapshot_not_example(inputs):
    inputs[1][0]["group_id"] = "forged"
    inputs[2][0]["group_id"] = "g0"
    assert codes(audit(inputs)) == {"group_overlap"}


@pytest.mark.parametrize("suffix", [" ", "\n", "²", "\\"])
def test_no_text_normalization(inputs, suffix):
    inputs[2][0]["question"] = inputs[0][0]["question"] + suffix
    assert audit(inputs)["status"] == "PASS"


def test_no_unicode_or_math_normalization(inputs):
    inputs[0][0]["question"] = inputs[1][0]["question"] = "é $x+x$"
    inputs[2][0]["question"] = "e\u0301 $2x$"
    assert audit(inputs)["status"] == "PASS"


@pytest.mark.parametrize("failure", ["split", "duplicate", "hash", "count", "mismatch"])
def test_ap054_required_before_overlap(inputs, failure):
    if failure == "split":
        inputs[0][0]["split"] = "val"
    elif failure == "duplicate":
        inputs[0].append(dict(inputs[0][0]))
    elif failure == "hash":
        inputs[3]["sha256"] = "bad"
    elif failure == "count":
        inputs[1].pop()
    else:
        inputs[1][0]["question"] = "Changed"
    inputs[2][0]["id"] = "000"
    report = audit(inputs)
    assert report["provenance"]["status"] == "FAIL"
    assert not report["overlap_checked"]
    assert codes(report) == {"example_provenance_failed"}


def test_gold_ignored_and_not_output(inputs):
    before = audit(inputs)
    for rows in inputs[:3]:
        for row in rows:
            row.update(gold="SECRET_GOLD", answer="SECRET_GOLD", solution="SECRET_GOLD")
    inputs[3]["gold"] = "SECRET_GOLD"
    assert audit(inputs) == before
    assert "SECRET_GOLD" not in json.dumps(audit(inputs))


def test_empty_scope_explicitly_counted(inputs):
    inputs[2].clear()
    report = audit(inputs)
    assert report["status"] == "PASS"
    assert report["n_evaluation_records"] == 0
