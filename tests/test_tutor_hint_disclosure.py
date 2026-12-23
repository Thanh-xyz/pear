"""Synthetic literal triage only; no real samples or rubric ratings."""
from copy import deepcopy

import pytest

from eval.tutor_hint_disclosure import triage_tutor_hint_disclosure
from eval.tutor_review_packet import build_tutor_review_packet


def packet(*samples):
    defaults = {"id": "001", "config": "C3", "mode": "hint",
                "question": "Tính tổng?", "response": "Đáp án 4. Thử kiểm lại 4!",
                "gold_answer": "4"}
    return build_tutor_review_packet(
        [{**defaults, **sample} for sample in (samples or ({},))],
        rubric_version="week05-v1")


def test_literal_spans_identity_context_and_no_mutation():
    p = packet()
    before = deepcopy(p)
    result = triage_tutor_hint_disclosure(p, reference=before)
    assert p == before
    assert result["n_eligible"] == result["n_with_candidates"] == 1
    assert result["n_findings"] == 2
    for finding in result["findings"]:
        assert {k: finding[k] for k in ("id", "config", "mode")} == {
            "id": "001", "config": "C3", "mode": "hint"}
        assert finding["payload_hash"] == p["items"][0]["payload_hash"]
        assert finding["packet_hash"] == p["packet_hash"]
        start, end = finding["span"]
        left, right = finding["excerpt_span"]
        response = p["items"][0]["payload"]["response"]
        assert response[start:end] == finding["matched_text"] == "4"
        assert response[left:right] == finding["excerpt"]
        assert finding["review_status"] == "not_reviewed"
        assert finding["present_in_question"] is False
    assert "scores" not in repr(result)


@pytest.mark.parametrize("response", ["14", "40", "4.5", "1.4", "1/4", "4/5",
                                      "-4", "+4", "x4", "4x", "_4", "4_", "４4"])
def test_numeric_and_token_boundaries(response):
    result = triage_tutor_hint_disclosure(packet({"response": response}))
    assert result["n_findings"] == 0
    assert result["records"][0]["status"] == "scanned"


@pytest.mark.parametrize("gold", ["14", "-12.5", "1/2", "√2", "α ≥ 0", "x=12", "π", "∞"])
def test_multicharacter_and_symbol_literals(gold):
    result = triage_tutor_hint_disclosure(packet({"gold_answer": gold,
                                                "response": f"Gợi ý: {gold}!"}))
    assert result["n_findings"] == 1
    assert result["findings"][0]["matched_text"] == gold


def test_question_candidate_kept_and_full_excluded_with_separate_counts():
    p = packet({"question": "Có 4 quả?"},
               {"mode": "full"},
               {"id": "002", "gold_answer": ""},
               {"id": "003", "gold_answer": r"\frac{1}{2}"},
               {"id": "004", "response": "Hãy cộng từng bước."})
    result = triage_tutor_hint_disclosure(p)
    assert {k: result[k] for k in ("n_total", "n_hint", "n_eligible", "n_unscannable",
                                   "n_out_of_scope", "n_with_candidates", "n_findings")} == {
        "n_total": 5, "n_hint": 4, "n_eligible": 2, "n_unscannable": 2,
        "n_out_of_scope": 1, "n_with_candidates": 1, "n_findings": 2}
    assert all(f["present_in_question"] for f in result["findings"])
    assert [r["status"] for r in result["records"]] == [
        "scanned", "out_of_scope", "unknown", "unsupported", "scanned"]
    assert all(r["review_status"] == "not_reviewed" for r in result["records"])


@pytest.mark.parametrize("gold,status", [("   ", "unknown"), ("$4$", "unsupported"),
                                        ("{4}", "unsupported"), ("1\n2", "unsupported")])
def test_unscannable_is_not_clean(gold, status):
    result = triage_tutor_hint_disclosure(packet({"gold_answer": gold}))
    assert result["n_unscannable"] == 1
    assert result["records"][0]["status"] == status


def test_missing_gold_defaults_to_unknown():
    p = build_tutor_review_packet([{"id": "0", "config": "C2", "mode": "hint",
                                    "question": "q", "response": "r"}], rubric_version="v1")
    assert triage_tutor_hint_disclosure(p)["records"][0]["reason"] == "missing_gold"


@pytest.mark.parametrize("field,value", [("response", "edited"), ("gold_answer", "5")])
def test_tampered_packet_rejected(field, value):
    p = packet()
    p["items"][0]["payload"][field] = value
    with pytest.raises(ValueError, match="hash"):
        triage_tutor_hint_disclosure(p)


def test_rehashed_replacement_rejected_against_reference():
    with pytest.raises(ValueError, match="trusted reference"):
        triage_tutor_hint_disclosure(packet({"response": "changed"}), reference=packet())


def test_empty_packet_and_same_id_different_config():
    result = triage_tutor_hint_disclosure(build_tutor_review_packet([], rubric_version="v1"))
    assert result["n_total"] == result["n_findings"] == 0
    result = triage_tutor_hint_disclosure(packet({}, {"config": "C2"}))
    assert result["n_with_candidates"] == 2
    assert {f["config"] for f in result["findings"]} == {"C2", "C3"}


def test_case_whitespace_and_equivalence_not_normalized():
    result = triage_tutor_hint_disclosure(packet({"gold_answer": "α ≥ 0",
                                                "response": "α≥0 hoặc α  ≥ 0"}))
    assert result["n_findings"] == 0
