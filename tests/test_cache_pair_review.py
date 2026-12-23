"""Synthetic-only packet preparation and review contracts."""
from copy import deepcopy
from dataclasses import asdict
import json

import pandas as pd
import pytest

from eval.cache_eval import evaluate_cache_thresholds, load_cache_eval_pairs
from eval.cache_pair_review import (
    build_pair_packet, validate_pair_packet, validate_pair_reviews,
    export_pair_packet, load_pair_packet, to_cache_eval_pairs,
)


@pytest.fixture
def packet():
    return build_pair_packet(pd.DataFrame([
        dict(pair_id="001", base_id="0007", base_question=r"Tính $-2.50 + \\frac{1}{2}$.",
             query_question=r"Giá trị $-2.50 + \\frac{1}{2}$ là gì?",
             proposed_label="paraphrase", source="synthetic", split="train",
             provenance={"generator": "fixture", "seed": 42}),
        dict(pair_id="002", base_id="0007", base_question=r"Tính $-2.50 + \\frac{1}{2}$.",
             query_question=r"Tính $-3.50 + \\frac{1}{2}$.",
             proposed_label="number_changed", source="synthetic", split="train",
             provenance={"generator": "fixture", "seed": 42}),
    ]))


def confirmed(packet):
    edited = deepcopy(packet)
    for case in edited["cases"]:
        case.update(review_status="confirmed", confirmed_label=case["proposed_label"],
                    reviewer="fixture-reviewer", comment="synthetic test decision only")
    return edited


def vectors(packet):
    return {case["pair_id"]: dict(content_hash=case["content_hash"],
                                 base_embedding=[1, 0], query_embedding=[1, 0])
            for case in packet["cases"]}


def test_roundtrip_default_and_no_overwrite(packet, tmp_path):
    assert validate_pair_packet(packet) == {"rows": 2, "reviewed_rows": 0}
    path = export_pair_packet(packet, tmp_path / "packet.json")
    assert load_pair_packet(path) == packet
    assert packet["cases"][0]["base_id"] == "0007"
    with pytest.raises(FileExistsError):
        export_pair_packet(packet, path)


@pytest.mark.parametrize("field,value", [
    ("pair_id", 1), ("base_id", 7), ("query_question", "changed"),
    ("content_hash", "bad"), ("proposed_label", True), ("provenance", {}),
    ("split", 1), ("review_status", "generated"), ("confirmed_label", "paraphrase"),
])
def test_invalid_cases(packet, field, value):
    packet["cases"][0][field] = value
    with pytest.raises(ValueError):
        validate_pair_packet(packet)


def test_duplicate_ids(packet):
    packet["cases"].append(deepcopy(packet["cases"][0]))
    with pytest.raises(ValueError, match="Duplicate"):
        validate_pair_packet(packet)


def test_recomputed_hash_cannot_hide_text_edit(packet):
    rows = [{key: value for key, value in case.items()
             if key not in {"content_hash", "review_status", "confirmed_label", "reviewer", "comment"}}
            for case in packet["cases"]]
    rows[0]["query_question"] = "silently changed -2.50"
    edited = confirmed(build_pair_packet(rows))
    with pytest.raises(ValueError, match="trusted"):
        validate_pair_reviews(packet, edited)


def test_swapped_review_identity_rejected(packet):
    edited = confirmed(packet)
    edited["cases"][0]["pair_id"], edited["cases"][1]["pair_id"] = "002", "001"
    with pytest.raises(ValueError):
        validate_pair_reviews(packet, edited)


@pytest.mark.parametrize("status", ["not_reviewed", "rejected"])
def test_adapter_requires_confirmation(packet, status):
    edited = confirmed(packet)
    edited["cases"][0].update(review_status=status, confirmed_label=None)
    with pytest.raises(ValueError, match="confirmed"):
        to_cache_eval_pairs(packet, edited, vectors(packet))


@pytest.mark.parametrize("field,value", [("reviewer", ""), ("comment", ""),
                                          ("confirmed_label", None)])
def test_confirmation_requires_evidence(packet, field, value):
    edited = confirmed(packet)
    edited["cases"][0][field] = value
    with pytest.raises(ValueError):
        validate_pair_reviews(packet, edited)


def test_label_review_does_not_mutate_text_or_proposal(packet):
    before = deepcopy(packet)
    edited = confirmed(packet)
    edited["cases"][0]["confirmed_label"] = "number_changed"
    pairs = to_cache_eval_pairs(packet, edited, vectors(packet))
    assert pairs[0].is_paraphrase is False
    assert pairs[0].query_question == packet["cases"][0]["query_question"]
    assert edited["cases"][0]["proposed_label"] == "paraphrase"
    assert packet == before


@pytest.mark.parametrize("change", ["hash", "missing", "dimension", "boolean"])
def test_embedding_binding_and_validation(packet, change):
    entries = vectors(packet)
    if change == "hash":
        entries["001"]["content_hash"] = packet["cases"][1]["content_hash"]
    elif change == "missing":
        del entries["001"]
    elif change == "dimension":
        entries["001"].update(base_embedding=[1, 0, 0], query_embedding=[1, 0, 0])
    else:
        entries["001"]["base_embedding"] = [True, 0]
    with pytest.raises(ValueError):
        to_cache_eval_pairs(packet, confirmed(packet), entries)


def test_adapter_existing_evaluator_and_jsonl_acceptance(packet, tmp_path):
    pairs = to_cache_eval_pairs(packet, confirmed(packet), vectors(packet))
    assert [pair.is_paraphrase for pair in pairs] == [True, False]
    rows = evaluate_cache_thresholds(pairs, thresholds=(0.95,))
    assert rows
    plain = [asdict(pair) for pair in pairs]
    for item in plain:
        for field in ("base_embedding", "query_embedding"):
            item[field] = item[field].tolist()
        assert "pair_id" not in item and "content_hash" not in item
    path = tmp_path / "eval.jsonl"
    path.write_text("\n".join(json.dumps(item) for item in plain), encoding="utf-8")
    assert len(load_cache_eval_pairs(path)) == 2


@pytest.mark.parametrize("payload", ['{"cases": [], "cases": []}', '{"x": NaN}', 'null'])
def test_strict_json(tmp_path, payload):
    path = tmp_path / "bad.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError):
        load_pair_packet(path)


def test_optional_metadata_and_cross_split_rejection():
    row = dict(pair_id="p", base_id="b", base_question="-1.5", query_question="-2.5",
               proposed_label="number_changed", provenance={"origin": "fixture"})
    result = build_pair_packet([row])
    assert result["cases"][0]["split"] is None
    with pytest.raises(ValueError, match="base_id"):
        build_pair_packet([dict(row, split="train"), dict(row, pair_id="q", split="test")])
