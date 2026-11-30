"""Hash-bound translation acceptance, source preservation and offline selection."""
from copy import deepcopy
import json

import pandas as pd
import pytest

from src.data_adapters import normalize_row
from src.math_translation import (TranslationError, accepted_translations, choose_batch, create_batch,
                                  digest, ingest_translations, make_translation, quality_flags,
                                  read_records, validate_batch, validate_records)


def source_row(i=0):
    return normalize_row("math_vi", {"_original_split": "train", "_source_config": "algebra",
        "_source_revision": "a" * 40, "_raw_row_index": i, "_raw_id": str(i),
        "problem": "Find $x+2$ with 2 sides.", "solution": r"Thus $\boxed{4}$", "level": "Level 2"},
        manifest_sha256="b" * 64)


def item(i=0, level=2, subject="algebra"):
    row = source_row(i)
    return {"id": row["id"], "problem_en": row["question"], "gold": row["gold"], "level": level,
        "type": subject, "source_revision": row["source_revision"], "source_config": subject,
        "original_split": "train", "raw_row_index": i, "raw_id": str(i), "manifest_sha256": row["manifest_sha256"],
        "source_content_sha256": row["content_sha256"], "review_status": "not_reviewed"}


def fixture():
    batch = create_batch([item()], 1, {"model": "fake"})
    record = make_translation(batch["items"][0], {"model": "fake", "text": "Tính $x+2$ với 2 cạnh.",
        "error": None, "finish_reason": "STOP", "input_tokens": 11, "output_tokens": 12,
        "cost_usd": None}, batch)
    review = {k: record[k] for k in ("id", "translation_sha256", "source_content_sha256", "batch_sha256")}
    review.update(verdict="accept", reason="Wording reviewed", evidence="Same conditions, numbers and LaTeX",
                  review_method="assistant_translation_review")
    return batch, record, review


def test_representative_batch_is_stable_balanced_and_covers_seven_subjects():
    pool = [item(lv * 100 + j, lv, f"subject{j % 7}") for lv in range(2, 6) for j in range(14)]
    result = choose_batch(pool, 20, 42)
    assert result == choose_batch(list(reversed(pool)), 20, 42)
    assert pd.Series([r["level"] for r in result]).value_counts().to_dict() == {lv: 5 for lv in range(2, 6)}
    assert len({r["source_config"] for r in result}) == 7
    assert all(r["review_status"] == "not_reviewed" for r in result)


@pytest.mark.parametrize("size", [0, -1, 2, True])
def test_invalid_size_fails(size):
    with pytest.raises(TranslationError):
        choose_batch([item()], size)


def test_duplicate_pool_id_fails():
    with pytest.raises(TranslationError):
        choose_batch([item(), item()], 1)


@pytest.mark.parametrize("change", ["prompt", "model", "item"])
def test_manifest_tampering_fails(change):
    batch, _, _ = fixture()
    if change == "prompt": batch["prompt_sha256"] = "c" * 64
    elif change == "model": batch["model_spec"]["model"] = "other"
    else: batch["items"][0]["gold"] = "5"
    with pytest.raises(TranslationError): validate_batch(batch)


@pytest.mark.parametrize("change", ["text", "source", "model", "batch", "flags"])
def test_record_tampering_fails_even_when_outer_hash_is_recomputed(change):
    batch, record, _ = fixture()
    if change == "text": record["question"] = "Changed"
    elif change == "source": record["source_content_sha256"] = "c" * 64
    elif change == "model": record["response"]["model"] = "other"
    elif change == "batch": record["batch_sha256"] = "c" * 64
    else: record["quality_flags"] = ["invented"]
    record["translation_sha256"] = digest({k: v for k, v in record.items() if k != "translation_sha256"})
    with pytest.raises(TranslationError): validate_records(batch, [record])


def test_resume_accepts_error_then_success_but_not_duplicate_success():
    batch, record, _ = fixture()
    error = make_translation(item(), {"model": "fake", "text": "", "error": "quota"}, batch)
    assert validate_records(batch, [error, record])[record["id"]] == record
    with pytest.raises(TranslationError): validate_records(batch, [record, record])


