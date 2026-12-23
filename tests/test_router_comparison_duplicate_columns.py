"""Input-integrity regressions; synthetic summaries only, no inference."""
import copy

import pandas as pd
import pytest

from eval.router_comparison import assemble_router_comparison


def summary():
    return pd.DataFrame([{
        "threshold": .5, "split": "val", "scope_rows": 2,
        "ordered_scope_ids_sha256": "a" * 64, "accuracy": .5,
        "correct_observed": 2, "correct_missing": 0,
        "cost_usd": None, "cost_observed": 1, "cost_missing": 1,
        "model_latency_mean_s": None, "router_overhead_p95_s": None,
        "tier0_calls": 1, "tier0_share": .5,
        "cost_basis": "synthetic",
    }])


@pytest.mark.parametrize("field", [
    "accuracy", "threshold", "split", "scope_rows", "ordered_scope_ids_sha256",
    "correct_observed", "correct_missing", "cost_usd", "cost_observed",
    "cost_missing", "model_latency_mean_s", "router_overhead_p95_s",
    "tier0_calls", "tier0_share", "cost_basis", "extra_metadata",
])
@pytest.mark.parametrize("alias", ["R1", "custom-router"])
@pytest.mark.parametrize("reverse", [False, True])
def test_duplicate_columns_rejected_before_records(monkeypatch, field, alias, reverse):
    frame = summary()
    if field not in frame:
        frame[field] = "first"
    duplicate = frame[[field]].copy(deep=True)
    # Both accuracy values would be individually valid: neither may win silently.
    if field == "accuracy":
        duplicate[field] = .9
    frame = pd.concat([frame, duplicate], axis=1)
    if reverse:
        frame = frame.iloc[:, ::-1]
    before = frame.copy(deep=True)

    def forbidden_records(*args, **kwargs):
        pytest.fail("Duplicate labels reached to_dict before validation")

    monkeypatch.setattr(pd.DataFrame, "to_dict", forbidden_records)
    with pytest.raises(ValueError, match="Duplicate summary columns") as exc:
        assemble_router_comparison({alias: frame}, expected_routers=[alias])
    assert alias in str(exc.value) and field in str(exc.value)
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("field", ["accuracy", "threshold", "split", "scope_rows",
                                       "ordered_scope_ids_sha256", "tier0_calls"])
def test_empty_duplicate_columns_are_not_skipped(monkeypatch, field):
    empty = pd.DataFrame(columns=[field, field])
    before = empty.copy(deep=True)

    def forbidden_records(*args, **kwargs):
        pytest.fail("Duplicate empty summary must fail before any records conversion")

    monkeypatch.setattr(pd.DataFrame, "to_dict", forbidden_records)
    with pytest.raises(ValueError, match="Duplicate summary columns.*empty-router"):
        assemble_router_comparison(
            {"empty-router": empty, "valid-router": summary()},
            expected_routers=["empty-router", "valid-router"],
        )
    pd.testing.assert_frame_equal(empty, before)


@pytest.mark.parametrize("reverse", [False, True])
def test_unique_frames_and_records_preserve_outputs_and_inputs(reverse):
    frame = summary()
    if reverse:
        frame = frame.iloc[:, ::-1]
    inputs = {"R1": frame, "custom-router": frame.to_dict("records")}
    before = copy.deepcopy(inputs)
    expected = ["R1", "custom-router", "absent-router"]
    result = assemble_router_comparison(inputs, expected_routers=expected)
    records_result = assemble_router_comparison(
        {alias: value.to_dict("records") if isinstance(value, pd.DataFrame) else value
         for alias, value in inputs.items()}, expected_routers=expected,
    )
    pd.testing.assert_frame_equal(result["table"], records_result["table"])
    pd.testing.assert_frame_equal(result["coverage"], records_result["coverage"])
    assert result["unavailable_metrics"] == records_result["unavailable_metrics"]
    assert set(result["unavailable_metrics"]) == {"AUC", "APGR", "CPT"}
    assert result["missing_routers"] == records_result["missing_routers"] == ["absent-router"]
    assert result["coverage"].present.tolist() == [True, True, False]
    assert result["table"].correct_coverage.tolist() == [1., 1.]
    assert result["table"].cost_coverage.tolist() == [.5, .5]
    assert result["table"].cost_usd.isna().all()
    assert all(reasons["cost_usd"] for reasons in result["table"].metric_unavailable_reasons)
    pd.testing.assert_frame_equal(inputs["R1"], before["R1"])
    assert inputs["custom-router"] == before["custom-router"]
