"""Independent ordinal formula, sklearn parity and strict pairing boundaries."""
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import cohen_kappa_score

from examples.tutor_ordinal_agreement_offline import (
    ARMS, analyze, build_fixture, ordinal_metrics, pair_scores, run_example,
)


@pytest.mark.parametrize("arm", [a for a in ARMS if a != "constant"])
def test_formula_sklearn_swap(arm):
    a, b = ARMS[arm]
    actual = ordinal_metrics(a, b)
    observed = sum((x-y)**2/16 for x, y in zip(a, b))/len(a)
    expected = sum((x-y)**2/16 for x in a for y in b)/len(a)**2
    assert actual["quadratic_kappa"] == pytest.approx(1-observed/expected)
    assert actual["quadratic_kappa"] == pytest.approx(cohen_kappa_score(a, b, labels=[1,2,3,4,5], weights="quadratic"))
    swapped = ordinal_metrics(b, a)
    for key in ("exact_agreement", "mae", "pearson", "spearman", "quadratic_kappa"):
        assert actual[key] == pytest.approx(swapped[key]) if actual[key] is not None else swapped[key] is None
    assert np.array(actual["confusion"]).shape == (5,5)
    assert np.array_equal(np.array(actual["confusion"]).T, swapped["confusion"])


def test_controls_and_degenerate():
    shift = ordinal_metrics(*ARMS["systematic_shift"])
    assert shift["pearson"] == pytest.approx(1)
    assert shift["exact_agreement"] == 0 and shift["mae"] == 1
    broad, narrow = [ordinal_metrics(*ARMS[a]) for a in ("broad_margins", "narrow_margins")]
    assert broad["exact_agreement"] == narrow["exact_agreement"] == .5
    assert broad["mae"] == narrow["mae"] == .5
    assert broad["observed_disagreement"] == narrow["observed_disagreement"]
    assert broad["quadratic_kappa"] > narrow["quadratic_kappa"]
    assert ordinal_metrics(*ARMS["perfect_nonconstant"])["quadratic_kappa"] == 1
    constant = ordinal_metrics(*ARMS["constant"])
    assert constant["quadratic_kappa"] is None
    assert constant["kappa_reason"] == "zero_expected_disagreement"
    assert constant["pearson"] is constant["spearman"] is None
    assert ordinal_metrics([], [])["kappa_reason"] == "no_valid_pairs"


@pytest.mark.parametrize("bad", [True, np.bool_(False), 0, 6, -1, 2.0, "2", float("inf")])
def test_bad_scores(bad):
    a, b = build_fixture()
    a.loc[0, "score"] = bad
    with pytest.raises(ValueError):
        pair_scores(a, b)


def test_join_missing_duplicate_identity_and_denominators():
    a, b = build_fixture()
    with pytest.raises(ValueError, match="Duplicate"):
        pair_scores(pd.concat([a, a.iloc[:1]]), b)
    for key in ("id", "config", "mode", "criterion"):
        bad = a.copy()
        bad.loc[0, key] = None
        with pytest.raises(ValueError):
            pair_scores(bad, b)
    actual = analyze(a, b)
    assert actual == analyze(a.sample(frac=1, random_state=511), b.sample(frac=1, random_state=512))
    assert len(actual) == 48  # six configurations × two modes × four SEPARATE criteria
    for row in actual:
        assert sum(map(sum, row["confusion"])) == row["n_pairs"]
        assert row["n_union_keys"] == row["n_pairs"] + row["n_invalid_pairs_missing"]
        if row["config"] == "partial":
            assert (row["n_union_keys"], row["n_present_both"], row["n_pairs"]) == (4,3,2)
            assert row["n_missing_left"] == row["n_missing_right"] == 1
    assert len(run_example()["fixture_sha256"]) == 64
