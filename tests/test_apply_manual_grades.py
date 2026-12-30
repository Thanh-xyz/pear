import hashlib
import json
import sqlite3

import pytest

from scripts.apply_manual_grades import plan_transitions


def _db(local_status=("unknown_review", "ungraded_local")):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE slots(slot_key, position, payload, status, reason)")
    db.execute("CREATE TABLE attempts(slot_key, state, response, created_at)")
    rows = [("a/local", *local_status), ("a/flash", "unknown_review", "ungraded_local"),
            ("a/pro", "unknown_review", "ungraded_local")]
    for i, (k, st, rs) in enumerate(rows):
        db.execute("INSERT INTO slots VALUES(?,?,?,?,?)", (k, i, "{}", st, rs))
    db.execute("INSERT INTO attempts VALUES('a/local','complete',?,'t')", (json.dumps({"text": "x=5"}),))
    return db


def _row(value):
    return {"slot_key": "a/local", "tier": "local", "proposed_correct": value}


H = {"a/local": hashlib.sha256(b"x=5").hexdigest()}


def test_false_reopens_later_tiers():
    (t,) = plan_transitions(_db(), [_row(False)], H)
    assert [s["after"] for s in t["steps"]] == [["complete", "correct_local=0"], ["pending", None], ["pending", None]]


def test_true_skips_later_tiers_and_null_is_ignored():
    (t,) = plan_transitions(_db(), [_row(True), _row(None)], H)
    assert t["steps"][1]["after"] == ["skipped_cascade", "correct_local"]
    assert plan_transitions(_db(), [_row(None)], H) == []


def test_hash_or_state_mismatch_aborts():
    with pytest.raises(ValueError, match="response_hash_mismatch"):
        plan_transitions(_db(), [_row(True)], {"a/local": "0" * 64})
    with pytest.raises(ValueError, match="precondition_failed"):
        plan_transitions(_db(("complete", "correct_local=0")), [_row(False)], H)
    assert plan_transitions(_db(("complete", "correct_local=0")), [_row(False)], H, skip_applied=True) == []
