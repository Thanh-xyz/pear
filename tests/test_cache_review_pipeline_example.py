"""End-to-end wiring checks, not evidence of real semantic-cache quality."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pandas as pd
import pytest

from examples import cache_review_pipeline_offline as example
from eval.cache_pair_review import build_pair_packet, load_pair_packet


def test_pipeline_roundtrip_and_hand_counts(tmp_path):
    result = example.run_example(tmp_path)
    reference = load_pair_packet(tmp_path / "reference_packet.json")
    reviewed = load_pair_packet(tmp_path / "synthetic_review_packet.json")
    assert result["pair_count"] == 2
    assert result["inputs_unchanged"] is True
    assert [c["pair_id"] for c in reference["cases"]] == ["001", "002"]
    assert all(c["base_id"] == "0007" for c in reference["cases"])
    assert all(c["review_status"] == "not_reviewed" for c in reference["cases"])
    assert all(c["review_status"] == "confirmed" for c in reviewed["cases"])
    assert all("not_human" in c["reviewer"] for c in reviewed["cases"])
    assert all(c["provenance"]["review_kind"] == "simulated_not_human"
               for c in reference["cases"])
    assert "Tính" in reference["cases"][0]["base_question"]
    assert r"\frac{6}{2}" in reference["cases"][0]["base_question"]
    for row in result["metrics"]:
        expected = result["hand_expectations"]["guard_on" if row["require_same_numbers"]
                                               else "guard_off"]
        for key, value in expected.items():
            assert row[key] == value
        assert row["total_queries"] == 2
        assert row["n_paraphrase"] == row["n_adversarial"] == 1
        assert row["wrong_entry_hits"] == 0
        assert row["correct_hit_precision_denominator"] == (1 if row["require_same_numbers"] else 2)
    assert len(result["blocked"]) == 5
    assert json.loads((tmp_path / "results.json").read_text(encoding="utf-8")) == result
    with pytest.raises(FileExistsError):
        example.run_example(tmp_path)


@pytest.mark.parametrize("scenario", [
    "unreviewed", "rejected", "stale_content_hash", "stale_embedding_hash",
    "swapped_embedding_pair_id", "rehashed_content_change",
])
def test_invalid_inputs_never_reach_evaluator(monkeypatch, scenario):
    source, reference, reviewed, embeddings = example.build_fixture()
    before = deepcopy((reference, reviewed, embeddings))
    if scenario == "rehashed_content_change":
        # Even rebuilding a self-consistent packet cannot replace trusted content.
        rows = source.to_dict("records")
        rows[0]["query_question"] += " Thay đổi."
        edited = build_pair_packet(rows)
        for case, decision in zip(edited["cases"], reviewed["cases"]):
            for field in ("review_status", "confirmed_label", "reviewer", "comment"):
                case[field] = decision[field]
        vectors = deepcopy(embeddings)
    else:
        edited, vectors = example.invalid_fixture(reference, reviewed, embeddings, scenario)
    invalid_before = deepcopy((edited, vectors))
    evaluator = Mock(side_effect=AssertionError("Evaluator must not be called"))
    monkeypatch.setattr(example, "evaluate_cache_thresholds", evaluator)
    with pytest.raises(ValueError):
        example.evaluate_reviewed(reference, edited, vectors)
    evaluator.assert_not_called()
    assert (reference, reviewed, embeddings) == before
    assert (edited, vectors) == invalid_before


def test_success_does_not_mutate_inputs():
    source, reference, reviewed, embeddings = example.build_fixture()
    source_before = deepcopy(source)
    before = deepcopy((reference, reviewed, embeddings))
    assert len(example.evaluate_reviewed(reference, reviewed, embeddings)) == 2
    pd.testing.assert_frame_equal(source, source_before)
    assert (reference, reviewed, embeddings) == before


@pytest.mark.parametrize("keep,missing_metric", [
    ("002", "correct_hit_precision"), ("001", "false_hit_rate"),
])
def test_zero_denominators_remain_null(keep, missing_metric):
    source, _, _, _ = example.build_fixture()
    reference = build_pair_packet(source[source["pair_id"] == keep])
    reviewed = deepcopy(reference)
    case = reviewed["cases"][0]
    case.update(review_status="confirmed", confirmed_label=case["proposed_label"],
                reviewer="synthetic_not_human", comment="Fixture only")
    embeddings = {keep: {"content_hash": case["content_hash"],
                         "base_embedding": [1, 0], "query_embedding": [1, 0]}}
    row, = example.evaluate_reviewed(reference, reviewed, embeddings, guards=(True,))
    assert row[missing_metric] is None
    assert json.loads(json.dumps(row))[missing_metric] is None
    if keep == "002":
        assert row["correct_hit_precision_denominator"] == 0


def test_import_safe_and_cli_requires_explicit_output(tmp_path):
    root = str(Path(__file__).resolve().parents[1])
    code = (f"import sys; sys.path.insert(0, {root!r}); "
            "import examples.cache_review_pipeline_offline")
    completed = subprocess.run([sys.executable, "-B", "-c", code], cwd=tmp_path,
                               capture_output=True, text=True, check=True)
    assert completed.stdout == completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    script = str(Path(root) / "examples/cache_review_pipeline_offline.py")
    completed = subprocess.run([sys.executable, "-B", script], cwd=tmp_path,
                               capture_output=True, text=True)
    assert completed.returncode == 2
    assert "--output-dir" in completed.stderr
    assert list(tmp_path.iterdir()) == []
