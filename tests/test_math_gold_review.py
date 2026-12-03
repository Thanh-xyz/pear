"""Reproducibility, answer hiding, stale-evidence and no-overwrite contracts."""
from copy import deepcopy
import json

import pandas as pd
import pytest

from scripts.review_math_gold import main
from src.data_adapters import content_hash
from src.math_gold_review import LEVELS, TOPICS, records_jsonl, select_math_gold_sample, validate_blind_solutions


def fixture_frame():
    rows = []
    for level in LEVELS:
        for topic in TOPICS:
            for split in ("train", "val", "test"):
                for duplicate in range(2):
                    rid = f"{level}-{topic}-{split}-{duplicate}"
                    row = {"id": rid, "source": "math_vi", "source_revision": "a"*40,
                           "content_sha256": "", "group_id": rid, "level": level,
                           "source_config": topic, "split": split, "question": "Tính 1+1",
                           "question_en": "Compute 1+1", "review_status": "not_reviewed",
                           "gold": "2", "gold_raw": "SECRET_GOLD", "explanation": "SECRET_SOLUTION",
                           "question_raw": "raw", "choices": [], "answer_type": "expr",
                           "status": "eligible", "selected": True, "language": "vi"}
                    row["content_sha256"] = content_hash(row)
                    rows.append(row)
    return pd.DataFrame(rows)


def solutions_for(sample):
    return pd.DataFrame([{"id": r["id"], "content_sha256": r["content_sha256"],
                          "derived_answer": "2", "derivation": "1+1=2", "cross_check": "2-1=1",
                          "gold_seen": False, "review_method": "assistant_session_not_independent"}
                         for r in sample.to_dict("records")])


def test_sample_reproducible_order_independent_balanced_and_answer_hidden():
    frame = fixture_frame()
    snapshot = deepcopy(frame.to_dict("records"))
    sample = select_math_gold_sample(frame, seed=42)
    pd.testing.assert_frame_equal(sample, select_math_gold_sample(frame.sample(frac=1, random_state=9), seed=42))
    assert len(sample) == sample.id.nunique() == sample.group_id.nunique() == 28
    assert sample.level.value_counts().to_dict() == {2: 7, 3: 7, 4: 7, 5: 7}
    assert set(sample.source_config.value_counts()) == {4}
    assert sample.split.value_counts().to_dict() == {"train": 10, "val": 9, "test": 9}
    assert sample.review_status.eq("not_reviewed").all()
    assert not ({"gold", "gold_raw", "explanation", "question_raw"} & set(sample.columns))
    assert "SECRET" not in records_jsonl(sample)
    assert frame.to_dict("records") == snapshot


def test_exclude_or_reviewed_rows_not_reselected_and_seed_changes_sample():
    frame = fixture_frame()
    sample = select_math_gold_sample(frame, seed=42)
    excluded = [sample.id.iloc[0]]
    assert not set(excluded) & set(select_math_gold_sample(frame, seed=42, excluded_ids=excluded).id)
    frame.loc[frame.id.isin(sample.id), "review_status"] = "assistant_reviewed"
    assert not set(sample.id) & set(select_math_gold_sample(frame, seed=42).id)
    assert not sample.equals(select_math_gold_sample(fixture_frame(), seed=43))


@pytest.mark.parametrize("offset,first_split", [(1, "val"), (2, "test")])
def test_explicit_split_rotation_preserves_coverage_and_no_implicit_fallback(offset, first_split):
    frame = fixture_frame()
    # Batch 1 exhausted the sole level4/geometry/val row in the real dataset.
    frame = frame.loc[~(frame.level.eq(4) & frame.source_config.eq("geometry") & frame.split.eq("val"))]
    with pytest.raises(ValueError, match="Missing fresh stratum: 4/geometry/val"):
        select_math_gold_sample(frame, seed=42)
    sample = select_math_gold_sample(frame, seed=42, split_offset=offset)
    assert len(sample) == sample.id.nunique() == 28
    assert sample.iloc[0]["split"] == first_split
    assert sample.split.value_counts().to_dict() == {first_split: 10, **{s: 9 for s in ("train", "val", "test") if s != first_split}}
    assert set(sample.level.value_counts()) == {7} and set(sample.source_config.value_counts()) == {4}


