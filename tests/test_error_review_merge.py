"""Synthetic evidence comparison only; no real labels, model calls or humans."""
import copy
import json
import socket

import pandas as pd
import pytest

import eval.error_review_merge as merge
from eval.error_review import build_review_packet
from examples.error_review_merge_offline import run_example


@pytest.fixture
def evidence():
    reference = build_review_packet([
        {"id": f"{i:04}", "question": r"Tiếng Việt $X^2 + x + \alpha ≠ 0$",
         "source": "NA", "predicted_tier": 0 if i < 3 else 2,
         "label": 2 if i < 3 else 0} for i in range(1, 5)
    ])
    submissions = []
    for sid, reviewer in [("B", "fixture-B"), ("A", "fixture-A")]:
        edited = copy.deepcopy(reference)
        cases = {case["id"]: case for case in edited["cases"]}
        cases["0002"].update(review_status="reviewed", reviewer=reviewer,
                             comment=r"Giữ $X^2 + x ≠ 0$ — identical")
        cases["0003"].update(review_status="reviewed", reviewer=reviewer, comment=f"comment {sid}")
        if sid == "A":
            cases["0004"]["comment"] = "reviewed approved human: draft only!"
        else:
            cases["0004"].update(review_status="reviewed", reviewer=reviewer, comment="fixture")
        submissions.append((sid, edited))
    return reference, submissions


def test_counts_retention_conflicts_and_no_mutation(evidence):
    reference, submissions = evidence
    before = copy.deepcopy(evidence)
    result = merge.merge_reviews(reference, submissions)
    assert evidence == before
    assert result["packet_hash"] == reference["packet_hash"]
    expected = {"n_selected": 4, "n_submissions": 2, "n_rows": 8, "n_reviews": 5,
                "n_not_reviewed_rows": 3, "n_missing_reviewer_rows": 3,
                "n_cases_with_review": 3, "n_cases_without_review": 1,
                "n_cases_requiring_reconciliation": 1}
    for key, value in expected.items():
        assert result[key] == value
    long = result["reviews"]
    assert list(long.columns) == merge.LONG_COLUMNS
    assert list(zip(long["id"], long["submission_id"])) == [
        (f"{i:04}", sid) for i in range(1, 5) for sid in ("A", "B")]
    assert len(long.loc[long["id"].eq("0002")]) == 2
    assert long.loc[long["id"].eq("0002"), "comment"].nunique() == 1
    assert long.loc[long["id"].eq("0001"), "reviewer"].tolist() == ["", ""]
    hashes = {case["id"]: case["source_hash"] for case in reference["cases"]}
    assert all(row.source_hash == hashes[row.id] for row in long.itertuples())
    cases = result["by_case"].set_index("id")
    assert cases["n_reviews"].tolist() == [0, 2, 2, 1]
    assert cases["n_distinct_review_contents"].tolist() == [0, 1, 2, 1]
    assert cases["needs_reconciliation"].tolist() == [False, False, True, False]
    assert result["conflicts"].to_dict("records") == [{
        "id": "0003", "source_hash": hashes["0003"], "n_reviews": 2,
        "n_distinct_review_contents": 2, "submission_ids": ("A", "B"),
        "reason": "different_review_comments"}]
    assert not {"gold", "winner", "human_reviewed", "applied_label"}.intersection(result)
    # Outputs do not alias caller packets either.
    long.loc[0, "comment"] = "output-only edit"
    assert evidence == before


def test_order_invariance_and_generator(evidence):
    reference, submissions = evidence
    first = merge.merge_reviews(reference, submissions)
    second = merge.merge_reviews(reference, iter(reversed(submissions)))
    for key, value in first.items():
        if isinstance(value, pd.DataFrame):
            pd.testing.assert_frame_equal(value, second[key])
        else:
            assert value == second[key]


def test_same_reviewer_is_not_deduplicated(evidence):
    reference, submissions = evidence
    for _, edited in submissions:
        for case in edited["cases"]:
            if case["review_status"] == "reviewed":
                case["reviewer"] = "same-unverified-identity"
    result = merge.merge_reviews(reference, submissions)
    assert result["n_reviews"] == 5
    assert result["n_cases_requiring_reconciliation"] == 1


@pytest.mark.parametrize("field,value", [
    ("id", "0999"), ("source_hash", "0" * 64), ("question", "changed"),
    ("source_payload", {}), ("label", "1"), ("source", "changed"),
    ("review_status", "approved"), ("reviewer", None),
])
def test_tampering_rejected(evidence, field, value):
    reference, submissions = evidence
    submissions[-1][1]["cases"][0][field] = value
    before = copy.deepcopy(evidence)
    with pytest.raises(ValueError):
        merge.merge_reviews(reference, submissions)
    assert evidence == before


