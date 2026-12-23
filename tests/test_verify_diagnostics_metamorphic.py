"""Independent synthetic metamorphic checks; no judge, API, or real labels."""
import copy
import json
import random
from collections import defaultdict
from itertools import product

import pytest

from eval.chain_eval import summarize_chain_logs
from eval.verify_diagnostics import summarize_verify_diagnostics


COUNTS = ("n_total", "n_error", "n_no_verify", "n_unknown", "n_comparable")
CELLS = ("accepted_correct", "accepted_wrong", "rejected_correct", "rejected_wrong")
RATES = {
    "accepted_but_wrong": ("accepted_wrong", ("accepted_correct", "accepted_wrong")),
    "rejected_but_correct": ("rejected_correct", ("rejected_correct", "rejected_wrong")),
}


def outcome(identity, split, config, mode, verdict, correct, error=None):
    row = dict(id=identity, split=split, config=config, verify_passed=verdict,
               correct=correct, error=error,
               final_text=None if error else "synthetic final output")
    # Exercise both public aliases, including absent/null mode grouping.
    if mode is not None:
        row["tutor_mode" if mode == "hint" else "mode"] = mode
    return row


@pytest.fixture
def synthetic_records():
    # 13 rows/group: AC=2, AW=1, RC=1, RW=3; errors=2,
    # no verdict=2 (one also ungraded); unknown final correctness=2.
    cases = [(True, True, None)] * 2 + [(True, False, None)]
    cases += [(False, True, None)] + [(False, False, None)] * 3
    cases += [(True, None, "timeout"), (False, None, "transport")]
    cases += [(None, True, None), (None, None, None)]
    cases += [(True, None, None), (False, None, None)]
    rows = []
    for split, config, mode in product(
        ("val", "test"), ("C2", "C2-mix", "C3", "C3-mix"),
        (None, "full", "hint"),
    ):
        rows.extend(outcome(str(i), split, config, mode, *case)
                    for i, case in enumerate(cases))
    for split, config, cases in (
        ("accepted_only", "C2", [(True, True), (True, False)]),
        ("rejected_only", "C3", [(False, True), (False, False)]),
        ("no_comparable", "C3-mix", [(None, True), (True, None)]),
    ):
        rows.extend(outcome(str(i), split, config, None, verdict, correct)
                    for i, (verdict, correct) in enumerate(cases))
    # Explicit public preflight, not a call to private diagnostic internals.
    assert summarize_chain_logs(rows)["overall"]["n_total"] == len(rows)
    return rows


def normalized(summary):
    """Ignore ordering only; preserve every diagnostic field and explicit null."""
    result = copy.deepcopy(summary)
    result["rows"].sort(key=lambda row: json.dumps(
        [row["split"], row["config"], row["mode"]]))
    return result


def key(row):
    return row["split"], row["config"], row["mode"]


def assert_accounting(group):
    assert group["n_total"] == sum(group[field] for field in COUNTS[1:])
    assert sum(group["table_2x2"].values()) == group["n_comparable"]
    for name, (numerator, denominator_cells) in RATES.items():
        count = group["table_2x2"][numerator]
        denominator = sum(group["table_2x2"][cell] for cell in denominator_cells)
        assert group[name] == {
            "count": count, "denominator": denominator,
            "rate": count / denominator if denominator else None,
        }


def test_coverage_cells_and_correctness_scopes(synthetic_records):
    summary = summarize_verify_diagnostics(synthetic_records)
    assert summary["n_total"] == 318
    assert len(summary["rows"]) == 27
    assert sum(group["n_total"] for group in summary["rows"]) == 318
    for group in summary["rows"]:
        assert_accounting(group)
        if group["split"] in ("val", "test"):
            assert tuple(group[field] for field in COUNTS) == (13, 2, 2, 2, 7)
            assert tuple(group["table_2x2"][cell] for cell in CELLS) == (2, 1, 1, 3)
        tutor = group["config"] in ("C3", "C3-mix")
        assert group["correctness_scope"] == (
            "final_tutor_output" if tutor else "final_solve_output")
        assert "No individual Verify round" in group["limitation"]
        if tutor:
            assert "not Solve" in group["limitation"]
        else:
            assert "no inference about intermediate Solve attempts or Verify rounds" in group["limitation"]


