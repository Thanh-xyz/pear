from hashlib import sha256
import json
from pathlib import Path

import pytest

from src.answer_extract import (GRADER_VERSION, exprs_equal, extract_choice,
                                extract_final, grade, grade_detailed, last_boxed,
                                parse_number)


@pytest.mark.parametrize("text,expected", [
    ("Lập luận...\nĐáp án: D", "D"),
    ("...\n**Đáp án:** C. 3 046", "C"),
    ("Vậy ta chọn B.", "B"),
    ("Đáp án: (A)", "A"),
    ("Đáp án đúng là: B", "B"),
    ("Không có đáp án rõ ràng", None),
])
def test_extract_choice(text, expected):
    assert extract_choice(text) == expected


@pytest.mark.parametrize("s,expected", [
    ("72", 72), ("12 000 đồng", 12000), ("12.000", 12000), ("1,000,000", 1_000_000),
    ("3,5", 3.5), ("3.5", 3.5), ("0.125", 0.125), ("-4", -4), ("3/4", 0.75),
    ("\\frac{3}{4}", 0.75), ("25%", 25), ("$18", 18), ("1.234,5", 1234.5), (None, None),
])
def test_parse_number(s, expected):
    v = parse_number(s)
    assert (v is None and expected is None) or v == pytest.approx(expected)


def test_boxed_nested():
    assert last_boxed(r"so \boxed{\frac{1}{2}} done") == r"\frac{1}{2}"


def test_extract_final_priority():
    assert extract_final("bước 1...\nĐáp án: $\\boxed{5}$") == "5"
    assert extract_final("... \\boxed{x=3}") == "x=3"


@pytest.mark.parametrize("pred,gold,ok", [
    (r"\dfrac{1}{2}", r"\frac12", True),
    ("0.5", r"\frac{1}{2}", True),
    ("x = 5", "5", True),
    (r"2\sqrt{3}", r"2\sqrt3", True),
    ("90^\\circ", "90", True),
    ("7", "8", False),
])
def test_exprs_equal(pred, gold, ok):
    assert exprs_equal(pred, gold) is ok


@pytest.mark.parametrize("pred,gold", [
    (r"\frac{1}{23}", r"\frac{12}{3}"),
    (r"\sqrt{12}", r"\sqrt{1}2"),
    (r"x^{12}", r"x^{1}2"),
    ("{1+2}*3", "1+2*3"),
    ("0.0000001", "0"),
    ("-0.0000001", "0"),
    ("1/10000000", "0"),
    ("0.10000000000000001", "0.1"),
])
def test_exprs_equal_rejects_structure_and_precision_collisions(pred, gold):
    assert exprs_equal(pred, gold) is False
    assert exprs_equal(gold, pred) is False


@pytest.mark.parametrize("pred,gold", [
    ("0.1 + 0.2", "0.3"),
    ("(0.1 + 0.2) - 0.3", "0"),
    ("1/3 + 1/6", "0.5"),
    ("(1/3) * 3", "1"),
    ("1/10000000", "0.0000001"),
    (r"\frac{-1}{2}", "-0.5"),
    ("-(1/2) + (+3/4)", "0.25"),
])
def test_exprs_equal_preserves_exact_rational_arithmetic(pred, gold):
    assert exprs_equal(pred, gold) is True
    assert exprs_equal(gold, pred) is True


@pytest.mark.parametrize("pred,gold", [
    ("{5}", "5"),
    ("{{0.5}}", r"\frac{1}{2}"),
    ("x^{2}", "x^2"),
    ("a_{1}", "a_1"),
])
def test_exprs_equal_preserves_redundant_grouping(pred, gold):
    assert exprs_equal(pred, gold) is True
    assert exprs_equal(gold, pred) is True


@pytest.mark.parametrize("answer,gold", [
    (r"\frac{1}{23}", r"\frac{12}{3}"),
    ("0.0000001", "0"),
])
def test_grade_expr_rejects_wrong_answers(answer, gold):
    pred, correct = grade(f"Lập luận...\nĐáp án: \\boxed{{{answer}}}", gold, "expr")
    assert pred == answer
    assert correct is False


def test_grade_number():
    pred, ok = grade("Natalia bán 48 + 24 = 72 kẹp.\nĐáp án: 72", "72", "number")
    assert ok and pred == "72"


