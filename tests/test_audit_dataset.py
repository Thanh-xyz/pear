import json
from pathlib import Path

import pytest

from scripts.audit_dataset import audit_dataset, canonical_question, extract_choices, main, write_reports


def row(**changes):
    record = dict(id="one", source="vimathqa", split="train",
                  question="Tính 1 + 1.\nA. 2\nB. 3", answer_type="mcq", gold="A",
                  level=None, explanation="1 + 1 = 2", raw_id="raw-1",
                  original_split="train", source_revision="revision-1")
    return {**record, **changes}


def dataset(tmp_path, records, name="input.jsonl"):
    target = tmp_path / name
    target.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
    return target


def codes(result):
    return set(result.findings["code"])


def test_prefix_duplicates_leakage_and_conflicting_gold(tmp_path):
    first = row()
    second = row(id="two", split="val", gold="B",
                 question="Lựa chọn đáp án đúng nhất: " + first["question"])
    result = audit_dataset(dataset(tmp_path, [first, second]))
    assert result.summary["normalized_duplicate_groups"] == 1
    assert result.summary["cross_split_duplicate_groups"] == 1
    assert result.summary["conflicting_gold_groups"] == 1
    assert result.summary["status"] == "BLOCKED"
    assert result.summary["rows_with_findings"] == 2
    assert {"duplicate_question", "cross_split_duplicate", "conflicting_gold"} <= codes(result)
    assert result.duplicate_groups[0]["members"][1]["id"] == "two"


@pytest.mark.parametrize("first,second", [
    ("Tính 1 + 2", "Tính 1 - 2"),
    ("Tính 12 + 1", "Tính 13 + 1"),
    ("Tính x²", "Tính x2"),
    ("Cho A=1, a=2. Tính A", "Cho A=1, a=2. Tính a"),
    (r"Tính \Gamma(x)", r"Tính \gamma(x)"),
    ("A. 1\nB. 2", "A. 2\nB. 1"),
])
def test_canonical_key_preserves_mathematical_distinctions(first, second):
    assert canonical_question(first) != canonical_question(second)


def test_canonical_key_ignores_boilerplate_and_typographic_minus():
    assert canonical_question(" Em hãy chọn đáp án đúng nhất: Tính 3 − 1 ") == canonical_question("Tính 3 - 1")


@pytest.mark.parametrize("count", [2, 3, 4])
def test_valid_choice_counts_are_not_rejected(tmp_path, count):
    question = "Tính 1 + 1.\n" + "\n".join(f"{label}. {i+2}" for i, label in enumerate("ABCD"[:count]))
    result = audit_dataset(dataset(tmp_path, [row(question=question)]))
    assert result.summary["status"] == "PASS"
    assert result.findings.empty
    assert result.summary["semantic_gold_verified"] is False


def test_multiline_choice_content():
    assert extract_choices("Bài toán\nA.\n$2$\nB. 3") == [("A", "$2$"), ("B", "3")]


@pytest.mark.parametrize("options", [
    "A . 2\nB . 3",
    "A 2.\nB 3.",
    "A\u00a0.\u00a02\nB\u00a0.\u00a03",
    "A\u202f2\nB\u202f3",
])
def test_choice_spacing_variants_do_not_create_false_gold_errors(tmp_path, options):
    result = audit_dataset(dataset(tmp_path, [row(question="Tính 1 + 1\n" + options)]))
    assert result.findings.empty


def test_variable_assignments_in_stem_are_not_choice_markers():
    assert extract_choices("A = 1\nB = 2\nTính A+B\nA. 3\nB. 4") == [("A", "3"), ("B", "4")]


def test_repeated_choice_label_is_reported(tmp_path):
    result = audit_dataset(dataset(tmp_path, [row(question="Bài toán\nA. 2\nB. 3\nB. 3")]))
    assert "duplicate_choice_label" in codes(result)
    assert result.summary["status"] == "BLOCKED"


@pytest.mark.parametrize("change,code", [
    ({"id": 123}, "invalid_required_field"),
    ({"question": None}, "invalid_required_field"),
    ({"gold": ""}, "invalid_required_field"),
    ({"gold": "D"}, "invalid_mcq_gold"),
    ({"split": "dev"}, "invalid_split"),
    ({"answer_type": "unknown"}, "invalid_answer_type"),
    ({"answer_type": "number", "gold": "3 apples"}, "invalid_number_gold"),
    ({"answer_type": "number", "gold": "NaN"}, "invalid_number_gold"),
    ({"answer_type": "number", "gold": "1/0"}, "invalid_number_gold"),
])
def test_invalid_values_are_reported_without_silent_coercion(tmp_path, change, code):
    result = audit_dataset(dataset(tmp_path, [row(**change)]))
    assert code in codes(result)
    assert result.summary["status"] == "BLOCKED"