@pytest.mark.parametrize("seed", range(8))
def test_permutation_invariance_without_mutation(synthetic_records, seed):
    before = copy.deepcopy(synthetic_records)
    expected = normalized(summarize_verify_diagnostics(synthetic_records))
    shuffled = copy.deepcopy(synthetic_records)
    random.Random(seed).shuffle(shuffled)
    shuffled_before = copy.deepcopy(shuffled)
    assert normalized(summarize_verify_diagnostics(shuffled)) == expected
    assert shuffled == shuffled_before
    assert synthetic_records == before


@pytest.mark.parametrize("partition", ["alternating", "contiguous", "scope"])
def test_partition_additivity_by_scope(synthetic_records, partition):
    rows = synthetic_records
    if partition == "alternating":
        parts = [rows[i::5] for i in range(5)]
    elif partition == "contiguous":
        parts = [[], rows[:1], rows[1:97], rows[97:211], rows[211:]]
    else:
        parts = [[row for row in rows if row["config"] == config]
                 for config in ("C2", "C2-mix", "C3", "C3-mix")]
    whole = summarize_verify_diagnostics(rows)
    summaries = [summarize_verify_diagnostics(part) for part in parts]
    assert sum(part["n_total"] for part in summaries) == whole["n_total"]
    merged = defaultdict(lambda: dict.fromkeys(COUNTS + CELLS, 0))
    for summary in summaries:
        for group in summary["rows"]:
            assert_accounting(group)
            for field in COUNTS:
                merged[key(group)][field] += group[field]
            for cell in CELLS:
                merged[key(group)][cell] += group["table_2x2"][cell]
    assert set(merged) == {key(group) for group in whole["rows"]}
    for group in whole["rows"]:
        counts = merged[key(group)]
        for field in COUNTS:
            assert counts[field] == group[field]
        assert {cell: counts[cell] for cell in CELLS} == group["table_2x2"]
        for name, (numerator, denominator_cells) in RATES.items():
            denominator = sum(counts[cell] for cell in denominator_cells)
            assert group[name] == dict(
                count=counts[numerator], denominator=denominator,
                rate=counts[numerator] / denominator if denominator else None)


def test_pooled_rate_is_not_mean_of_partition_rates():
    # Deliberately unequal denominators for both accepted and rejected rates.
    first = [outcome("ac", "val", "C2", None, True, True),
             outcome("rw", "val", "C2", None, False, False)]
    second = [outcome(f"aw{i}", "val", "C2", None, True, False) for i in range(3)]
    second += [outcome(f"rc{i}", "val", "C2", None, False, True) for i in range(3)]
    groups = [summarize_verify_diagnostics(part)["rows"][0]
              for part in (first, second, first + second)]
    for name in RATES:
        a, b, pooled = [group[name] for group in groups]
        assert pooled == dict(count=3, denominator=4, rate=0.75)
        assert pooled["rate"] != (a["rate"] + b["rate"]) / 2


def test_zero_denominators_remain_none(synthetic_records):
    groups = {group["split"]: group for group in
              summarize_verify_diagnostics(synthetic_records)["rows"]
              if group["split"] not in ("val", "test")}
    undefined = dict(count=0, denominator=0, rate=None)
    assert groups["accepted_only"]["rejected_but_correct"] == undefined
    assert groups["rejected_only"]["accepted_but_wrong"] == undefined
    for name in RATES:
        assert groups["no_comparable"][name] == undefined


@pytest.mark.parametrize("verdict", [True, False])
def test_error_with_surviving_verdict_never_enters_cells(verdict):
    row = outcome("error", "val", "C2", None, verdict, None, "timeout")
    group = summarize_verify_diagnostics([row])["rows"][0]
    assert tuple(group[field] for field in COUNTS) == (1, 1, 0, 0, 0)
    assert group["table_2x2"] == dict.fromkeys(CELLS, 0)
    assert_accounting(group)
