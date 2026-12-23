"""Synthetic accounting only; large counts do not represent a real chain run."""
from copy import deepcopy
import json
import sys

import pytest

from eval.chain_step_breakdown import summarize_chain_step_breakdown as summarize


TOKENS = ("input_tokens", "output_tokens", "thinking_tokens")
BIG = 2**53


def call(n, *, attempt=2, step="solve", tier="pro"):
    return dict(step=step, tier=tier, attempt=attempt, cost_usd=0.25,
                latency_s=0.5, **dict.fromkeys(TOKENS, n))


def record(traces, *, identity="synthetic", **changes):
    row = dict(id=identity, split="val", config="C2", final_text="synthetic",
               traces=traces, total_calls=len(traces))
    for field in ("cost_usd", "latency_s", *TOKENS):
        values = [t[field] for t in traces]
        row[field] = sum(values) if all(v is not None for v in values) else None
    row.update(changes)
    return row


def test_exact_integer_totals_every_table_without_mutation():
    data = [record([call(BIG), call(1)])]
    before = deepcopy(data)
    result = summarize(data)
    assert data == before
    for table in ("scope_rows", "rows", "retry_rows"):
        assert len(result[table]) == 1
        for field in TOKENS:
            metric = result[table][0][field]
            for key in ("known_subtotal", "strict_total"):
                assert type(metric[key]) is int
                assert metric[key] == BIG + 1
            assert metric["coverage"] == 1
    assert result["retry_rows"][0]["is_retry"] is True
    for field in TOKENS:
        check = result["reconciliation"][0]["metrics"][field]
        assert check["status"] == "match" and check["delta"] == 0
    assert json.loads(json.dumps(result, allow_nan=False))["rows"][0]["output_tokens"]["strict_total"] == BIG + 1


@pytest.mark.parametrize("field", TOKENS)
@pytest.mark.parametrize("offset", [-1, 1])
def test_one_token_discrepancy_is_never_tolerated(field, offset):
    result = summarize([record([call(BIG), call(1)], **{field: BIG + 1 + offset})],
                       abs_tol=100, rel_tol=1)
    check = result["reconciliation"][0]["metrics"][field]
    assert check["status"] == "mismatch"
    assert type(check["delta"]) is int and check["delta"] == -offset


@pytest.mark.parametrize("field", TOKENS)
def test_missing_token_preserves_exact_subtotal_and_coverage(field):
    traces = [call(BIG), call(1), call(0)]
    traces[-1][field] = None
    result = summarize([record(traces)])
    for table in ("scope_rows", "rows", "retry_rows"):
        metric = result[table][0][field]
        assert type(metric["known_subtotal"]) is int
        assert metric["known_subtotal"] == BIG + 1
        assert metric["strict_total"] is None
        assert metric["known_count"] == 2 and metric["call_count"] == 3
        assert metric["coverage"] == pytest.approx(2 / 3)
    assert result["reconciliation"][0]["metrics"][field]["status"] == "not_checkable"
    json.dumps(result, allow_nan=False)


def test_large_integer_scope_across_steps_tiers_and_retry_groups():
    traces = [call(BIG, attempt=1), call(1, attempt=1),
              call(BIG, step="verify", tier="flash"), call(1, step="verify", tier="flash")]
    result = summarize([record(traces)])
    for table in ("scope_rows", "rows", "retry_rows"):
        for row in result[table]:
            expected = 2 * (BIG + 1) if table == "scope_rows" else BIG + 1
            for field in TOKENS:
                assert type(row[field]["strict_total"]) is int
                assert row[field]["strict_total"] == expected


@pytest.mark.parametrize("field", ["cost_usd", "latency_s"])
@pytest.mark.parametrize("across_records", [False, True])
def test_finite_terms_overflow_has_field_specific_value_error(field, across_records):
    traces = [call(1), call(1)]
    for trace in traces:
        trace[field] = sys.float_info.max
    if across_records:
        data = [record([t], identity=str(i)) for i, t in enumerate(traces)]
    else:
        # Unknown record total is valid; both individual logged terms are finite.
        data = [record(traces, **{field: None})]
    before = deepcopy(data)
    with pytest.raises(ValueError, match=field):
        summarize(data)
    assert data == before


def test_cost_latency_still_use_tolerance():
    result = summarize([record([call(1)], cost_usd=0.25 + 1e-10, latency_s=0.5 + 1e-10)])
    checks = result["reconciliation"][0]["metrics"]
    assert checks["cost_usd"]["status"] == checks["latency_s"]["status"] == "match"
