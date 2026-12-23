"""AP506 offline bootstrap-unit and identity regressions."""
from copy import deepcopy
import json

import numpy as np
import pandas as pd
import pytest

from examples.tutor_agreement_cluster_units_offline import (
    KEYS, bootstrap_summary, build_fixture, paired_frame, resample_pairs, run_demo,
)


def test_fixture_full_identity_and_permutation_invariance():
    packet, human, judge = build_fixture()
    before = deepcopy((packet, human, judge))
    frame = paired_frame(packet, human, judge)
    pd.testing.assert_frame_equal(frame, paired_frame(packet, human[::-1], judge[7:] + judge[:7]))
    assert (packet, human, judge) == before
    assert len(frame) == 64 and frame.id.nunique() == 16
    assert frame.groupby("id").config.nunique().eq(4).all()
    assert frame["mode"].unique().tolist() == ["full"]
    assert frame.human_fixture.between(1, 5).all()
    assert frame.judge_fixture.between(1, 5).all()
    assert all(i["review_status"] == "not_reviewed" for i in packet["items"])


def test_question_draw_keeps_whole_configuration_block_and_pair_alignment():
    packet, human, judge = build_fixture()
    frame = paired_frame(packet, human, judge)
    before = frame.copy(deep=True)
    sample = resample_pairs(frame, unit="question", rng=np.random.default_rng(506))
    assert sample.draw.nunique() == 16
    assert sample.groupby("draw").id.first().duplicated().any()  # real replacement
    for _, block in sample.groupby("draw"):
        assert block.id.nunique() == 1
        original = frame[frame.id.eq(block.id.iloc[0])]
        pd.testing.assert_frame_equal(block.drop(columns="draw").reset_index(drop=True),
                                      original.reset_index(drop=True))
    pd.testing.assert_frame_equal(frame, before)
    # Also preserve an unequal-sized group, rather than padding/truncating it.
    unequal = frame.drop(frame[(frame.id == "synthetic-000") &
                               (frame.config != "fixture-config-0")].index)
    drawn = resample_pairs(unequal, unit="question", rng=np.random.default_rng(506))
    for _, block in drawn.groupby("draw"):
        assert len(block) == len(unequal[unequal.id.eq(block.id.iloc[0])])


@pytest.mark.parametrize("mutation", ["hash", "missing", "duplicate", "mode", "config"])
def test_reject_corrupted_pairing(mutation):
    packet, human, judge = build_fixture()
    if mutation == "hash":
        judge[0]["payload_hash"] = "wrong"
    elif mutation == "missing":
        judge.pop()
    elif mutation == "duplicate":
        judge.append(deepcopy(judge[0]))
    else:
        judge[0][mutation] = "unexpected"
    with pytest.raises(ValueError):
        paired_frame(packet, human, judge)


def test_zero_variance_stays_json_null_with_valid_counts():
    packet, human, judge = build_fixture()
    frame = paired_frame(packet, human, judge)
    frame["human_fixture"] = 3
    result = bootstrap_summary(frame, n_bootstrap=25)
    for row in result:
        assert row["estimate"] is None
        assert row["ci95_low"] is None and row["ci95_high"] is None
        assert row["n_valid"] == 0 and row["n_undefined"] == 25
    assert '"estimate": null' in json.dumps(result, allow_nan=False)


def test_partially_undefined_replicates_are_counted_not_imputed():
    packet, human, judge = build_fixture()
    frame = paired_frame(packet, human, judge)
    frame = frame[frame.id.isin(["synthetic-000", "synthetic-003"])]
    for row in bootstrap_summary(frame, n_bootstrap=100):
        assert 0 < row["n_valid"] < 100
        assert row["n_valid"] + row["n_undefined"] == 100


def test_deterministic_summary_and_cluster_interval_wider_for_locked_witness():
    a = run_demo(n_bootstrap=100)
    assert a == run_demo(n_bootstrap=100)
    assert len(a["fixture_sha256"]) == 64
    assert a["n_rating_pairs"] == 64 and a["n_unique_questions"] == 16
    for metric in ("pearson", "spearman"):
        rows = {r["unit"]: r for r in a["summary"] if r["metric"] == metric}
        assert rows["row"]["estimate"] == rows["question"]["estimate"]
        assert rows["question"]["ci95_width"] > rows["row"]["ci95_width"]
    json.dumps(a, allow_nan=False)
