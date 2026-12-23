"""Offline invariants and independent reconciliation of the synthetic experiment."""
import copy

import pandas as pd
import pytest

from examples.error_sampling_stability_offline import (
    SEEDS, compare_sampling, jaccard, source_key, synthetic_rows,
)


def test_reproducibility_membership_uniqueness_status_and_input_unchanged():
    rows = synthetic_rows()
    before = copy.deepcopy(rows)
    first = compare_sampling(rows)
    second = compare_sampling(rows)
    assert rows == before
    for name in first:
        pd.testing.assert_frame_equal(first[name], second[name])
    assert len(SEEDS) >= 5 and len(set(SEEDS)) == len(SEEDS)
    assert first["selections"].review_status.eq("not_reviewed").all()
    pools = {
        "under_route": {r["id"] for r in rows if r["predicted_tier"] == 0 and r["label"] == 2},
        "over_route": {r["id"] for r in rows if r["predicted_tier"] == 2 and r["label"] == 0},
    }
    for (_, _, route), group in first["selections"].groupby(["sampler", "seed", "route"]):
        assert group.id.is_unique
        assert set(group.id) <= pools[route]
        assert len(group) == (30 if route == "under_route" else 20)


def test_fixture_and_route_specific_coverage_independent_reconciliation():
    rows = synthetic_rows()
    assert len(rows) == 432
    result = compare_sampling(rows)
    assert len(result["summary"]) == 20
    expected = {
        "under_route": {(False, "major"), (False, "rare"), (True, ""),
                        (False, "<missing>"), (False, "under_only")},
        "over_route": {(False, "major"), (False, "rare"), (True, ""), (False, "<missing>")},
    }
    for record in result["summary"].to_dict("records"):
        sampler, seed, route = (record[key] for key in ("sampler", "seed", "route"))
        detail = result["by_source"].query("sampler == @sampler and seed == @seed and route == @route")
        selected = result["selections"].query("sampler == @sampler and seed == @seed and route == @route")
        observed = {source_key(row) for row in detail.loc[detail.eligible].to_dict("records")}
        assert observed == expected[route]
        covered = {source_key(row) for row in selected.to_dict("records")}
        assert record["available"] == (245 if route == "under_route" else 184)
        assert record["selected"] == detail.selected.sum()
        assert record["shortfall"] == 0
        assert record["eligible_sources"] == len(expected[route])
        assert record["source_coverage"] == len(covered) / len(expected[route])
        assert record["missing_group_rate"] == len(expected[route] - covered) / len(expected[route])
        assert record["missing_groups"] == detail.group_omitted.sum()
        assert detail.loc[detail.source.eq("no_errors"), "available"].eq(0).all()
    balanced = result["summary"].query("sampler == 'source_stratified'")
    assert balanced.source_coverage.eq(1).all()
    assert result["summary"].query("sampler == 'ordinary'").source_coverage.lt(1).any()


def test_all_seed_pairs_overlap_reconciles_to_selected_ids():
    result = compare_sampling()
    assert len(result["overlap"]) == 40
    assert not result["overlap"].duplicated(["sampler", "route", "left_seed", "right_seed"]).any()
    for row in result["overlap"].to_dict("records"):
        ids = []
        for seed in (row["left_seed"], row["right_seed"]):
            selected = result["selections"]
            ids.append(set(selected.loc[selected.sampler.eq(row["sampler"]) &
                                        selected.route.eq(row["route"]) & selected.seed.eq(seed), "id"]))
        assert row["intersection"] == len(ids[0] & ids[1])
        assert row["union"] == len(ids[0] | ids[1])
        assert row["jaccard"] == len(ids[0] & ids[1]) / len(ids[0] | ids[1])


@pytest.mark.parametrize("rows", [[], [{"id": "exact", "source": "no_errors", "predicted_tier": 1, "label": 1}]])
def test_empty_eligible_denominator_is_null_not_perfect(rows):
    tables = compare_sampling(rows)
    assert tables["summary"].source_coverage.isna().all()
    assert tables["summary"].missing_group_rate.isna().all()
    assert tables["summary"].eligible_sources.eq(0).all()
    assert tables["summary"].shortfall.tolist() == [30, 20] * 10
    assert tables["overlap"].jaccard.isna().all()


def test_zero_budget_shortfall_and_empty_jaccard_conventions():
    zero = compare_sampling(n_under=0, n_over=0)
    assert zero["summary"].source_coverage.eq(0).all()
    assert zero["summary"].missing_group_rate.eq(1).all()
    assert zero["overlap"].jaccard.isna().all()
    tiny = compare_sampling([{"id": "one", "source": None, "predicted_tier": 0, "label": 2}])
    assert tiny["summary"].shortfall.tolist() == [29, 20] * 10
    assert jaccard(set(), set()) is None
    assert jaccard(set(), {"x"}) == 0
    assert jaccard({"x"}, {"x"}) == 1
