"""Synthetic paired correctness contracts; entirely offline."""
import copy

import numpy as np
import pandas as pd
import pytest

from eval.router_pair_discordance import analyze_router_pair
from examples.router_pair_discordance_offline import run_example, serializable


def meta(alias):
    return dict(alias=alias, operating_point="locked:tau=.5", split="val",
                provenance={"kind": "synthetic"})


def analyze(a, b, **kwargs):
    return analyze_router_pair(a, b, metadata_a=kwargs.get("ma", meta("A")),
                               metadata_b=kwargs.get("mb", meta("B")))


def frame(values):
    return pd.DataFrame([dict(id=f"{i:03d}", correct=v, label=3)
                         for i, v in enumerate(values)], columns=["id", "correct", "label"],
                        dtype=object)


def test_example_counts_review_and_equal_accuracy_disagreement():
    r = run_example()
    assert r["cells"]["count"].tolist() == [1, 1, 1, 1, 3]
    s = r["summary"]
    assert s["scope_rows"] == 7 and s["complete_pairs"] == 4
    assert [s[k] for k in ("missing_a", "missing_b", "missing_both", "missing_either")] == [2, 2, 1, 3]
    assert s["accuracy_a_complete_pair"] == s["accuracy_b_complete_pair"] == .5
    assert s["delta_accuracy_complete_pair"] == 0
    assert s["delta_accuracy_full_scope"] is None
    assert r["ids_by_cell"]["only_a_correct"] == ["002"]
    assert r["ids_by_cell"]["only_b_correct"] == ["003"]
    assert r["pairs"].review_status.eq("not_reviewed").all()
    assert r["cells"].scope_rate.tolist() == pytest.approx([1/7]*4 + [3/7])
    assert len(r["fixture_sha256"]) == 64


def test_permutation_swap_and_no_mutation():
    a, b = frame([True, True, True, False, None]), frame([False, False, True, True, True])
    before_a, before_b = a.copy(deep=True), b.copy(deep=True)
    r = analyze(a, b)
    shuffled = analyze(a.sample(frac=1, random_state=4), b.sample(frac=1, random_state=8))
    assert serializable(r) == serializable(shuffled)
    swapped = analyze(b, a, ma=meta("B"), mb=meta("A"))
    assert swapped["ids_by_cell"]["only_a_correct"] == r["ids_by_cell"]["only_b_correct"]
    assert swapped["ids_by_cell"]["only_b_correct"] == r["ids_by_cell"]["only_a_correct"]
    assert r["summary"]["delta_accuracy_complete_pair"] == .25
    assert swapped["summary"]["delta_accuracy_complete_pair"] == -.25
    pd.testing.assert_frame_equal(a, before_a)
    pd.testing.assert_frame_equal(b, before_b)


@pytest.mark.parametrize("values", [[], [None, pd.NA, np.nan]])
def test_no_complete_pair(values):
    r = analyze(frame(values), frame(values))
    assert r["summary"]["complete_pairs"] == 0
    assert r["summary"]["delta_accuracy_complete_pair"] is None
    assert r["summary"]["delta_accuracy_full_scope"] is None
    assert r["summary"]["accuracy_a_complete_pair"] is None
    assert len(r["cells"]) == 5


def test_false_numpy_bool_and_label3_not_missing():
    r = analyze(frame([np.bool_(False), True]), frame([False, False]))
    assert r["summary"]["missing_either"] == 0
    assert r["summary"]["delta_accuracy_full_scope"] == .5
    assert r["cells"]["count"].tolist() == [0, 1, 0, 1, 0]


@pytest.mark.parametrize("bad", [0, 1, 3, "False", [], {}])
def test_invalid_correctness_rejected(bad):
    with pytest.raises(ValueError, match="boolean"):
        analyze(frame([bad]), frame([True]))


@pytest.mark.parametrize("kind", ["duplicate", "different", "numeric", "blank", "split_column"])
def test_bad_ids_and_row_scope(kind):
    a, b = frame([True, False]), frame([True, False])
    if kind == "duplicate":
        b.loc[1, "id"] = "000"
    elif kind == "different":
        b.loc[1, "id"] = "extra"
    elif kind == "numeric":
        b.loc[1, "id"] = 1
    elif kind == "blank":
        b.loc[1, "id"] = " "
    else:
        b["split"] = "test"
    with pytest.raises(ValueError):
        analyze(a, b)


@pytest.mark.parametrize("key,value", [("split", "test"), ("split", "bad"),
    ("alias", "A"), ("operating_point", ""), ("provenance", {}),
    ("provenance", {"invalid": float("nan")})])
def test_bad_metadata(key, value):
    mb = copy.deepcopy(meta("B"))
    mb[key] = value
    with pytest.raises(ValueError):
        analyze(frame([True]), frame([True]), mb=mb)