def test_grade_mcq_wrong():
    _, ok = grade("Đáp án: A", "D", "mcq")
    assert not ok


@pytest.mark.parametrize("text,pred,correct", [
    ("D", "D", True),
    ("  b  ", "B", False),
    ("(D).", "D", True),
    ("B. Sai", "B", False),
    ("D. Đúng.", "D", True),
    ("$D$", "D", True),
])
def test_entire_response_can_be_an_unambiguous_mcq_final(text, pred, correct):
    assert grade(text, "D", "mcq") == (pred, correct)


@pytest.mark.parametrize("text", [
    "A hoặc B", "A và B", "A, B", "A/B", "A2", "(A", "A)",
    "A. B. Sai", "A\nB", "A\nĐáp án:", "A. Sai\nĐáp án:",
    "Bước A là trung gian", "B. Ta cần tính thêm", "A. not B",
])
def test_bare_mcq_does_not_turn_reasoning_or_ambiguous_choices_into_finals(text):
    assert grade(text, "A", "mcq") == (None, None)


@pytest.mark.parametrize("candidate,gold,correct", [
    ("(-10, -27)", "(0,0)", False),
    ("(3, 2)", r"\left(\tfrac{15}{4},0\right)", False),
    (r"\left(\tfrac{15}{4},0\right)", "(3.75,0)", True),
    ("(1/3+1/6, -1/2)", "(0.5,-0.5)", True),
    ("(1,2)", "(2,1)", False),
    ("(1,2)", "(1,2,3)", False),
    ("(0.10000000000000001,0)", "(0.1,0)", False),
])
def test_ordered_rational_tuples_use_exact_coordinate_comparison(candidate, gold, correct):
    result = grade_detailed("Đáp án: " + candidate, gold, "expr")
    assert result["pred"] == candidate
    assert result["correct"] is correct
    assert result["method"] == "exact_rational_tuple"


@pytest.mark.parametrize("candidate,gold", [
    ("(1/0,2)", "(1,2)"), ("(x,0)", "(1,0)"),
    ("(0,0)", "0"), ("(0,0", "(0,0)"),
    ("[0,1]", "(0,1)"), ("0,1", "(0,1)"),
    ("(1,,2)", "(1,2)"), ("(1,2) or (3,4)", "(1,2)"),
])
def test_unsupported_tuple_content_stays_unknown(candidate, gold):
    assert grade("Đáp án: " + candidate, gold, "expr") == (None, None)


FOLLOWUP_CASES = [json.loads(line) for line in
                  (Path(__file__).parent / "fixtures/train40_grader_followup.jsonl")
                  .read_text().splitlines()]


@pytest.mark.parametrize("case", FOLLOWUP_CASES, ids=[r["case_id"] for r in FOLLOWUP_CASES])
def test_train40_hash_bound_followup_preserves_manual_and_automatic_views(case):
    payload = {k: v for k, v in case.items() if k != "case_sha256"}
    assert sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest() == case["case_sha256"]
    assert sha256(case["text"].encode()).hexdigest() == case["response_text_sha256"]
    assert case["prior_correct"] is None
    assert type(case["expected_correct"]) is bool  # Historical assistant review.
    result = grade_detailed(case["text"], case["gold"], case["answer_type"])
    assert result["pred"] == case["expected_automatic_pred"]
    assert result["correct"] is case["expected_automatic_correct"]
    assert result["status"] == case["expected_automatic_status"]
    assert result["grader_version"] == GRADER_VERSION
    if case["resolution"] == "review_required":
        assert result["pred"] is None and result["correct"] is None
    else:
        assert result["correct"] is case["expected_correct"]


def test_train40_scope_and_exact_angle_policy_are_not_silently_relaxed():
    assert len(FOLLOWUP_CASES) == 12
    assert len({row["id"] for row in FOLLOWUP_CASES}) == 11
    assert sum(row["resolution"] == "supported" for row in FOLLOWUP_CASES) == 5
    assert grade("Đáp án: 44.99", r"45^\circ", "expr") == (None, None)
    assert grade("Đáp án: 44.99", "45", "expr") == ("44.99", False)
    assert grade("Đáp án: 44.99^\\circ", r"45^\circ", "expr") == (r"44.99^\circ", False)
