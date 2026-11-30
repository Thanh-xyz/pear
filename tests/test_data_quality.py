"""Regression checks for strict decisions, conservative grouping and safe export."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
import pytest

from src.data_adapters import content_hash
from src.data_quality import QualityError, apply_corrections, canonical_question, export_dataset, load_corrections, prepare_dataset


RATIOS = {"train": .67, "val": .165, "test": .165}


def row(row_id="one", **changes):
    r = {"id": row_id, "source": "vimathqa", "source_revision": "a" * 40, "question": "Tính 1 + 1\nA. 2\nB. 3", "gold": "A",
         "explanation": None, "choices": [{"label": "A", "text": "2"}, {"label": "B", "text": "3"}], "answer_type": "mcq",
         "language": "vi", "raw_id": "0007", "status": "eligible", "reason_codes": [], "review_status": "not_reviewed",
         "original_split": "train", "source_config": "default", "manifest_sha256": "b" * 64, "level": None,
         "question_raw": "untouched raw", "gold_raw": "A", "source_files": [{"path": "data.parquet", "sha256": "c" * 64}]}
    r.update(changes)
    r["content_sha256"] = content_hash(r)
    return r


def decision(r, **changes):
    return {"id": r["id"], "source_revision": r["source_revision"], "content_sha256": r["content_sha256"], "action": "fix",
            "before": {"gold": r["gold"]}, "after": {"gold": "B"}, "reason": "Verified fixture arithmetic", "evidence": ["fixture proof"],
            "review_method": "assistant_symbolic_review", **changes}


def prepare(rows, corrections=None, **kwargs):
    return prepare_dataset(pd.DataFrame(deepcopy(rows)), pd.DataFrame(columns=["id"]), corrections or [], source_quotas={"vimathqa": None, "vigsm8k": None, "vnhsge": None}, split_ratios=RATIOS, **kwargs)


def test_hash_bound_fix_preserves_raw_and_input_and_records_full_trace():
    r = row()
    original = deepcopy(r)
    out, trace = apply_corrections(pd.DataFrame([r]), [decision(r)])
    changed = out.iloc[0].to_dict()
    assert r == original
    assert changed["gold"] == "B" and changed["gold_raw"] == "A"
    assert changed["content_sha256"] == content_hash(changed) != original["content_sha256"]
    assert trace.iloc[0]["before"]["gold"] == "A" and trace.iloc[0]["after"]["gold"] == "B"
    assert changed["review_status"] == "assistant_reviewed"


@pytest.mark.parametrize("change", [
    {"content_sha256": "d" * 64}, {"source_revision": "d" * 40}, {"id": "missing"},
    {"before": {"gold": "C"}}, {"after": {"gold": "D"}}, {"evidence": []}, {"review_method": ""},
    {"action": "choose_gold"}, {"before": {"status": "eligible"}, "after": {"status": "eligible"}},
    {"status": "eligible"},
])
def test_stale_unknown_invalid_or_unbound_decision_fails_closed(change):
    r = row()
    with pytest.raises(QualityError):
        apply_corrections(pd.DataFrame([r]), [decision(r, **change)])


def test_duplicate_decisions_and_input_hash_tampering_rejected():
    r = row()
    with pytest.raises(QualityError, match="duplicate"):
        apply_corrections(pd.DataFrame([r]), [decision(r), decision(r)])
    r["question"] += "tampered"
    with pytest.raises(QualityError, match="hash mismatch"):
        apply_corrections(pd.DataFrame([r]), [])


def test_fix_does_not_release_structural_quarantine():
    r = row(status="quarantine", reason_codes=["figure_reference"])
    out, _ = apply_corrections(pd.DataFrame([r]), [decision(r)])
    assert out.iloc[0]["status"] == "quarantine"
    assert out.iloc[0]["reason_codes"] == ["figure_reference"]


def test_unchanged_review_is_hash_bound_and_does_not_release():
    r = row(status="quarantine", reason_codes=["figure_reference"])
    out, trace = apply_corrections(pd.DataFrame([r]), [decision(r, action="review", before={}, after={})])
    assert out.iloc[0]["content_sha256"] == r["content_sha256"]
    assert out.iloc[0]["status"] == "quarantine"
    assert out.iloc[0]["review_status"] == "assistant_reviewed"
    assert trace.iloc[0]["before"] == trace.iloc[0]["after"]


def release_fixture():
    r = row(status="quarantine", reason_codes=["duplicate_choice_labels"],
            question="Tính 1 + 1\nA. 2\nA. 3", choices=[{"label": "A", "text": "2"}, {"label": "A", "text": "3"}])
    d = decision(r, action="fix_and_revalidate", before={"question": r["question"], "choices": r["choices"]},
                 after={"question": "Tính 1 + 1\nA. 2\nB. 3", "choices": [{"label": "A", "text": "2"}, {"label": "B", "text": "3"}]})
    return r, d


def test_explicit_release_rechecks_rendered_choices_and_clears_supported_blockers():
    r, d = release_fixture()
    out, trace = apply_corrections(pd.DataFrame([r]), [d])
    assert out.iloc[0]["status"] == "eligible" and out.iloc[0]["reason_codes"] == []
    assert out.iloc[0]["gold"] == "A" and trace.iloc[0]["action"] == "fix_and_revalidate"


def test_release_of_repeated_gold_text_requires_unique_corrected_option():
    r = row(status="quarantine", reason_codes=["gold_choice_text_nonunique"],
            question="Tính 1 + 1\nA. 2\nB. 2", choices=[{"label": "A", "text": "2"}, {"label": "B", "text": "2"}])
    d = decision(r, action="fix_and_revalidate",
                 before={"question": r["question"], "choices": r["choices"]},
                 after={"question": "Tính 1 + 1\nA. 2\nB. 3", "choices": [{"label": "A", "text": "2"}, {"label": "B", "text": "3"}]})
    out, _ = apply_corrections(pd.DataFrame([r]), [d])
    assert out.iloc[0]["status"] == "eligible" and out.iloc[0]["reason_codes"] == []
    d["after"] = deepcopy(d["before"])
    with pytest.raises(QualityError, match="nonunique"):
        apply_corrections(pd.DataFrame([r]), [d])


def test_gold_fix_cannot_select_a_repeated_distractor_value():
    r = row(choices=[{"label": "A", "text": "2"}, {"label": "B", "text": "3"}, {"label": "C", "text": "3"}])
    with pytest.raises(QualityError, match="nonunique"):
        apply_corrections(pd.DataFrame([r]), [decision(r)])


@pytest.mark.parametrize("case", ["figure", "unsupported", "render", "duplicate", "not_quarantined", "empty_stem"])
def test_explicit_release_fails_closed_for_remaining_or_unknown_blockers(case):
    r, d = release_fixture()
    if case == "figure":
        d["after"]["question"] = "Như hình vẽ\nA. 2\nB. 3"
    elif case == "unsupported":
        r["reason_codes"].append("question_image_dependency")
    elif case == "render":
        d["after"]["question"] = "Tính 1 + 1\nA. 3\nB. 2"
    elif case == "duplicate":
        d["after"]["choices"][1]["label"] = "A"
    elif case == "empty_stem":
        d["after"]["question"] = "A. 2\nB. 3"
    else:
        r["status"] = "eligible"
    with pytest.raises(QualityError):
        apply_corrections(pd.DataFrame([r]), [d])


def test_quarantine_and_exclude_have_content_unchanged_full_trace():
    for action, expected in [("quarantine", "quarantine"), ("exclude", "excluded")]:
        r = row()
        out, trace = apply_corrections(pd.DataFrame([r]), [decision(r, action=action, before={}, after={})])
        assert out.iloc[0]["status"] == expected
        assert trace.iloc[0]["before"] == trace.iloc[0]["after"]
        assert trace.iloc[0]["content_sha256_before"] == trace.iloc[0]["content_sha256_after"]


def test_gold_conflict_all_members_quarantined_before_quota():
    first, second = row("a"), row("b", gold="B", question="Chọn đáp án đúng nhất: " + row()["question"])
    result = prepare([first, second, row("safe", question="Another question")])
    assert set(result["quarantine"]["id"]) == {"a", "b"}
    assert set(result["dataset"]["id"]) == {"safe"}
    assert result["summary"]["conflict_groups"] == 1
    assert result["summary"]["finding_count"] == 2


def test_fix_is_applied_before_duplicate_gold_conflict_check():
    first, second = row("a"), row("b", gold="B")
    result = prepare([first, second], [decision(second, before={"gold": "B"}, after={"gold": "A"})])
    assert result["summary"]["conflict_groups"] == 0
    assert len(result["dataset"]) == 1 and len(result["duplicates"]) == 1
    removed = result["duplicates"].iloc[0]
    assert removed["id"] == "b" and removed["representative_id"] == "a"
    assert removed["content_sha256"] == content_hash(result["staging"].set_index("id").loc["b"].to_dict() | {"id": "b"})
    assert removed["before"]["question"] and removed["after"] is None and removed["evidence"]


@pytest.mark.parametrize("a,b", [("X²", "x²"), ("x²", "x2"), ("3+2", "3-2"), (r"\frac{1}{23}", r"\frac{12}{3}")])
def test_candidate_key_preserves_mathematical_distinctions(a, b):
    assert canonical_question(a) != canonical_question(b)


def test_option_order_differences_do_not_create_conflicting_gold():
    first = row("a")
    second = row("b", question="Tính 1 + 1\nA. 3\nB. 2", choices=[{"label": "A", "text": "3"}, {"label": "B", "text": "2"}], gold="B")
    result = prepare([first, second])
    assert result["summary"]["conflict_groups"] == 0 and len(result["dataset"]) == 2


def test_candidate_equivalent_whitespace_rows_grouped_not_removed_and_split_intact():
    records = [row("a"), row("b", question="Chọn đáp án đúng nhất: " + row()["question"])]
    records += [row(str(i), question=f"Tính {i}+5") for i in range(20)]
    result = prepare(records)
    assert len(result["dataset"]) == 22 and result["duplicates"].empty
    grouped = result["dataset"].set_index("id").loc[["a", "b"]]
    assert grouped["group_id"].nunique() == 1 and grouped["split"].nunique() == 1
    again = prepare(list(reversed(records)))
    assert result["dataset"].set_index("id")["split"].to_dict() == again["dataset"].set_index("id")["split"].to_dict()


def test_cross_source_groups_stay_together_and_rounding_quota_reported():
    records = [row("a"), row("b", source="vnhsge", question="Chọn đáp án đúng nhất: " + row()["question"])]
    records += [row(str(i), question=f"Question {i}") for i in range(10)]
    result = prepare(records)
    assert result["dataset"].set_index("id").loc[["a", "b"], "split"].nunique() == 1
    assert result["summary"]["group_leakage_count"] == 0
    assert result["summary"]["quotas"]["vnhsge"]["selected"] == 1


def test_all_staging_rows_accounted_separately_from_findings_and_selection():
    records = [row(), row("q", status="quarantine", reason_codes=["figure_reference"]),
               row("m", source="math_vi", language="en", status="deferred", reason_codes=["deferred_translation"]),
               row("x", question="excluded")]
    result = prepare(records, [decision(records[-1], action="exclude", before={}, after={})])
    assert len(result["staging"]) == 4 and len(result["dataset"]) == 1
    assert sum(result["summary"]["statuses"].values()) == 4
    assert result["summary"]["routing_labels"] == 0
    assert set(result["staging"]["review_status"]) == {"not_reviewed", "assistant_reviewed"}
    with pytest.raises(QualityError, match="MATH"):
        prepare(records, sources=["math_vi"])


def test_quota_deterministic_and_no_input_mutation():
    records = [row(str(i), question=f"Unique {i}") for i in range(40)]
    frame = pd.DataFrame(deepcopy(records))
    result = prepare_dataset(frame, pd.DataFrame(columns=["id"]), [], source_quotas={"vimathqa": 12}, split_ratios=RATIOS)
    again = prepare_dataset(frame.iloc[::-1], pd.DataFrame(columns=["id"]), [], source_quotas={"vimathqa": 12}, split_ratios=RATIOS)
    assert len(result["dataset"]) == 12
    assert result["dataset"]["id"].tolist() == again["dataset"]["id"].tolist()
    assert frame.to_dict(orient="records") == records
    assert result["summary"]["eligible_not_selected_rows"] == 28


def test_bad_jsonl_contract_rejected(tmp_path):
    target = tmp_path / "bad.jsonl"
    target.write_text('{"gold":NaN}\n')
    with pytest.raises(QualityError):
        load_corrections(target)
    target.write_text('[]\n')
    with pytest.raises(QualityError):
        load_corrections(target)


def test_export_integrity_no_overwrite_and_lock(tmp_path):
    result = prepare([row()])
    target = tmp_path / "v1"
    corrections = tmp_path / "corrections.jsonl"
    corrections.write_text("")
    manifest = export_dataset(result, target, cfg={"seed": 42}, corrections_path=corrections)
    assert manifest["corrections_file_sha256"] == sha256(b"").hexdigest()
    for item in manifest["files"]:
        data = (target / item["path"]).read_bytes()
        assert item["sha256"] == sha256(data).hexdigest() and item["size_bytes"] == len(data)
    with pytest.raises(QualityError, match="exists"):
        export_dataset(result, target, cfg={})
    assert (target / "dataset.jsonl").exists()
    lock = tmp_path / ".v2.lock"
    lock.write_text("busy")
    with pytest.raises(QualityError, match="lock"):
        export_dataset(result, tmp_path / "v2", cfg={})
    assert lock.read_text() == "busy"
    with pytest.raises(QualityError, match="never"):
        export_dataset(result, tmp_path / "dataset.jsonl", cfg={})


def test_external_race_does_not_overwrite_even_empty_directory(tmp_path, monkeypatch):
    import src.data_quality as module
    result = prepare([row()])
    target = tmp_path / "raced"
    original = module._rename_exclusive
    def racing(source, destination):
        destination.mkdir()
        original(source, destination)
    monkeypatch.setattr(module, "_rename_exclusive", racing)
    with pytest.raises(QualityError, match="appeared"):
        export_dataset(result, target, cfg={})
    assert target.is_dir() and list(target.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["raced"]


def test_permuted_display_order_same_labels_and_values_share_group():
    first = row("a", question="Find x\nA. 2\nB. 3\nC. 4", choices=[{"label": "A", "text": "2"}, {"label": "B", "text": "3"}, {"label": "C", "text": "4"}])
    second = row("b", question="Find x\nA. 2\nC. 4\nB. 3", choices=[{"label": "A", "text": "2"}, {"label": "C", "text": "4"}, {"label": "B", "text": "3"}])
    result = prepare([first, second])
    assert result["dataset"]["group_id"].nunique() == 1 and result["dataset"]["split"].nunique() == 1
    assert result["duplicates"].empty


def test_shared_verifier_detects_tamper_and_accounting_even_with_updated_file_hash(tmp_path):
    from src.data_quality import verify_dataset_version
    result = prepare([row("a"), row("b", question="another")])
    target = tmp_path / "v1"
    export_dataset(result, target, cfg={})
    checked = verify_dataset_version(target)
    assert checked["status"] == "PASS" and checked["files_verified"] == 10
    dataset = target / "dataset.jsonl"
    dataset.write_text("")
    with pytest.raises(QualityError, match="integrity"):
        verify_dataset_version(target)
    manifest_path = target / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for item in manifest["files"]:
        if item["path"] == "dataset.jsonl":
            item.update(size_bytes=0, sha256=sha256(b"").hexdigest())
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(QualityError, match="subset"):
        verify_dataset_version(target)


def test_relabelled_same_problem_seed44_cannot_leak_and_compares_selected_content():
    first = row("a")
    second = row("b", question="Tính 1 + 1\nA. 3\nB. 2", choices=[{"label": "A", "text": "3"}, {"label": "B", "text": "2"}], gold="B")
    unrelated = [row(f"unrelated-{i}", question=f"Unique unrelated {i}") for i in range(30)]
    result = prepare([first, second, *unrelated], seed=44)
    pair = result["dataset"].set_index("id").loc[["a", "b"]]
    assert pair["group_id"].nunique() == 1 and pair["split"].nunique() == 1
    assert result["summary"]["conflict_groups"] == 0
    assert result["duplicates"].empty
    # Same letter now selecting different values is an actual gold conflict.
    second["gold"] = "A"
    second["content_sha256"] = content_hash(second)
    conflict = prepare([first, second, *unrelated], seed=44)
    assert set(conflict["quarantine"]["id"]) == {"a", "b"}


def test_corrected_numeric_gold_cannot_extract_a_number_from_text():
    r = row(answer_type="number", choices=[], gold="12")
    with pytest.raises(QualityError, match="numeric gold"):
        apply_corrections(pd.DataFrame([r]), [decision(r, before={"gold": "12"}, after={"gold": "12 apples"})])
    fixed, _ = apply_corrections(pd.DataFrame([r]), [decision(r, before={"gold": "12"}, after={"gold": "-3/5"})])
    assert fixed.iloc[0]["gold"] == "-3/5"
