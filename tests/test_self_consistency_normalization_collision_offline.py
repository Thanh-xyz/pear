from copy import deepcopy
import hashlib
import json

import pytest

from examples.self_consistency_normalization_collision_offline import (
    content_key, fixture, lossy_key, run_example, tables,
)


def test_manifest_and_no_mutation():
    before = deepcopy(fixture())
    result = run_example()
    assert fixture() == before == result["manifest"]["cases"]
    assert result == run_example()
    assert result["fixture_sha256"] == hashlib.sha256(json.dumps(
        result["manifest"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert all(isinstance(c["id"], str) and c["provenance"] and
               c["review_status"] == "not_reviewed" for c in before)


@pytest.mark.parametrize("ident", ["negative", "fraction", "solution-set"])
def test_same_votes_collision_only_flip(ident):
    result = run_example()
    decisions = {d["mode"]: d for d in result["decisions"] if d["id"] == ident}
    safe, unsafe = decisions["preserving"], decisions["lossy"]
    assert (safe["max_votes"], safe["decision"]) == (1, "escalate")
    assert (unsafe["max_votes"], unsafe["decision"]) == (2, "accept")
    assert unsafe["collision_in_winner"] and not unsafe["genuine_agreement"]
    assert unsafe["reference_match"] is None
    modes = [[(r["vote_id"], r["raw_response"], r["reference"], r["k"], r["min_votes"])
              for r in result["votes"] if r["id"] == ident and r["mode"] == mode]
             for mode in ("preserving", "lossy")]
    assert modes[0] == modes[1]
    collision, = [c for c in result["collisions"] if c["id"] == ident]
    assert collision["mode"] == "lossy" and collision["vote_ids"] == ["1", "2"]
    assert collision["distinct_content_keys"] == 2


def test_controls_and_tables():
    result = run_example()
    for ident, correct in (("whitespace", True), ("genuine-wrong", False)):
        rows = [d for d in result["decisions"] if d["id"] == ident]
        assert len(rows) == 2
        assert all(d["decision"] == "accept" and d["max_votes"] == 2 and
                   d["genuine_agreement"] and d["reference_match"] is correct for d in rows)
    frames = tables(result)
    assert len(frames["votes"]) == 30
    assert len(frames["collisions"]) == 3
    assert frames["paired"].decision_changed.sum() == 3
    assert set(frames["votes"].review_status) == {"not_reviewed"}


def test_key_contract_not_general_math():
    assert content_key(" 1 / 2 ") == "1 / 2"
    assert content_key("-1") != content_key("1")
    assert lossy_key("-1") == lossy_key("1")
    assert content_key("1/2") != content_key("0.5")
    with pytest.raises(ValueError):
        content_key("")
    with pytest.raises(ValueError):
        lossy_key("abc")
