"""No-network adapter regressions for provenance, math syntax and uncertain rows."""
from hashlib import sha256
import json
from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from src.data_adapters import HASH_FIELDS, canonical_value, content_hash, normalize_row, normalize_snapshots
from src.data_sources import SnapshotError

REV = "a" * 40
MANIFEST = "b" * 64


def raw(**fields):
    return {"_source_revision": REV, "_source_config": "default", "_original_split": "train",
            "_raw_row_index": 3, "_raw_id": "0007", **fields}


def mathqa(**fields):
    return raw(question="Tính X² + x³", choices=["C. 3", "A. 1", "B. 2"],
               right_choice="B. 2", answer="Lời giải", **fields)


@pytest.mark.parametrize("choices", [["A. >", "B. <"], ["C. =", "A. >", "B. <"]])
def test_valid_two_or_three_choices_are_retained_without_sorting(choices):
    row = normalize_row("vimathqa", raw(question="So sánh", choices=choices, right_choice="A. >", answer=None), manifest_sha256=MANIFEST)
    assert row["status"] == "eligible"
    assert [item["label"] for item in row["choices"]] == [item[0] for item in choices]
    assert row["gold"] == "A"
    assert row["review_status"] == "not_reviewed"
    assert row["choices_raw"] == choices


@pytest.mark.parametrize("choices", [np.array(["A. 1", "B. 2"], dtype=object), "['A. 1', 'B. 2']"])
def test_native_numpy_and_literal_string_choice_lists(choices):
    row = normalize_row("vimathqa", raw(question="1 + 1?", choices=choices, right_choice="B. 2"), manifest_sha256=MANIFEST)
    assert row["status"] == "eligible"
    assert row["choices"] == [{"label": "A", "text": "1"}, {"label": "B", "text": "2"}]


def test_gold_label_is_parsed_as_complete_token_not_sliced():
    item = mathqa()
    item["right_choice"] = "Baffled"
    row = normalize_row("vimathqa", item, manifest_sha256=MANIFEST)
    assert row["gold"] == "Baffled"
    assert row["gold_raw"] == "Baffled"
    assert row["status"] == "quarantine"
    assert "gold_label_invalid" in row["reason_codes"]


def test_duplicate_label_and_missing_gold_are_quarantined_not_discarded():
    item = mathqa()
    item["choices"] = ["A. 1", "A. 2"]
    row = normalize_row("vimathqa", item, manifest_sha256=MANIFEST)
    assert len(row["choices"]) == 2
    assert {"duplicate_choice_labels", "gold_choice_missing"} <= set(row["reason_codes"])
    assert row["status"] == "quarantine"


def test_malformed_choice_is_preserved_and_never_inferred():
    item = mathqa()
    item["choices"] = ["A. a:4", "a 4"]
    row = normalize_row("vimathqa", item, manifest_sha256=MANIFEST)
    assert row["choices"][1] == {"label": "", "text": "a 4"}
    assert row["status"] == "quarantine"
    assert row["choices_raw"] == item["choices"]


@pytest.mark.parametrize("values", [["A. 2", "B. 2"], ["A. a b", "B. a  b"]])
def test_repeated_gold_content_is_quarantined_without_changing_source(values):
    item = raw(question="Chọn", choices=values, right_choice=values[0])
    row = normalize_row("vimathqa", item, manifest_sha256=MANIFEST)
    assert row["status"] == "quarantine"
    assert "gold_choice_text_nonunique" in row["reason_codes"]
    assert row["choices_raw"] == values and row["gold"] == "A"


@pytest.mark.parametrize("values,gold", [
    (["A. 2", "B. 3", "C. 3"], "A. 2"),
    (["A. 46", "B. 46 cm"], "A. 46"),
    (["A. X", "B. x"], "A. X"),
    (["A. -2", "B. 2"], "A. -2"),
    (["A. 1/2", "B. 2/4"], "A. 1/2"),
])
def test_gold_text_gate_does_not_infer_numeric_or_semantic_equivalence(values, gold):
    row = normalize_row("vimathqa", raw(question="Chọn", choices=values, right_choice=gold), manifest_sha256=MANIFEST)
    assert row["status"] == "eligible"


def test_choice_literal_is_not_executed():
    item = mathqa()
    item["choices"] = "__import__('os').system('not a command')"
    row = normalize_row("vimathqa", item, manifest_sha256=MANIFEST)
    assert "choices_parse_error" in row["reason_codes"]
    assert row["status"] == "quarantine"