def test_malformed_lines_keep_physical_line_numbers(tmp_path):
    target = tmp_path / "broken.jsonl"
    target.write_text(json.dumps(row()) + "\n\n{bad\n[]\n")
    result = audit_dataset(target)
    assert result.summary["physical_lines"] == 4
    assert result.summary["nonblank_lines"] == 3
    assert result.summary["rows_input"] == 1
    assert result.summary["invalid_records"] == 2
    assert result.findings.query("code == 'invalid_json_record'")["line"].tolist() == [3, 4]


def test_nonstandard_json_nan_is_not_silently_accepted(tmp_path):
    target = tmp_path / "nan.jsonl"
    target.write_text('{"id":"x", "gold": NaN}\n')
    result = audit_dataset(target)
    assert result.summary["invalid_records"] == 1
    assert result.summary["status"] == "BLOCKED"


def test_empty_dataset_is_blocked_and_reportable(tmp_path):
    result = audit_dataset(dataset(tmp_path, []))
    assert result.summary["rows_input"] == 0
    assert result.summary["status"] == "BLOCKED"
    assert "empty_dataset" in codes(result)
    paths = write_reports(result, tmp_path / "audit")
    assert json.loads(paths["summary.json"].read_text())["rows_input"] == 0


def test_duplicate_ids_with_different_questions(tmp_path):
    result = audit_dataset(dataset(tmp_path, [row(), row(question="Khác\nA. 1\nB. 2")]))
    assert "duplicate_id" in codes(result)
    assert result.summary["normalized_duplicate_groups"] == 0


def test_string_gold_precision_and_input_are_preserved(tmp_path):
    original = dataset(tmp_path, [row(answer_type="number", gold="0.10000000000000001")])
    before = original.read_bytes()
    result = audit_dataset(original)
    assert result.frame.iloc[0]["gold"] == "0.10000000000000001"
    assert result.summary["rows_modified"] == result.summary["rows_removed"] == 0
    assert result.summary["input_sha256_after"] == result.summary["input_sha256"]
    assert original.read_bytes() == before


def test_sample_is_reproducible_and_not_pre_reviewed(tmp_path):
    original = dataset(tmp_path, [row(id=str(i), question=f"Bài {i}\nA. 1\nB. 2") for i in range(20)])
    first = audit_dataset(original, seed=42, sample_per_source=5)
    second = audit_dataset(original, seed=42, sample_per_source=5)
    assert first.review_sample.equals(second.review_sample)
    assert len(first.review_sample) == 5
    assert first.review_sample["review_status"].eq("not_reviewed").all()
    assert first.summary["clean_rows_certified"] is None


def test_missing_source_is_coverage_warning_not_fabricated_rows(tmp_path):
    result = audit_dataset(dataset(tmp_path, [row()]), expected_sources=("vimathqa", "math_vi"))
    assert result.summary["missing_expected_sources"] == ["math_vi"]
    assert result.summary["rows_input"] == 1
    assert result.summary["status"] == "WARN"


def test_report_exports_are_consistent_and_do_not_modify_input(tmp_path):
    original = dataset(tmp_path, [row(), row(id="two", split="val")])
    before = original.read_bytes()
    result = audit_dataset(original)
    paths = write_reports(result, tmp_path / "audit")
    summary = json.loads(paths["summary.json"].read_text())
    findings = [json.loads(line) for line in paths["findings.jsonl"].read_text().splitlines()]
    assert len(findings) == summary["error_findings"] + summary["warning_findings"]
    assert {record["id"] for record in findings} == {"one", "two"}
    assert len(json.loads(paths["duplicate_groups.jsonl"].read_text())["members"]) == 2
    assert original.read_bytes() == before


@pytest.mark.parametrize("link_type", ["direct", "symlink", "hardlink"])
def test_output_path_cannot_overwrite_input_even_via_links(tmp_path, link_type):
    original = dataset(tmp_path, [row()])
    before = original.read_bytes()
    report = original if link_type == "direct" else tmp_path / "alias.md"
    if link_type == "symlink":
        report.symlink_to(original)
    elif link_type == "hardlink":
        report.hardlink_to(original)
    with pytest.raises(ValueError, match="trùng"):
        write_reports(audit_dataset(original), tmp_path / "audit", report_path=report)
    assert original.read_bytes() == before
    assert not (tmp_path / "audit").exists()


def test_changed_input_is_rejected_before_export(tmp_path):
    original = dataset(tmp_path, [row()])
    result = audit_dataset(original)
    original.write_text(original.read_text() + json.dumps(row(id="new")) + "\n")
    with pytest.raises(RuntimeError, match="đổi"):
        write_reports(result, tmp_path / "audit")
    assert not (tmp_path / "audit").exists()


def test_cli_blocked_dataset_still_exports_report_and_returns_two(tmp_path):
    original = dataset(tmp_path, [row(), row(id="two", split="test")])
    output = tmp_path / "audit"
    assert main(["--data", str(original), "--output-dir", str(output)]) == 2
    assert json.loads((output / "summary.json").read_text())["status"] == "BLOCKED"


def test_cli_missing_input_returns_runtime_error(tmp_path):
    assert main(["--data", str(tmp_path / "missing.jsonl"), "--output-dir", str(tmp_path / "audit")]) == 1
    assert not (tmp_path / "audit").exists()
