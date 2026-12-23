"""Synthetic completion fixtures only; no actual manual review is asserted."""
import copy

import pandas as pd
import pytest

import eval.review_completion as completion
from eval.error_review import build_review_packet, export_review_packet, load_review_packet


def packet():
    return build_review_packet([
        {"id": "0001", "question": r"$x^2 + \alpha ≠ 0$", "source": "NA", "predicted_tier": 0, "label": 2},
        {"id": "0002", "question": "Synthetic", "source": None, "predicted_tier": 0, "label": 1},
        {"id": "0003", "question": "Synthetic", "source": "", "predicted_tier": 2, "label": 0},
    ])


def test_partial_shortfall_pending_and_no_mutation(tmp_path):
    reference = packet()
    edited = copy.deepcopy(reference)
    by_id = {case["id"]: case for case in edited["cases"]}
    by_id["0001"].update(review_status="reviewed", reviewer="model-or-person", comment="fixture, not a math verdict")
    by_id["0002"].update(reviewer="model-or-person", comment="reviewed correct change gold 2")
    before = copy.deepcopy((reference, edited))
    result = completion.summarize_review_completion(reference, edited)
    assert (reference, edited) == before
    assert result["n_input"] == 3
    assert (result["n_selected"], result["n_reviewed"], result["n_not_reviewed"]) == (3, 1, 2)
    routes = result["by_route"].set_index("route")
    under = routes.loc["under_route"]
    assert [under[k] for k in ("available", "requested", "selected", "shortfall", "reviewed", "not_reviewed")] == [2, 30, 2, 28, 1, 1]
    assert under["coverage"] == .5
    assert under["completion_requested"] == 1 / 30
    assert routes.loc["over_route", "shortfall"] == 19
    assert set(result["pending"]["id"]) == {"0002", "0003"}
    hashes = {case["id"]: case["source_hash"] for case in reference["cases"]}
    assert all(row.source_hash == hashes[row.id] for row in result["pending"].itertuples())
    assert set(result["by_source"]["source"]) == {"NA", completion.UNKNOWN}
    reviewers = result["by_reviewer"].set_index(["route", "reviewer"])
    assert reviewers.loc[("under_route", "model-or-person"), "not_reviewed"] == 1
    assert ("over_route", completion.UNKNOWN) in reviewers.index
    assert "human" not in str(result.keys()) and "gold" not in str(result.keys())
    path = export_review_packet(edited, tmp_path / "edited.csv")
    loaded_result = completion.summarize_review_completion(reference, load_review_packet(path))
    pd.testing.assert_frame_equal(result["pending"], loaded_result["pending"])


@pytest.mark.parametrize("n_under,n_over", [(30, 20), (0, 0)])
def test_empty_and_zero_denominators(n_under, n_over):
    reference = build_review_packet([], n_under=n_under, n_over=n_over)
    result = completion.summarize_review_completion(reference, copy.deepcopy(reference))
    assert result["n_input"] == result["n_selected"] == result["n_reviewed"] == 0
    assert result["by_route"]["shortfall"].tolist() == [n_under, n_over]
    assert result["by_route"]["coverage"].tolist() == [None, None]
    assert result["by_route"]["completion_requested"].tolist() == ([0, 0] if n_under else [None, None])
    for key in ("by_source", "by_reviewer", "by_source_reviewer", "pending"):
        assert result[key].empty and len(result[key].columns) > 0


@pytest.mark.parametrize("field,value", [
    ("question", "changed"), ("source_payload", {}), ("predicted_tier", 1),
    ("label", "0"), ("source_hash", "0" * 64), ("source", "changed"),
])
def test_refuse_changed_evidence(field, value):
    reference = packet()
    edited = copy.deepcopy(reference)
    edited["cases"][0][field] = value
    with pytest.raises(ValueError):
        completion.summarize_review_completion(reference, edited)


def test_resealed_evidence_and_forged_metadata():
    reference = packet()
    edited = copy.deepcopy(reference)
    edited["metadata"]["n_input"] += 1
    with pytest.raises(ValueError):
        completion.summarize_review_completion(reference, edited)
    # Even internally valid alternate evidence/metadata must match reference.
    rows = [copy.deepcopy(case["source_payload"]) for case in reference["cases"]]
    rows[0]["question"] = "resealed changed evidence"
    with pytest.raises(ValueError, match="trusted packet"):
        completion.summarize_review_completion(reference, build_review_packet(rows))
    with pytest.raises(ValueError, match="trusted packet"):
        completion.summarize_review_completion(reference, build_review_packet(rows, n_under=1))


def test_validator_is_first(monkeypatch):
    def reject(reference, edited):
        raise ValueError("validator called first")
    monkeypatch.setattr(completion, "validate_reviews", reject)
    with pytest.raises(ValueError, match="validator called first"):
        completion.summarize_review_completion({}, {})


def test_full_selected_coverage_does_not_hide_shortfall():
    reference = packet()
    edited = copy.deepcopy(reference)
    for case in edited["cases"]:
        case.update(review_status="reviewed", reviewer="synthetic", comment="fixture")
    result = completion.summarize_review_completion(reference, edited)
    assert result["pending"].empty
    assert result["by_route"]["coverage"].tolist() == [1, 1]
    assert result["by_route"]["completion_requested"].tolist() == [2 / 30, 1 / 20]


def test_nonerror_input_is_not_selected():
    reference = build_review_packet([{"id": "0000", "question": "synthetic", "predicted_tier": 1, "label": 1}])
    result = completion.summarize_review_completion(reference, reference)
    assert result["n_input"] == 1 and result["n_selected"] == 0