def test_known_choice_label_spilled_into_stem_is_preserved_and_flagged():
    item = mathqa()
    item["question"] = r"Chu vi cạnh a? ^D.\ a\ –\ 4^"
    row = normalize_row("vimathqa", item, manifest_sha256=MANIFEST)
    assert "choice_label_in_question" in row["reason_codes"]
    assert item["question"] in row["question"]
    assert row["question_raw"] == item["question"]


def test_vnhsge_anchored_labels_and_duplicate_d_known_shape():
    question = "Câu 23: Chọn đúng\nA. x²\nB. X²\nC. x³\nD. -x²\nD. -X²"
    row = normalize_row("vnhsge", raw(question=question, choice="C", explanation="", image_question=None), manifest_sha256=MANIFEST)
    assert row["id"] == "vnhsge-0007"
    assert row["question_raw"] == question
    assert row["question"].startswith("Chọn đúng")
    assert [c["label"] for c in row["choices"]] == ["A", "B", "C", "D", "D"]
    assert row["status"] == "quarantine"
    assert "duplicate_choice_labels" in row["reason_codes"]


def test_vnhsge_inline_letter_text_is_not_inferred_as_options():
    row = normalize_row("vnhsge", raw(question="Câu 1: A. 1 B. 2", choice="B", image_question=None), manifest_sha256=MANIFEST)
    assert row["choices"] == [{"label": "A", "text": "1 B. 2"}]
    assert row["status"] == "quarantine"


def test_question_image_is_quarantined_without_decoding_image():
    row = normalize_row("vnhsge", raw(question="Câu 1: Chọn\nA. 1\nB. 2", choice="B", image_question={"bytes": b"not an image", "path": None}), manifest_sha256=MANIFEST)
    assert row["status"] == "quarantine"
    assert "question_image_dependency" in row["reason_codes"]


@pytest.mark.parametrize("question,quarantine", [("Chu vi hình vuông cạnh a", False), ("Tính diện tích như hình bên", True)])
def test_figure_reference_rules_do_not_reject_every_geometry_word(question, quarantine):
    row = normalize_row("vigsm8k", raw(question=question, answer="001.20", explanation=None), manifest_sha256=MANIFEST)
    assert (row["status"] == "quarantine") is quarantine
    assert row["gold"] == "001.20"


def test_math_english_original_is_deferred_with_exact_boxed_gold():
    item = raw(_source_config="algebra", problem=r"Find X² + x^2.", level="Level 5", type="Algebra", solution=r"Therefore \boxed{\frac{1}{23}}.")
    row = normalize_row("math_vi", item, manifest_sha256=MANIFEST)
    assert row["id"] == "math-algebra-3"
    assert row["language"] == "en" and row["status"] == "deferred"
    assert row["gold"] == r"\frac{1}{23}"
    assert row["question"] == item["problem"]
    assert row["level"] == 5 and row["level_raw"] == "Level 5"
    assert row["reason_codes"] == ["deferred_translation"]
    assert row["explanation_raw"] == item["solution"]


def test_math_with_asy_is_quarantined_and_still_marked_untranslated():
    item = raw(_source_config="geometry", problem="[asy]draw(A--B);[/asy] Find x.", level="Level 2", solution=r"\boxed{3}")
    row = normalize_row("math_vi", item, manifest_sha256=MANIFEST)
    assert row["status"] == "quarantine"
    assert {"figure_reference", "deferred_translation"} <= set(row["reason_codes"])


@pytest.mark.parametrize("gold", ["NaN", "inf", "infinity", ""])
def test_numeric_missing_or_nonfinite_gold_is_quarantined(gold):
    row = normalize_row("vigsm8k", raw(question="x?", answer=gold), manifest_sha256=MANIFEST)
    assert row["status"] == "quarantine"
    assert row["gold"] == gold


def test_unicode_nfc_preserves_case_math_operators_and_superscripts():
    row = normalize_row("vigsm8k", raw(question="Số X² × x³ − x^2", answer="1"), manifest_sha256=MANIFEST)
    assert row["question"] == "Số X² × x³ − x^2"
    assert row["question_raw"] == "Số X² × x³ − x^2"


def test_content_hash_matches_exact_contract_and_excludes_workflow_status():
    row = normalize_row("vimathqa", mathqa(), manifest_sha256=MANIFEST)
    payload = {field: row[field] for field in HASH_FIELDS}
    expected = sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    assert row["content_sha256"] == expected == content_hash(pd.Series(row))
    changed = {**row, "status": "quarantine", "review_status": "human_reviewed", "reason_codes": ["other"]}
    assert content_hash(changed) == expected
    assert content_hash({**row, "gold": "C"}) != expected
    assert content_hash({**row, "question": row["question"] + "X"}) != expected


