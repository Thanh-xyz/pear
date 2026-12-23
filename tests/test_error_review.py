"""Synthetic evidence-only tests: no real held-out responses or API calls."""
import copy
import json

import numpy as np
import pandas as pd
import pytest

from eval.error_analysis import sample_error_cases
from eval.error_review import (
    build_review_packet, export_review_packet, load_review_packet,
    validate_review_packet, validate_reviews,
)
from examples.error_review_offline import run_example


@pytest.fixture
def rows():
    return [{"id": f"{i:04}", "question": 'Tiếng Việt, "toán"\n$x^2 + \\alpha$ ≠ 0',
             "source": "NA", "split": "fixture", "group_id": f"g{i}",
             "predicted_tier": 0 if i < 40 else 2, "label": 2 if i < 40 else 0,
             "review_status": "reviewed", "comment": "old", "extra": {"ids": ["001"]}}
            for i in range(70)]


def test_default_sampling_reuses_sampler_deterministic_and_no_mutation(rows):
    before = copy.deepcopy(rows)
    packet = build_review_packet(rows)
    assert packet == build_review_packet(rows)
    assert packet == build_review_packet(pd.DataFrame(rows))
    assert rows == before
    samples = sample_error_cases(rows)
    assert [r["id"] for r in packet["cases"]] == [r["id"] for route in samples for r in samples[route]]
    assert packet["metadata"]["available"] == {"under_route": 40, "over_route": 30}
    assert packet["metadata"]["selected"] == {"under_route": 30, "over_route": 20}
    assert validate_review_packet(packet) == {"n_rows": 50, "n_reviewed": 0, "n_not_reviewed": 50}
    assert all(r["comment"] == r["reviewer"] == "" and isinstance(r["label"], str) for r in packet["cases"])
    assert packet["packet_hash"] != build_review_packet(rows, seed=43)["packet_hash"]
    packet["cases"][0]["source_payload"]["extra"]["ids"].append("mutated")
    assert rows == before


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
@pytest.mark.parametrize("size", [0, 1, 70])
def test_roundtrip_and_shortages(rows, tmp_path, suffix, size):
    packet = build_review_packet(rows[:size])
    path = export_review_packet(packet, tmp_path / f"packet.{suffix}")
    loaded = load_review_packet(path)
    assert loaded == packet
    assert packet["metadata"]["shortfall"]["under_route"] == max(0, 30 - min(size, 40))
    if size:
        assert loaded["cases"][0]["id"].startswith("00")
        assert loaded["cases"][0]["source"] == "NA"
        assert "\\alpha" in loaded["cases"][0]["question"]
    with pytest.raises(FileExistsError):
        export_review_packet(packet, path)


@pytest.mark.parametrize("change", [
    {"id": 1}, {"id": ""}, {"question": None}, {"question": " "},
])
def test_bad_identity(rows, change):
    rows[0].update(change)
    with pytest.raises(ValueError):
        build_review_packet(rows)


@pytest.mark.parametrize("key", ["id", "question", "predicted_tier", "label"])
def test_missing_identity(rows, key):
    del rows[0][key]
    with pytest.raises(ValueError):
        build_review_packet(rows)


def test_duplicate_ids_even_outside_sample(rows):
    rows[-1]["id"] = rows[0]["id"]
    with pytest.raises(ValueError, match="Duplicate"):
        build_review_packet(rows, n_under=0, n_over=0)


@pytest.mark.parametrize("field,value", [
    ("id", "9999"), ("question", "silently changed"), ("predicted_tier", 1),
    ("label", "1"), ("source_hash", "0" * 64), ("source", "changed"),
    ("split", "changed"), ("group_id", "changed"), ("route", "over_route"),
])
def test_tampering(rows, field, value):
    packet = build_review_packet(rows)
    edited = copy.deepcopy(packet)
    edited["cases"][0][field] = value
    with pytest.raises(ValueError):
        validate_reviews(packet, edited)


def test_payload_and_packet_hash_tampering(rows):
    packet = build_review_packet(rows)
    edited = copy.deepcopy(packet)
    edited["cases"][0]["source_payload"]["extra"]["ids"] = []
    with pytest.raises(ValueError):
        validate_review_packet(edited)
    edited = copy.deepcopy(packet)
    edited["packet_hash"] = "wrong"
    with pytest.raises(ValueError):
        validate_review_packet(edited)
    with pytest.raises(ValueError):
        validate_reviews(packet, build_review_packet(rows, seed=43))
    edited = copy.deepcopy(packet)
    edited["cases"].pop()
    with pytest.raises(ValueError):
        validate_reviews(packet, edited)


@pytest.mark.parametrize("suffix", ["csv", "jsonl"])
def test_explicit_reviews_only_and_no_application(rows, tmp_path, suffix):
    packet = build_review_packet(rows)
    before = copy.deepcopy(packet)
    edited = copy.deepcopy(packet)
    case = edited["cases"][0]
    case.update(reviewer="Người xem", comment="Ghi chú; đề xuất không tự áp nhãn 1")
    assert validate_reviews(packet, edited)["n_reviewed"] == 0
    case["review_status"] = "reviewed"
    assert validate_reviews(packet, edited)["n_reviewed"] == 1
    loaded = load_review_packet(export_review_packet(edited, tmp_path / f"review.{suffix}"))
    assert validate_reviews(packet, loaded)["n_reviewed"] == 1
    assert loaded["cases"][0]["label"] == case["label"] == packet["cases"][0]["label"]
    assert packet == before


@pytest.mark.parametrize("changes", [
    {"review_status": "reviewed"}, {"review_status": "approved"},
    {"review_status": True}, {"reviewer": None}, {"comment": 4},
    {"review_status": "reviewed", "reviewer": "x", "comment": " "},
    {"applied_label": "1"},
])
def test_invalid_reviews(rows, changes):
    packet = build_review_packet(rows)
    packet["cases"][0].update(changes)
    with pytest.raises(ValueError):
        validate_review_packet(packet)


def test_duplicate_cases(rows):
    packet = build_review_packet(rows)
    packet["cases"][1] = copy.deepcopy(packet["cases"][0])
    with pytest.raises(ValueError, match="Duplicate"):
        validate_review_packet(packet)


def test_numpy_source_and_key_order_hash(rows):
    rows = rows[:1]
    rows[0]["predicted_tier"] = np.int64(0)
    packet = build_review_packet(rows)
    reordered = [{k: row[k] for k in reversed(row)} for row in rows]
    assert packet == build_review_packet(reordered)


@pytest.mark.parametrize("params", [{"n_under": -1}, {"n_over": True}, {"seed": True}, {"seed": -1}])
def test_bad_sampling(rows, params):
    with pytest.raises(ValueError):
        build_review_packet(rows, **params)


def test_synthetic_example(tmp_path):
    summary = run_example(tmp_path / "synthetic")
    assert summary["synthetic_only"] is True
    assert summary["metadata"]["shortfall"] == {"under_route": 29, "over_route": 19}
    assert summary["simulated_review"]["n_reviewed"] == 1


def test_file_tamper(rows, tmp_path):
    path = export_review_packet(build_review_packet(rows), tmp_path / "packet.jsonl")
    lines = path.read_text(encoding="utf-8").splitlines()
    case = json.loads(lines[1])
    case["question"] = "modified"
    lines[1] = json.dumps(case)
    path.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError):
        load_review_packet(path)