@pytest.mark.parametrize("offset", [-1, 3, True, 1.5, "1"])
def test_invalid_split_offset_rejected(offset):
    with pytest.raises(ValueError, match="Split offset"):
        select_math_gold_sample(fixture_frame(), seed=42, split_offset=offset)


def test_no_gold_bias_or_input_mutation_when_all_answers_change():
    frame = fixture_frame()
    original = select_math_gold_sample(frame, seed=42)
    frame["gold"] = "-999"
    frame["explanation"] = "New source explanation"
    frame["content_sha256"] = [content_hash(r) for r in frame.to_dict("records")]
    changed = select_math_gold_sample(frame, seed=42)
    assert original.id.tolist() == changed.id.tolist()
    assert not original.content_sha256.equals(changed.content_sha256)


@pytest.mark.parametrize("field,value", [("status", "quarantine"), ("selected", False), ("language", "en")])
def test_missing_usable_stratum_fails_closed(field, value):
    frame = fixture_frame()
    frame.loc[frame.level.eq(2) & frame.source_config.eq("algebra") & frame.split.eq("train"), field] = value
    with pytest.raises(ValueError, match="Missing fresh stratum"):
        select_math_gold_sample(frame, seed=42)


def test_duplicate_groups_stale_hash_and_invalid_seed_rejected():
    frame = fixture_frame()
    with pytest.raises(ValueError, match="Seed"):
        select_math_gold_sample(frame, seed=True)
    with pytest.raises(ValueError, match="Unique IDs"):
        select_math_gold_sample(pd.concat([frame, frame.iloc[:1]]), seed=42)
    frame["content_sha256"] = "stale"
    with pytest.raises(ValueError, match="hash mismatch"):
        select_math_gold_sample(frame, seed=42)
    frame = fixture_frame()
    frame["group_id"] = "one-shared-group"
    with pytest.raises(ValueError, match="Missing fresh stratum"):
        select_math_gold_sample(frame, seed=42)


def test_blind_validation_never_grades_answers():
    sample = select_math_gold_sample(fixture_frame(), seed=42)
    solutions = solutions_for(sample)
    solutions["derived_answer"] = "not mathematically graded here"
    result = validate_blind_solutions(sample, solutions)
    assert result["status"] == "PASS" and not result["grading_performed"]
    assert result["independent_reviewers"] == result["human_reviewers"] == 0


@pytest.mark.parametrize("field,value", [("content_sha256", "stale"), ("gold_seen", True),
                                      ("review_method", "human"), ("derived_answer", 2),
                                      ("derivation", ""), ("cross_check", " ")])
def test_blind_evidence_incomplete_unbound_or_scope_invalid_rejected(field, value):
    sample = select_math_gold_sample(fixture_frame(), seed=42)
    solutions = solutions_for(sample)
    solutions.loc[0, field] = value
    with pytest.raises(ValueError):
        validate_blind_solutions(sample, solutions)


def test_blind_duplicate_or_missing_ids_rejected():
    sample = select_math_gold_sample(fixture_frame(), seed=42)
    solutions = solutions_for(sample)
    for invalid in [solutions.iloc[1:], pd.concat([solutions, solutions.iloc[:1]])]:
        with pytest.raises(ValueError, match="coverage"):
            validate_blind_solutions(sample, invalid)


def test_cli_writes_blind_file_exclusively_and_preserves_numeric_strings(tmp_path):
    source, target = tmp_path/"dataset.jsonl", tmp_path/"sample.jsonl"
    source.write_text(records_jsonl(fixture_frame()))
    args = ["--input", str(source), "--out", str(target), "--seed", "42"]
    assert main(args) == 0
    before = target.read_bytes()
    assert len(before.splitlines()) == 28 and b"SECRET" not in before
    with pytest.raises(FileExistsError):
        main(args)
    assert target.read_bytes() == before
    assert json.loads(records_jsonl(pd.DataFrame([{"id": "0001", "gold": "0012"}])))["gold"] == "0012"