def test_hash_canonicalizes_native_missing_and_rejects_infinity():
    assert canonical_value({"a": np.array([1, 2]), "b": pd.NA, "c": float("nan")}) == {"a": [1, 2], "b": None, "c": None}
    assert content_hash({"gold": np.nan}) == content_hash({"gold": None})
    with pytest.raises(ValueError):
        content_hash({"gold": float("inf")})


def test_invalid_snapshot_stops_normalization_before_reading_rows(monkeypatch, tmp_path):
    import src.data_adapters as module
    monkeypatch.setattr(module, "verify_snapshot", lambda *args, **kwargs: {"status": "FAIL"})
    monkeypatch.setattr(module, "read_snapshot_frame", lambda *args, **kwargs: pytest.fail("invalid input must not be read"))
    with pytest.raises(SnapshotError):
        normalize_snapshots({"sources": {"vigsm8k": {"revision": REV}}}, raw_root=tmp_path)


def test_math_gold_raw_is_extracted_before_unicode_normalization():
    solution = "Done \\boxed{a\u0301}."
    row = normalize_row("math_vi", raw(problem="Find a", level="Level 1", solution=solution), manifest_sha256=MANIFEST)
    assert row["gold_raw"] == "a\u0301"
    assert row["gold"] == "á"
    assert row["explanation_raw"] == solution


@pytest.mark.parametrize("gold", ["12 apples", "1 and2", "NaN", "0/0", "1,2,3", "1.2.3", "--3", "3/-5"])
def test_numeric_gold_requires_full_finite_token(gold):
    from src.data_adapters import validate_number_gold
    assert not validate_number_gold(gold)
    row = normalize_row("vigsm8k", raw(question="x?", answer=gold), manifest_sha256=MANIFEST)
    assert row["status"] == "quarantine" and "numeric_gold_invalid" in row["reason_codes"]
    assert row["gold"] == gold and row["gold_raw"] == gold


@pytest.mark.parametrize("gold", ["0.50", "-3/5", "1.500", "1,500", "1.234,50", "1,234.50", "12 345,6", "001.20", "-0.25", "+7", "1 / 2"])
def test_full_numeric_source_tokens_retain_original_literal(gold):
    from src.data_adapters import validate_number_gold
    assert validate_number_gold(gold)
    row = normalize_row("vigsm8k", raw(question="x?", answer=gold), manifest_sha256=MANIFEST)
    assert row["status"] == "eligible" and row["gold"] == gold
    assert row["gold_raw"] == gold


@pytest.mark.parametrize("question", [
    "Lời giải 30+180=<<30+180=210>>210 con.",
    "Đáp số #### 255",
    "Trace << 4 * 2 = 8 >> then ask?",
])
def test_gsm_solution_trace_in_question_is_quarantined_and_preserved(question):
    row = normalize_row("vigsm8k", raw(question=question, answer="7", explanation="source"), manifest_sha256=MANIFEST)
    assert row["status"] == "quarantine"
    assert "solution_trace_in_question" in row["reason_codes"]
    assert row["question_raw"] == question and row["gold"] == "7"
    assert row["review_status"] == "not_reviewed"


@pytest.mark.parametrize("question", [
    "Có 30 con, thêm 180 con. Có tất cả bao nhiêu con?",
    "Tính 3 + 5 = ?",
    "Nhãn <<8>> không phải phép tính đã giải.",
])
def test_gsm_question_gate_does_not_flag_ordinary_equations_or_plain_brackets(question):
    row = normalize_row("vigsm8k", raw(question=question, answer="8", explanation="8=<<3+5=8>>8"), manifest_sha256=MANIFEST)
    assert row["status"] == "eligible"
    assert "solution_trace_in_question" not in row["reason_codes"]


def test_solution_trace_gate_is_scoped_to_gsm_source():
    item = raw(problem="Compute the example <<3+5=8>>.", solution=r"Result \boxed{8}", level="Level 2")
    row = normalize_row("math_vi", item, manifest_sha256=MANIFEST)
    assert row["status"] == "deferred"
    assert "solution_trace_in_question" not in row["reason_codes"]


