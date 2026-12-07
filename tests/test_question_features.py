"""Text feature boundary cases and raw Unicode/notation preservation."""
from hashlib import sha256
import unicodedata

import pytest

from src.features import extract_question_features, build_question_feature_audit


def test_raw_unicode_counts_and_keyword_normalization_are_separate():
    text = unicodedata.normalize("NFD", "CHỨNG   MINH xác suất")
    row = extract_question_features([text]).iloc[0]
    assert row.unicode_chars == len(text) and row.whitespace_units == 4
    assert bool(row.keyword_proof) and bool(row.keyword_probability)
    assert text == unicodedata.normalize("NFD", "CHỨNG   MINH xác suất")


def test_latex_commands_count_exactly_without_losing_powers():
    text = r"Tính \dfrac{1}{2} + \sqrt{x^2} + \int_0^1 f(x) dx + \iint g."
    row = extract_question_features([text]).iloc[0]
    assert (row.latex_commands, row.latex_frac, row.latex_sqrt, row.latex_integral) == (4, 1, 1, 2)
    assert row.power_markers == 2 and row.decimal_digits == 5
    assert row.math_symbol_chars >= row.power_markers


def test_mcq_markers_require_line_start_and_preserve_out_of_order_options():
    text = "Điểm A. không là lựa chọn giữa dòng.\nA. 38,58\nC. 38,058\nD. 0\nB. 1"
    row = extract_question_features([text]).iloc[0]
    assert row.option_markers == row.distinct_option_letters == 4
    assert bool(row.has_all_abcd_options) and bool(row.has_labeled_options)
    row = extract_question_features(["A. ĐÚNG\nB. SAI"]).iloc[0]
    assert row.option_markers == 2 and not bool(row.has_all_abcd_options)


def test_keyword_boundaries_do_not_match_inside_other_words():
    row = extract_question_features(["số phứchóa; chứng minhh; tổ hợp; logarit"]).iloc[0]
    assert not bool(row.keyword_complex) and not bool(row.keyword_proof)
    assert bool(row.keyword_combinatorics) and bool(row.keyword_logarithm)


def test_decimal_digit_count_excludes_superscript_and_counts_unicode_decimals():
    row = extract_question_features(["x² + 12,3 và ٤"]).iloc[0]
    assert row.decimal_digits == 4


def test_sentence_heuristic_does_not_split_decimal_point_or_option_labels():
    row = extract_question_features(["Số 3.14? Chọn đáp án.\nA. 2\nB. 3"]).iloc[0]
    assert row.sentence_count_heuristic == 3


@pytest.mark.parametrize("value", ["Một câu", [None], [""], ["  "], [3], [True]])
def test_invalid_inputs_are_rejected(value):
    with pytest.raises(ValueError): extract_question_features(value)


def test_order_empty_shape_and_duplicate_text_are_explicit():
    frame = extract_question_features(["A + 1", "B + 22", "A + 1"])
    assert frame.decimal_digits.tolist() == [1, 2, 1]
    assert frame.iloc[0].equals(frame.iloc[2])
    empty = extract_question_features([])
    assert empty.empty and list(empty.columns) == list(frame.columns)


def test_audit_drift_fails_before_dataset_load(tmp_path):
    path = tmp_path / "audit.json"
    path.write_text("{}")
    with pytest.raises(ValueError, match="hash drift"):
        build_question_feature_audit(path, sha256(b"other").hexdigest())
