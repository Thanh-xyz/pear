"""AP508 invariants using production routing and simulator."""
import numpy as np
import pandas as pd
import pytest

from examples.router_auc_policy_scale_offline import (
    AUC_ATOL, CORRECT, SCORES, THRESHOLD, TRANSFORMS, FixtureRouter,
    filter_witnesses, fixture_hash, fixture_rows, run_experiment,
)


@pytest.mark.parametrize("name", list(TRANSFORMS))
def test_strict_increase_no_ties_and_transport(name):
    transform = TRANSFORMS[name]
    grid = np.linspace(0, 1, 1001)
    assert np.all(np.diff(transform(grid)) > 0)
    scores = np.asarray(SCORES)
    transformed = transform(scores)
    np.testing.assert_array_equal(scores >= THRESHOLD, transformed >= transform(THRESHOLD))
    for j in range(3):
        assert len(np.unique(transformed[:, j])) == len(scores)
        assert set(np.asarray(CORRECT)[:, j]) == {False, True}
    router = FixtureRouter(name)
    questions = fixture_rows().question.tolist()
    assert router.route(questions, float(transform(THRESHOLD))) == FixtureRouter("identity").route(questions, THRESHOLD)
    # ID 03 is ineligible at every tier: dispatch must nevertheless fall back to Pro.
    assert not (transformed[3] >= transform(THRESHOLD)).any()
    assert router.route([questions[3]], float(transform(THRESHOLD))) == [2]


def test_auc_calibration_policy_are_distinct():
    result = run_experiment()
    ranking, policy = result["ranking"], result["policy"]
    for _, group in ranking.groupby("tier"):
        np.testing.assert_allclose(group.auc, group.auc.iloc[0], rtol=0, atol=AUC_ATOL)
        assert group.brier.nunique() > 1
    fixed = policy[policy["mode"].eq("fixed")]
    assert fixed.changed_ids.max() > 0
    assert fixed.accuracy.nunique() > 1 and fixed.cost_usd.nunique() > 1
    transported = policy[policy["mode"].eq("transported")]
    assert transported.changed_ids.eq(0).all()
    assert transported.accuracy.nunique() == transported.cost_usd.nunique() == 1
    assert policy.router_overhead_mean_s.isna().all()
    assert policy.billed_cost_usd.isna().all()
    assert result["witnesses"].review_status.eq("not_reviewed").all()
    assert len(fixture_hash()) == 64
    pd.testing.assert_frame_equal(result["policy"], run_experiment()["policy"])


def test_filter_is_cached_copy_and_preserves_empty_schema():
    frame = run_experiment()["witnesses"]
    selected = filter_witnesses(frame, transform="square", mode="fixed", id="scale-00")
    assert len(selected) == 1 and selected.changed.all()
    selected.loc[:, "review_status"] = "changed"
    assert frame.review_status.eq("not_reviewed").all()
    empty = filter_witnesses(frame, id="missing")
    assert empty.empty and empty.dtypes.equals(frame.dtypes)
