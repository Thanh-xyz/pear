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


def test_grade_number():
    pred, ok = grade("Natalia bán 48 + 24 = 72 kẹp.\nĐáp án: 72", "72", "number")
    assert ok and pred == "72"


def test_grade_mcq_wrong():
    _, ok = grade("Đáp án: A", "D", "mcq")
    assert not ok
