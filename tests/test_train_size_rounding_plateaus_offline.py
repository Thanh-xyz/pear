"""Rounding plateaus are membership facts, not claims about learning."""
from copy import deepcopy

import pytest

from examples.train_size_rounding_plateaus_offline import (
    CASES, FRACTIONS, audit_fit, run_case, run_example, summary_table,
)


def test_small_rounding_plateaus_preserve_every_call():
    case = run_case(CASES["small_equal"])
    rows = case["manifests"]
    assert [r["fraction"] for r in rows] == list(FRACTIONS)
    assert [r["n_train_groups"] for r in rows] == [1, 1, 1, 2, 3]
    assert [r["n_train_rows"] for r in rows] == [2, 2, 2, 4, 6]
    assert [r["same_members_as_index"] for r in rows] == [None, 0, 0, None, None]
    assert case["n_fit_calls"] == 5
    assert case["n_distinct_memberships"] == 3
    assert len({r["row_members_sha256"] for r in rows[:3]}) == 1


def test_large_control_and_fixed_metric_are_not_rounding_plateaus():
    case = run_case(CASES["large_equal"])
    assert [r["n_train_groups"] for r in case["manifests"]] == [2, 4, 5, 10, 20]
    assert case["n_distinct_memberships"] == 5
    assert not any(r["repeated_membership"] for r in case["manifests"])
    assert {r["synthetic_accuracy"] for r in case["manifests"]} == {1.0}


def test_unequal_groups_are_whole_nested_and_eval_fixed():
    report = run_example()
    hashes = set()
    for case in report["cases"].values():
        previous = set()
        for row, capture in zip(case["manifests"], case["captures"], strict=True):
            audit_fit(row, capture)
            groups = set(capture["group_ids"])
            assert previous <= groups
            assert not any(g.startswith("eval-") for g in groups)
            assert len(capture["row_members"]) == row["n_train_rows"]
            for group in groups:
                assert sum(r["group_id"] == group for r in capture["row_members"]) == case["sizes"][int(group.rsplit("-", 1)[1])]
            previous = groups
            hashes.add(row["evaluation_sha256"])
    assert len(hashes) == 1
    assert any(r["realized_group_fraction"] != r["realized_row_fraction"]
               for r in report["cases"]["small_unequal"]["manifests"])
    assert len(summary_table(report)) == 15


@pytest.mark.parametrize("field,value", [
    ("n_train_rows", 999), ("n_train_groups", 999),
    ("group_ids", ["substitution"]), ("row_members", [{"id": "substitution"}]),
    ("group_members_sha256", "incorrect"), ("row_members_sha256", "incorrect"),
])
def test_manifest_fit_drift_detected(field, value):
    case = run_case((2, 2, 2))
    manifest = deepcopy(case["manifests"][0])
    manifest[field] = value
    with pytest.raises(ValueError, match="manifest/actual fit mismatch"):
        audit_fit(manifest, case["captures"][0])


def test_repeated_and_unsorted_schedule_keeps_caller_semantics():
    schedule = (1.0, 0.25, 0.1, 0.25)
    case = run_case((1, 4, 9), fractions=schedule)
    assert [r["fraction"] for r in case["manifests"]] == list(schedule)
    assert [r["same_members_as_index"] for r in case["manifests"]] == [None, None, 1, 1]


def test_report_reproducible_and_strict_json(tmp_path):
    import json
    destination = tmp_path / "report.json"
    report = run_example(destination)
    assert json.loads(destination.read_text()) == report == run_example()