@pytest.mark.parametrize("change", ["different_packet", "resealed_source", "dropped_case", "metadata"])
def test_reference_binding(evidence, change):
    reference, submissions = evidence
    if change in ("different_packet", "resealed_source"):
        rows = [copy.deepcopy(case["source_payload"]) for case in reference["cases"]]
        if change == "resealed_source":
            rows[0]["question"] = "Different but internally valid evidence"
        # Reconstruct sampler inputs in its existing numeric-label convention;
        # the returned packet itself stores gold as strings.
        for row in rows:
            row["label"] = int(row["label"])
        edited = build_review_packet(rows, seed=43 if change == "different_packet" else 42)
    else:
        edited = copy.deepcopy(reference)
        if change == "dropped_case":
            edited["cases"].pop()
        else:
            edited["metadata"]["n_input"] += 1
    with pytest.raises(ValueError):
        merge.merge_reviews(reference, [submissions[0], ("other", edited)])


def test_every_submission_uses_reference_validator(evidence, monkeypatch):
    reference, submissions = evidence
    original = merge.validate_reviews
    calls = []

    def spy(ref, edited):
        assert ref is reference
        calls.append(edited)
        return original(ref, edited)

    monkeypatch.setattr(merge, "validate_reviews", spy)
    merge.merge_reviews(reference, submissions)
    assert len(calls) == 2
    assert all(actual is expected[1] for actual, expected in zip(calls, submissions))


def test_validator_failure_stops_aggregation(evidence, monkeypatch):
    reference, submissions = evidence

    def reject(ref, edited):
        raise ValueError("validator stopped merge")

    def no_dataframe(*args, **kwargs):
        raise AssertionError("aggregation must not run")

    monkeypatch.setattr(merge, "validate_reviews", reject)
    monkeypatch.setattr(merge.pd, "DataFrame", no_dataframe)
    with pytest.raises(ValueError, match="validator stopped merge"):
        merge.merge_reviews(reference, submissions)


@pytest.mark.parametrize("sid", ["", " ", None, 123, True])
def test_bad_submission_id(evidence, sid):
    reference, _ = evidence
    with pytest.raises(ValueError, match="Submission IDs"):
        merge.merge_reviews(reference, [(sid, reference)])


def test_duplicate_submission_id_rejected_even_if_identical(evidence):
    reference, submissions = evidence
    with pytest.raises(ValueError, match="Duplicate submission ID"):
        merge.merge_reviews(reference, [submissions[0], submissions[0]])


@pytest.mark.parametrize("bad", [{"A": {}}, "file.jsonl", ["A"], [("A",)], [("A", {}, 1)]])
def test_bad_submission_container(evidence, bad):
    reference, _ = evidence
    with pytest.raises(ValueError):
        merge.merge_reviews(reference, bad)


@pytest.mark.parametrize("missing", ["reviewer", "comment"])
def test_reviewed_missing_required_content_rejected(evidence, missing):
    reference, submissions = evidence
    reviewed = next(case for case in submissions[0][1]["cases"] if case["review_status"] == "reviewed")
    reviewed[missing] = "  "
    with pytest.raises(ValueError, match="require reviewer and comment"):
        merge.merge_reviews(reference, submissions)


def test_whitespace_is_literal_and_not_a_math_verdict(evidence):
    reference, submissions = evidence
    cases = {case["id"]: case for case in submissions[0][1]["cases"]}
    cases["0002"]["comment"] += " "
    result = merge.merge_reviews(reference, submissions)
    assert result["conflicts"]["id"].tolist() == ["0002", "0003"]
    assert set(result["conflicts"]["reason"]) == {"different_review_comments"}


@pytest.mark.parametrize("empty_packet", [True, False])
@pytest.mark.parametrize("with_submission", [True, False])
def test_empty_inputs_have_stable_schema(evidence, empty_packet, with_submission):
    reference = build_review_packet([]) if empty_packet else evidence[0]
    result = merge.merge_reviews(reference, [("empty", reference)] if with_submission else [])
    assert result["n_rows"] == (0 if empty_packet or not with_submission else 4)
    assert result["n_reviews"] == result["n_cases_with_review"] == 0
    assert result["n_cases_without_review"] == (0 if empty_packet else 4)
    assert result["n_cases_requiring_reconciliation"] == 0
    for key, columns in [("reviews", merge.LONG_COLUMNS), ("by_case", merge.CASE_COLUMNS),
                         ("conflicts", merge.CONFLICT_COLUMNS)]:
        assert list(result[key].columns) == columns


def test_invalid_reference_rejected_without_submissions():
    with pytest.raises(ValueError):
        merge.merge_reviews({}, [])


def test_synthetic_example_entirely_offline(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError("No network allowed")

    monkeypatch.setattr(socket, "create_connection", offline)
    monkeypatch.setattr(socket.socket, "connect", offline)
    out = tmp_path / "new-example"
    summary = run_example(out)
    assert summary["synthetic_only"] is True
    assert [summary[key] for key in ("n_rows", "n_reviews", "n_cases_with_review",
                                    "n_cases_requiring_reconciliation")] == [8, 5, 3, 1]
    assert json.loads((out / "summary.json").read_text()) == summary
    records = [json.loads(line) for line in (out / "reviews.jsonl").read_text().splitlines()]
    assert len(records) == 8 and records[0]["id"] == "0001"
    conflicts = [json.loads(line) for line in (out / "conflicts.jsonl").read_text().splitlines()]
    assert len(conflicts) == 1 and conflicts[0]["id"] == "0003"
    with pytest.raises(FileExistsError):
        run_example(out)
