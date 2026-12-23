"""Offline contract checks; no timing thresholds or external encoders."""
import json
from hashlib import sha256

import pandas as pd
import pytest

from examples.cache_number_guard_offline import BASES, fixture_cases, run_matrix
from src.cache import extract_number_signature, normalize_math_text


@pytest.fixture(scope="module")
def table():
    return run_matrix()


@pytest.mark.parametrize("case", fixture_cases(), ids=lambda case: case["id"])
def test_metamorphic_contract(case, table):
    row = table.set_index("id").loc[case["id"]]
    assert bool(row.observed_hit) == case["expected_hit"]
    # Legacy example fixtures predate case-preserving exact keys. Identical
    # synthetic embeddings still produce semantic hits for changed case.
    case_changed = case["transformation"] in ("case", "case_whitespace")
    expected_match = "semantic" if case_changed else case["expected_match"]
    assert row.observed_match == expected_match
    if case_changed:
        assert " ".join(case["before"].split()) != " ".join(case["after"].split())
        assert row.similarity == pytest.approx(1.0)
    assert row.before_signature == tuple(case["base_signature"])
    changed = "one_number" in case["transformation"] or not case["guard"]
    if changed:
        assert len(row.before_signature) == len(row.after_signature)
        assert sum(a != b for a, b in zip(row.before_signature, row.after_signature)) == 1
        assert row.similarity > 0.99
        if case["guard"]:
            assert row.returned_answer is None
            assert row.rejection_reason == "number_signature_mismatch"
            assert bool(row.rejected_number_mismatch)
        else:
            assert bool(row.risk_demo)
            assert row.returned_answer == "synthetic-stored-answer:" + case["id"]
    else:
        assert row.before_signature == row.after_signature
        assert not bool(row.rejected_number_mismatch)
        assert row.returned_answer == "synthetic-stored-answer:" + case["id"]
    if expected_match == "exact":
        assert " ".join(case["before"].split()) == " ".join(case["after"].split())
        assert row.normalized_before == row.normalized_after


@pytest.mark.parametrize("family,before,changed,signature", BASES)
def test_normalize_preserves_symbol_spelling(family, before, changed, signature):
    assert normalize_math_text(before) == before.lower()
    assert extract_number_signature(before) == signature
    assert normalize_math_text(changed) == changed.lower()


def test_no_algebraic_equivalence_claim():
    assert extract_number_signature("1/2") != extract_number_signature("0.5")
    assert extract_number_signature("-3") != extract_number_signature("3")
    assert normalize_math_text(r"$\frac{1}{2} ≤ -3 × 4 ÷ 5 ≠ 6$") == r"$\frac{1}{2} ≤ -3 × 4 ÷ 5 ≠ 6$"


def test_artifact_round_trip_and_reproducibility(tmp_path):
    first = run_matrix(tmp_path / "first")
    second = run_matrix(tmp_path / "second")
    pd.testing.assert_frame_equal(first, second)
    assert len(first) == 36
    assert first.id.is_unique
    assert int(first.risk_demo.sum()) == 5
    assert int(first.rejected_number_mismatch.sum()) == 10
    for name in ("fixtures.json", "results.json", "results.csv", "manifest.json"):
        assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()
    manifest = json.loads((tmp_path / "first/manifest.json").read_text(encoding="utf-8"))
    raw = (tmp_path / "first/fixtures.json").read_bytes()
    assert sha256(raw.rstrip(b"\n")).hexdigest() == manifest["fixture_sha256"]
    assert json.loads(raw) == fixture_cases()
    for name, digest in manifest["files"].items():
        assert sha256((tmp_path / "first" / name).read_bytes()).hexdigest() == digest
    assert json.loads((tmp_path / "first/results.json").read_text(encoding="utf-8"))[0]["id"] == first.iloc[0].id
