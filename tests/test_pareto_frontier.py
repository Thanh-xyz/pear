"""Synthetic-only frontier checks with an independent pairwise oracle."""
import copy
import itertools
import random

import numpy as np
import pandas as pd
import pytest

from eval.pareto_frontier import mark_pareto_frontier
from eval.router_comparison import assemble_router_comparison


def frame(coords):
    return pd.DataFrame([
        dict(router_alias=f"R{i}", threshold=.5, split="val", scope_rows=10,
             ordered_scope_ids_sha256="a" * 64, cost_basis="modeled_non_billed",
             accuracy=a, cost_usd=c)
        for i, (a, c) in enumerate(coords)
    ])


def oracle(table):
    """Independent exhaustive relation over ordered pairs of input records."""
    rows = table.to_dict("records")
    evidence = {r["router_alias"]: set() for r in rows}
    for left, right in itertools.permutations(rows, 2):
        a, b = (left["accuracy"], left["cost_usd"]), (right["accuracy"], right["cost_usd"])
        if any(pd.isna(x) for x in a + b):
            continue
        if a[0] <= b[0] and a[1] >= b[1] and a != b:
            evidence[left["router_alias"]].add((right["router_alias"], right["threshold"]))
    return evidence


def test_hand_calculated_duplicates_tradeoffs_zero_missing_and_no_mutation():
    source = frame([(.8, 1), (.8, 1), (.7, 2), (.9, 3), (.6, 0),
                    (None, .1), (.95, None), (.8, 2), (.7, 1)])
    source["accuracy_observed"] = 1.
    source["known_cost_subtotal_usd"] = 0.
    before = copy.deepcopy(source)
    result = mark_pareto_frontier(source)
    pd.testing.assert_frame_equal(source, before)
    pd.testing.assert_frame_equal(result[source.columns], before)
    assert result.pareto_status.tolist() == ["frontier", "frontier", "dominated",
        "frontier", "frontier", "unavailable", "unavailable", "dominated", "dominated"]
    assert set(result.iloc[2].dominance_witnesses) == {("R0", .5), ("R1", .5), ("R7", .5), ("R8", .5)}
    assert "accuracy" in result.iloc[5].pareto_unavailable_reason
    assert "cost_usd" in result.iloc[6].pareto_unavailable_reason
    assert not result.iloc[5].dominance_witnesses
    assert not result.iloc[6].dominance_witnesses


def test_exhaustive_oracle_and_permutation_invariance():
    rng = random.Random(224)
    coords = [(a, c) for a in (0., .5, 1., None) for c in (0., 1., 2., None)]
    coords += [rng.choice(coords) for _ in range(25)]
    source = frame(coords)
    expected = oracle(source)
    result = mark_pareto_frontier(source)
    for row in result.itertuples():
        assert set(row.dominance_witnesses) == expected[row.router_alias]
        assert row.dominance_witnesses == tuple(sorted(row.dominance_witnesses))
        missing = pd.isna(row.accuracy) or pd.isna(row.cost_usd)
        assert row.pareto_status == ("unavailable" if missing else
                                     "dominated" if expected[row.router_alias] else "frontier")
    shuffled = mark_pareto_frontier(source.sample(frac=1, random_state=224))
    pd.testing.assert_frame_equal(result.sort_values("router_alias").reset_index(drop=True),
                                  shuffled.sort_values("router_alias").reset_index(drop=True))


@pytest.mark.parametrize("field,value", [
    ("split", "test"), ("scope_rows", 11), ("ordered_scope_ids_sha256", "b" * 64),
    ("cost_basis", "billed"), ("cost_basis", None), ("cost_basis", "unknown"),
    ("threshold", np.inf), ("threshold", np.nan), ("threshold", True),
    ("accuracy", np.inf), ("accuracy", -.1), ("accuracy", 1.1),
    ("accuracy", "0.9"), ("accuracy", True), ("cost_usd", -1),
    ("cost_usd", np.inf), ("cost_usd", True), ("router_alias", ""),
])
def test_reject_incompatible_or_invalid(field, value):
    source = frame([(.8, 1), (.9, 2)])
    source[field] = source[field].astype(object)
    source.loc[1, field] = value
    with pytest.raises(ValueError):
        mark_pareto_frontier(source)


def test_duplicate_point_id_even_if_unavailable():
    source = frame([(.8, 1), (None, None)])
    source.loc[1, "router_alias"] = "R0"
    with pytest.raises(ValueError, match="Duplicate"):
        mark_pareto_frontier(source)


def test_same_router_distinct_thresholds_and_assembler_integration():
    source = frame([(.8, 1), (.9, 1)])
    source["router_alias"] = "R1"
    source["threshold"] = [.2, .8]
    normalized = assemble_router_comparison({"R1": source}, expected_routers=["R1"])["table"]
    result = mark_pareto_frontier(normalized)
    assert result.iloc[0].dominance_witnesses == (("R1", .8),)
    assert result.iloc[1].point_id == ("R1", .8)


def test_absent_metrics_no_fallback_all_unavailable():
    source = frame([(.8, 1)]).drop(columns=["accuracy", "cost_usd"])
    source["accuracy_observed"], source["known_cost_subtotal_usd"] = 1., 0.
    result = mark_pareto_frontier(source)
    assert result.iloc[0].pareto_status == "unavailable"
    assert "accuracy, cost_usd" in result.iloc[0].pareto_unavailable_reason


def test_incomplete_full_metric_rejected():
    source = frame([(.8, 1)])
    source["cost_observed"], source["cost_missing"] = 9, 1
    with pytest.raises(ValueError, match="Strict metric"):
        mark_pareto_frontier(source)


@pytest.mark.parametrize("source", [pd.DataFrame(), [], frame([(.8, 1)]).drop(columns="split")])
def test_bad_table_contract(source):
    with pytest.raises(ValueError):
        mark_pareto_frontier(source)