@pytest.mark.parametrize("question", [
    "Hai tá hoa mỗi ngày trong một tuần là bao nhiêu?\n\nĐể tính tổng, ta có24 x 7 = 168.",
    "Steve còn mấy giờ?\n\nĐầu tiên,24 * 5 / 12 = 10.",
])
def test_gsm_attached_solution_prose_with_arithmetic_is_quarantined(question):
    row = normalize_row("vigsm8k", raw(question=question, answer="168"), manifest_sha256=MANIFEST)
    assert "solution_prose_in_question" in row["reason_codes"]
    assert row["status"] == "quarantine" and row["question_raw"] == question


@pytest.mark.parametrize("question", [
    "Có 24 hoa. Sau7ngày cóbao nhiêu?",
    "Có 24 hoa?\n\nCó7bó khác. Tổngbao nhiêu?",
    "Có 24 hoa?\n\nĐể tính kết quả,hãyviếtphép tính.",
])
def test_gsm_prose_gate_preserves_multistep_questions_without_solution_arithmetic(question):
    row = normalize_row("vigsm8k", raw(question=question, answer="168"), manifest_sha256=MANIFEST)
    assert "solution_prose_in_question" not in row["reason_codes"]
    assert row["status"] == "eligible"


@pytest.mark.parametrize("reference", ["hình dưới", "hình dưới đây", "hình sau"])
def test_vietnamese_deictic_figure_reference_is_quarantined(reference):
    question = f"Phân số chỉ phần không tô màu của {reference} là:"
    item = raw(question=question, choices=["A. 4/9", "B. 5/9"], right_choice="A", answer="Quan sát hình vẽ.")
    row = normalize_row("vimathqa", item, manifest_sha256=MANIFEST)
    assert "figure_reference" in row["reason_codes"]
    assert row["status"] == "quarantine"
    assert row["question_raw"] == question
    assert row["review_status"] == "not_reviewed"


@pytest.mark.parametrize("question", [
    "Tính diện tích hình chữ nhật có chiều dài 10 cm và chiều rộng 6 cm.",
    "Hình vuông có cạnh 2 cm. Chu vi bằng bao nhiêu?",
])
def test_self_contained_geometry_is_not_a_deictic_figure_reference(question):
    row = normalize_row("vigsm8k", raw(question=question, answer="8"), manifest_sha256=MANIFEST)
    assert "figure_reference" not in row["reason_codes"]
    assert row["status"] == "eligible"


@pytest.mark.parametrize("question", [
    "Nick có bao nhiêu kẹo?\n\nGiả sử số kẹo của George là x, vậy Nick có 2x. Ta có x - 5 = 3 nên x = 8.",
    "Tính tổng số chân các bàn.\n\nSố chân của bàn có 4 chân là: 40 x 4 = 160 chân.",
    "Sẽ sử dụng tổng số gạch cho hai tường. Mỗi tường có 30 gạch trên một hàng và 50 hàng. Vì vậy tổng là 30 x 50 x 2 = 3000.",
    "Câu hỏi yêu cầu tính số ngày cây tre cao 600 inch.\n\nVậy số ngày là (600 - 240) / 30 = 12 ngày.",
])
def test_newly_observed_worked_solution_forms_are_quarantined(question):
    row = normalize_row("vigsm8k", raw(question=question, answer="16"), manifest_sha256=MANIFEST)
    assert "solution_prose_in_question" in row["reason_codes"]
    assert row["status"] == "quarantine"
    assert row["question_raw"] == question


@pytest.mark.parametrize("question", [
    "Có bao nhiêu kẹo?\n\nGiả sử số kẹo được chia đều cho 4 người. Mỗi người nhận 2 viên.",
    "Câu hỏi yêu cầu tính số gạch. Có hai tường, mỗi tường có 30 x 50 viên. Cần bao nhiêu viên?",
    "Tính tổng số chân bàn.\n\nSố chân của mỗi bàn là 4. Có 40 bàn, hỏi tổng số chân?",
])
def test_worked_solution_expansion_does_not_capture_unsolved_conditions(question):
    row = normalize_row("vigsm8k", raw(question=question, answer="160"), manifest_sha256=MANIFEST)
    assert "solution_prose_in_question" not in row["reason_codes"]
    assert row["status"] == "eligible"


def test_new_worked_solution_form_remains_scoped_to_gsm():
    question = "Sẽ sử dụng tổng số gạch. Vì vậy 30 x 50 = 1500."
    item = raw(problem=question, solution=r"Result \boxed{1500}", level="Level 2")
    row = normalize_row("math_vi", item, manifest_sha256=MANIFEST)
    assert "solution_prose_in_question" not in row["reason_codes"]
    assert row["status"] == "deferred"
