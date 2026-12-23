"""Synthetic provenance fixtures only; none represent human review."""
from copy import deepcopy
import json

import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import (
    agreement_records, build_tutor_review_packet, compute_packet_agreement,
    export_packet_scoring_sheet, export_tutor_review_packet,
    load_tutor_review_packet, validate_tutor_review_packet,
)


def packet():
    return build_tutor_review_packet([
        {"id": "001", "config": "C3", "mode": mode,
         "question": r"Tính $x^2+\frac{1}{2}$ với x ∈ ℝ?",
         "response": f"Gợi ý tiếng Việt — {mode}: $α ≥ 0$"}
        for mode in ("full", "hint")], rubric_version="week05-v1")


def ratings(p, kind="fixture"):
    return [{**{k: i["payload"][k] for k in ("config", "id", "mode")},
             "payload_hash": i["payload_hash"], "reviewer_kind": kind,
             "review_status": "reviewed", "reviewer": "synthetic-test-only",
             "scores": dict.fromkeys(RUBRIC_CRITERIA, 3)} for i in p["items"]]


def test_modes_strings_unicode_roundtrip_and_blank_sheet(tmp_path):
    p = packet()
    assert validate_tutor_review_packet(p) == {"n_rows": 2, "n_reviewed": 0, "n_not_reviewed": 2}
    assert len({i["payload_hash"] for i in p["items"]}) == 2
    path = export_tutor_review_packet(p, tmp_path / "packet.json")
    assert load_tutor_review_packet(path) == p
    assert "tiếng Việt" in path.read_text()
    with pytest.raises(FileExistsError):
        export_tutor_review_packet(p, path)
    for suffix in ("jsonl", "csv"):
        sheet = export_packet_scoring_sheet(p, tmp_path / f"sheet.{suffix}", config="C3")
        assert "001" in sheet.read_text()
        with pytest.raises(FileExistsError):
            export_packet_scoring_sheet(p, sheet, config="C3")
        if suffix == "jsonl":
            rows = [json.loads(line) for line in sheet.read_text().splitlines()]
            assert {r["mode"] for r in rows} == {"full", "hint"}
            assert all(r[c] is None for r in rows for c in RUBRIC_CRITERIA)


@pytest.mark.parametrize("field,value", [
    ("response", "edited"), ("question", "edited"), ("mode", "hint"),
    ("rubric_version", "v2"), ("config", "C2"), ("id", "1"), ("rubric", {})])
def test_tampering(field, value):
    p = packet()
    p["items"][0]["payload"][field] = value
    with pytest.raises(ValueError):
        validate_tutor_review_packet(p)


def test_rehashed_replacement_requires_trusted_reference():
    p = packet()
    samples = [deepcopy(i["payload"]) for i in p["items"]]
    samples[0]["response"] = "changed and re-exported"
    replacement = build_tutor_review_packet(samples, rubric_version="week05-v1")
    with pytest.raises(ValueError, match="trusted reference"):
        validate_tutor_review_packet(replacement, reference=p)


def test_duplicate_invalid_id_and_no_automatic_review():
    p = packet()
    sample = p["items"][0]["payload"]
    with pytest.raises(ValueError, match="Duplicate"):
        build_tutor_review_packet([sample, sample], rubric_version="v1")
    with pytest.raises(ValueError, match="id"):
        build_tutor_review_packet([{**sample, "id": 1}], rubric_version="v1")
    for field, value in (("review_status", "human_reviewed"), ("scores", {})):
        changed = deepcopy(p)
        changed["items"][0][field] = value
        with pytest.raises(ValueError):
            validate_tutor_review_packet(changed)
    r = ratings(p)
    assert len(agreement_records(p, r[::-1], config="C3", reviewer_kind="fixture")) == 2
    with pytest.raises(ValueError, match="reviewer_kind"):
        compute_packet_agreement(p, r, r, config="C3")


@pytest.mark.parametrize("change", ["hash", "mode", "config", "missing", "duplicate", "status", "score"])
def test_rating_provenance_rejected(change):
    p = packet()
    r = ratings(p)
    if change == "hash":
        r[0]["payload_hash"] = "bad"
    elif change in ("mode", "config"):
        r[0][change] = "wrong"
    elif change == "missing":
        r.pop()
    elif change == "duplicate":
        r.append(deepcopy(r[0]))
    elif change == "status":
        r[0]["review_status"] = "not_reviewed"
    else:
        r[0]["scores"].pop("clarity")
    with pytest.raises(ValueError):
        agreement_records(p, r, config="C3", reviewer_kind="fixture")


def test_adapter_reuses_identity_agreement_without_mutation(monkeypatch):
    import eval.tutor_review_packet as module
    p = packet()
    h, j = ratings(p), ratings(p)
    before = deepcopy((p, h, j))
    seen = []

    def spy(human, judge):
        seen.append((human, judge))
        return {"delegated": True}

    monkeypatch.setattr(module, "compute_judge_agreement", spy)
    # Test role assertions only, never claim these fixtures are human-reviewed.
    for r in h:
        r["reviewer_kind"] = "human"
    for r in j:
        r["reviewer_kind"] = "judge"
    asserted = deepcopy((p, h, j))
    assert compute_packet_agreement(p, h, j[::-1], config="C3") == {"delegated": True}
    assert seen[0][0][0]["id"] == "001"
    assert seen[0][1][0]["mode"] == "hint"
    assert (p, h, j) == asserted
    assert p == before[0]


def test_multiple_configs_must_be_selected_explicitly():
    p = packet()
    samples = [i["payload"] for i in p["items"]]
    p = build_tutor_review_packet(samples + [{**s, "config": "C2"} for s in samples], rubric_version="v1")
    assert validate_tutor_review_packet(p)["n_rows"] == 4
    r = ratings(p)
    with pytest.raises(ValueError):
        agreement_records(p, r, config="C3", reviewer_kind="fixture")
    assert len(agreement_records(p, [x for x in r if x["config"] == "C2"],
                                 config="C2", reviewer_kind="fixture")) == 2


def test_fixture_records_with_real_agreement_api():
    from eval.chain_eval import compute_judge_agreement
    p = packet()
    r = ratings(p)
    before = deepcopy((p, r))
    left = agreement_records(p, r, config="C3", reviewer_kind="fixture")
    right = agreement_records(p, r[::-1], config="C3", reviewer_kind="fixture")
    result = compute_judge_agreement(left, right)
    assert result["n_samples"] == 2
    assert result["overall"]["exact_agreement"] == 1.0
    assert (p, r) == before
