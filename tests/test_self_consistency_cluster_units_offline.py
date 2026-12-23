import pandas as pd
import pytest

from examples.self_consistency_cluster_units_offline import (
    bootstrap_units, collect_fixture, fixture, fixture_hash, run_example,
)


def test_fixture_gold_and_reproducibility():
    frame = fixture()
    assert len(frame) == frame.group_id.nunique() == 24
    assert frame.gold.map(type).eq(str).all()
    assert frame.review_status.eq("not_reviewed").all()
    before = fixture_hash(frame)
    questions, votes = collect_fixture(frame)
    assert fixture_hash(frame) == before == fixture_hash(fixture())
    assert questions.final_correct.tolist() == frame.scheduled_correct.tolist()
    assert questions.final_correct.sum() == 16
    assert len(votes) == questions.calls.sum() == 96
    assert votes.groupby("question_id").terminal_vote.sum().eq(3).all()
    assert questions.serial_latency_s.sum() == 120
    # Gold is not obtained from consensus; fixed unanimously wrong cases exist.
    assert (~questions.final_correct).sum() == 8


def test_duplicate_logs_do_not_create_questions():
    result = run_example()
    table = result["intervals"]
    assert table.accuracy.eq(16 / 24).all()
    assert table.n_questions.eq(24).all()
    assert table.n_independent_groups.eq(24).all()
    assert table.n_vote_rows.tolist() == [96, 96, 192, 192]
    assert table.resampled_units.tolist() == [72, 24, 144, 24]
    pd.testing.assert_series_equal(table.iloc[1][["ci_low", "ci_high"]],
                                   table.iloc[3][["ci_low", "ci_high"]], check_names=False)
    pd.testing.assert_frame_equal(table, run_example()["intervals"])
    assert (table.ci_low <= table.accuracy).all()
    assert (table.ci_high >= table.accuracy).all()


def test_estimand_guards_and_constant_outcomes():
    _, votes = collect_fixture(fixture())
    with pytest.raises(ValueError, match="equal nonzero"):
        bootstrap_units(votes.drop(votes[votes.terminal_vote].index[0]))
    mixed = votes.copy()
    mixed.loc[0, "final_correct"] = not bool(mixed.loc[0, "final_correct"])
    with pytest.raises(ValueError, match="final outcome"):
        bootstrap_units(mixed)
    # No claim that the group interval is strictly wider on every fixture.
    votes["final_correct"] = True
    table = bootstrap_units(votes, n_boot=100)
    assert table.width.eq(0).all()
