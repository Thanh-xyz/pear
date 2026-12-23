"""Synthetic fixtures, never evidence of human review."""
from copy import deepcopy
import json

import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import _hash, agreement_records, build_tutor_review_packet
from eval.tutor_blind_review import (
    build_blind_review, export_blind_mapping, export_blind_sheet,
    import_blind_ratings, validate_blind_mapping,
)


def fixture():
    packet = build_tutor_review_packet([
        {"config": config, "id": config + "-001", "mode": mode,
         "question": r"Tính $x^2$ — tiếng Việt?", "response": r"Gợi ý: $x ∈ ℝ$."}
        for config in ("secret-model-A", "secret-model-B") for mode in ("full", "hint")
    ], rubric_version="week05-v1")
    return packet


def scored(sheet):
    rows = deepcopy(sheet)
    for n, row in enumerate(rows):
        row.update(review_status="reviewed", reviewer_kind="fixture", reviewer="test-only",
                   scores=dict.fromkeys(RUBRIC_CRITERIA, n % 5 + 1))
    return rows


def test_shuffle_blind_fields_and_immutability():
    p = fixture()
    before = deepcopy(p)
    sheet, mapping = build_blind_review(p, seed=242)
    assert (sheet, mapping) == build_blind_review(p, seed=242)
    assert [e["id"] + e["mode"] for e in mapping["entries"]] != [
        e["id"] + e["mode"] for e in build_blind_review(p, seed=243)[1]["entries"]]
    assert "secret-model" not in json.dumps(sheet)
    assert all(not ({"config", "id", "model", "tier", "payload_hash", "packet_hash"} & r.keys())
               for r in sheet)
    assert all(r["review_status"] == "not_reviewed" and r["reviewer_kind"] is None
               and all(v is None for v in r["scores"].values()) for r in sheet)
    by_key = {(i["payload"]["config"], i["payload"]["id"], i["payload"]["mode"]): i["payload"]
              for i in p["items"]}
    for row, binding in zip(sheet, mapping["entries"]):
        payload = by_key[binding["config"], binding["id"], binding["mode"]]
        for key in ("question", "response", "mode", "rubric", "rubric_version"):
            assert row[key] == payload[key]
    assert p == before


def test_roundtrip_permuted_two_configs_same_id_mode():
    samples = [deepcopy(i["payload"]) for i in fixture()["items"]]
    for sample in samples:
        sample["id"] = "001"
    p = build_tutor_review_packet(samples, rubric_version="week05-v1")
    sheet, mapping = build_blind_review(p, seed=242)
    returned = scored(sheet)
    before = deepcopy((p, mapping, returned))
    ratings = import_blind_ratings(p, mapping, returned[::-1], reviewer_kind="fixture")
    scores = {r["review_id"]: r["scores"] for r in returned}
    bindings = {(b["config"], b["id"], b["mode"]): b for b in mapping["entries"]}
    for rating in ratings:
        binding = bindings[rating["config"], rating["id"], rating["mode"]]
        assert rating["scores"] == scores[binding["review_id"]]
        assert rating["payload_hash"] == binding["payload_hash"]
    for config in ("secret-model-A", "secret-model-B"):
        assert len(agreement_records(p, [r for r in ratings if r["config"] == config],
                                     config=config, reviewer_kind="fixture")) == 2
    assert (p, mapping, returned) == before


@pytest.mark.parametrize("change", ["missing", "duplicate", "unknown", "hash-id", "content",
                                    "mode", "status", "kind", "reviewer", "extra"])
def test_bad_returned_sheet(change):
    p = fixture()
    sheet, mapping = build_blind_review(p, seed=242)
    rows = scored(sheet)
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows.append(deepcopy(rows[0]))
    elif change in {"unknown", "hash-id"}:
        rows[0]["review_id"] = "unknown" if change == "unknown" else []
    elif change == "content":
        rows[0]["response"] += "changed"
    elif change == "mode":
        rows[0]["mode"] = "invalid"
    elif change == "status":
        rows[0]["review_status"] = "not_reviewed"
    elif change == "kind":
        rows[0]["reviewer_kind"] = "human"
    elif change == "reviewer":
        rows[0]["reviewer"] = ""
    else:
        rows[0]["config"] = "leak"
    with pytest.raises(ValueError):
        import_blind_ratings(p, mapping, rows, reviewer_kind="fixture")


@pytest.mark.parametrize("value", [None, True, 0, 6, 3.0, "3", float("nan")])
def test_invalid_scores(value):
    p = fixture()
    sheet, mapping = build_blind_review(p, seed=242)
    rows = scored(sheet)
    rows[0]["scores"][RUBRIC_CRITERIA[0]] = value
    with pytest.raises(ValueError):
        import_blind_ratings(p, mapping, rows, reviewer_kind="fixture")


@pytest.mark.parametrize("field", ["packet_hash", "payload_hash", "config", "id", "mode", "review_id"])
def test_mapping_tampered_even_if_rehashed(field):
    p = fixture()
    _, mapping = build_blind_review(p, seed=242)
    mapping["entries"][0][field] = "bad"
    mapping["mapping_hash"] = _hash({k: v for k, v in mapping.items() if k != "mapping_hash"})
    with pytest.raises(ValueError):
        validate_blind_mapping(p, mapping)


def test_mapping_packet_reference_and_export(tmp_path):
    p = fixture()
    sheet, mapping = build_blind_review(p, seed=242)
    for bad in ({**mapping, "packet_hash": "bad"}, {**mapping, "mapping_hash": "bad"},
                {**mapping, "entries": mapping["entries"][:-1]},
                {**mapping, "entries": [mapping["entries"][0]] * 4}):
        with pytest.raises(ValueError):
            validate_blind_mapping(p, bad)
    with pytest.raises(ValueError, match="reference"):
        validate_blind_mapping(p, mapping, reference=build_blind_review(p, seed=243)[1])
    bad_packet = deepcopy(p)
    bad_packet["items"][0]["payload"]["response"] = "changed"
    with pytest.raises(ValueError):
        build_blind_review(bad_packet, seed=242)
    for exporter, name, expected in ((export_blind_sheet, "public.json", sheet),
                                     (export_blind_mapping, "private.json", mapping)):
        path = exporter(p, mapping, tmp_path / name)
        assert json.loads(path.read_text()) == expected
        with pytest.raises(FileExistsError):
            exporter(p, mapping, path)


def test_example():
    from examples.tutor_blind_review_offline import run_example
    result = run_example()
    assert result["fixture_only"] is True
    assert result["n_rows"] == 4
    assert result["human_judge_agreement"] is None