def test_no_implicit_acceptance_and_stale_review_rejected():
    batch, record, review = fixture()
    assert accepted_translations(batch, [record], []) == {}
    assert len(accepted_translations(batch, [record], [review])) == 1
    review["translation_sha256"] = "c" * 64
    with pytest.raises(TranslationError): accepted_translations(batch, [record], [review])


@pytest.mark.parametrize("text", ["Tính $x+3$ với 2 cạnh.", "Tính $x+2$ với 3 cạnh.", "", "Find $x+2$ with 2 sides."])
def test_mechanical_flags_cannot_be_overridden_by_accept(text):
    batch, _, review = fixture()
    record = make_translation(item(), {"model": "fake", "text": text, "error": None}, batch)
    review["translation_sha256"] = record["translation_sha256"]
    assert record["quality_flags"]
    with pytest.raises(TranslationError): accepted_translations(batch, [record], [review])


def write_bundle(tmp_path, batch, record, review):
    paths = [tmp_path / name for name in ("batch.json", "responses.jsonl", "reviews.jsonl")]
    for path, obj in zip(paths, [batch, record, review]): path.write_text(json.dumps(obj) + "\n")
    return paths


def test_ingest_requires_explicit_review_preserves_source_gold_and_review_scope(tmp_path):
    batch, record, review = fixture()
    paths = write_bundle(tmp_path, batch, record, review)
    raw = source_row(); original = deepcopy(raw)
    out, _, inputs = ingest_translations(pd.DataFrame([raw]), pd.DataFrame(), *paths)
    row = out.iloc[0]
    assert raw == original and row["gold"] == original["gold"]
    assert row["question_en"] == original["question"] and row["question"] == record["question"]
    assert row["language"] == "vi" and row["status"] == "eligible"
    assert row["review_status"] == "not_reviewed" and row["translation_review_status"] == "assistant_reviewed"
    assert inputs["accepted_rows"] == 1 and inputs["reviews"]["sha256"]


@pytest.mark.parametrize("case", ["hash", "quarantine", "missing_file", "duplicate_review", "tampered_content"])
def test_ingest_fails_closed(case, tmp_path):
    batch, record, review = fixture(); paths = write_bundle(tmp_path, batch, record, review); raw = source_row()
    if case == "hash": raw["content_sha256"] = "c" * 64
    elif case == "quarantine": raw["status"] = "quarantine"
    elif case == "missing_file": paths[-1].unlink()
    elif case == "tampered_content": raw["explanation"] = "unbound mutation"
    else: paths[-1].write_text((json.dumps(review) + "\n") * 2)
    with pytest.raises(TranslationError): ingest_translations(pd.DataFrame([raw]), pd.DataFrame(), *paths)


def test_malformed_jsonl_never_silently_skipped(tmp_path):
    path = tmp_path / "records.jsonl"; path.write_text('{"x":1}\n{"x":')
    with pytest.raises(TranslationError): read_records(path)


def test_math_markup_handles_display_and_inline_forms():
    assert quality_flags(r"Find \(x^2\) and \[3\].", r"Tính \(x^2\) và \[3\].") == []


def test_accepted_translation_flows_through_grouped_build_and_export(tmp_path):
    from src.data_quality import export_dataset, prepare_dataset, verify_dataset_version
    from tests.test_data_quality import row as vi_row
    batch, record, review = fixture()
    paths = write_bundle(tmp_path, batch, record, review)
    staging, findings, inputs = ingest_translations(pd.DataFrame([source_row(), vi_row()]), pd.DataFrame(columns=["id"]), *paths)
    bundle = prepare_dataset(staging, findings, [], source_quotas={"vimathqa": None, "math_vi": 900},
                             split_ratios={"train": .67, "val": .165, "test": .165}, seed=42)
    bundle["translation_inputs"] = inputs
    assert bundle["summary"]["accepted_math_translations"] == 1
    assert bundle["summary"]["quotas"]["math_vi"]["selected"] == 1
    assert bundle["summary"]["quotas"]["math_vi"]["delta"] == -899
    target = tmp_path / "dataset-version"
    export_dataset(bundle, target, cfg={"seed": 42})
    checked = verify_dataset_version(target)
    assert checked["summary"]["selected_rows"] == 2
    assert checked["manifest"]["translation_inputs"]["accepted_rows"] == 1
