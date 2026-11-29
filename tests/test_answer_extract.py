import pytest

from src.answer_extract import (exprs_equal, extract_choice, extract_final, grade,
                                last_boxed, parse_number)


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
