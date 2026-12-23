"""Empty-row preflight is offline and must precede every user callback."""
from unittest.mock import Mock

import pandas as pd
import pytest

from eval.ablation import (
    run_feature_ablation,
    run_loso_ablation,
    run_train_size_ablation,
)


def frame(prefix):
    return pd.DataFrame({
        "id": [prefix], "group_id": [prefix], "source": [prefix],
        "question": [f"question {prefix}"], "label": [1],
    })


@pytest.mark.parametrize("entry", [run_train_size_ablation, run_feature_ablation])
@pytest.mark.parametrize("empty_side", ["train", "evaluation", "both"])
def test_empty_paired_frames_fail_with_side_before_callbacks(entry, empty_side):
    train, evaluation = frame("t"), frame("e")
    if empty_side in {"train", "both"}:
        train = train.iloc[:0]
    if empty_side in {"evaluation", "both"}:
        evaluation = evaluation.iloc[:0]
    before = [f.copy(deep=True) for f in (train, evaluation)]
    router, evaluator = Mock(), Mock()
    first, second = Mock(return_value=router), Mock(return_value=router)
    factories = {"base": first, "source diagnostic": second}
    argument = factories if entry is run_feature_ablation else first
    side = "train" if empty_side == "both" else empty_side
    with pytest.raises(ValueError, match=rf"{side}.*(?:empty|nonempty|0 rows)"):
        entry(train, evaluation, argument, evaluator=evaluator)
    for spy in (first, second, router.fit, evaluator):
        spy.assert_not_called()
    for actual, expected in zip((train, evaluation), before):
        pd.testing.assert_frame_equal(actual, expected)


def test_empty_loso_fails_before_callbacks():
    router, evaluator = Mock(), Mock()
    factory = Mock(return_value=router)
    with pytest.raises(ValueError, match=r"input.*(?:empty|nonempty|0 rows)"):
        run_loso_ablation(frame("t").iloc[:0], factory, evaluator=evaluator)
    for spy in (factory, router.fit, evaluator):
        spy.assert_not_called()


@pytest.mark.parametrize("entry", [run_train_size_ablation, run_feature_ablation])
def test_empty_preflight_precedes_identity_validation(entry):
    train, evaluation = frame("t").iloc[:0], frame("e").drop(columns="id")
    factory, evaluator = Mock(), Mock()
    argument = {"base": factory} if entry is run_feature_ablation else factory
    with pytest.raises(ValueError, match=r"train.*(?:empty|nonempty|0 rows)"):
        entry(train, evaluation, argument, evaluator=evaluator)
    factory.assert_not_called()
    evaluator.assert_not_called()


def test_loso_preflights_later_purged_empty_fold_before_any_callback():
    # Holding out A is viable; holding out B purges the only remaining A row.
    data = pd.DataFrame({
        "id": ["a", "b1", "b2"], "group_id": ["shared", "shared", "b"],
        "source": ["A", "B", "B"], "question": ["qa", "qb1", "qb2"],
    })
    router, evaluator = Mock(), Mock()
    factory = Mock(return_value=router)
    with pytest.raises(ValueError, match="No training groups left after holding out B"):
        run_loso_ablation(data, factory, evaluator=evaluator)
    for spy in (factory, router.fit, evaluator):
        spy.assert_not_called()


@pytest.mark.parametrize("entry", [run_train_size_ablation, run_feature_ablation, run_loso_ablation])
def test_minimal_single_class_frames_still_work_with_custom_evaluator(entry):
    train, evaluation = frame("t"), frame("e")
    routers = []

    def factory():
        router = Mock()
        routers.append(router)
        return router

    evaluator = Mock(return_value={"metric": 0.5})
    if entry is run_loso_ablation:
        result = entry(pd.concat([train, evaluation], ignore_index=True), factory,
                       evaluator=evaluator)
        assert result.held_out_source.tolist() == ["t", "e"]
        expected_train = [evaluation, train]
    elif entry is run_feature_ablation:
        result = entry(train, evaluation, {"z": factory, "a": factory}, evaluator=evaluator)
        assert result.variant.tolist() == ["z", "a"]
        expected_train = [train, train]
    else:
        result = entry(train, evaluation, factory, fractions=[0.1, 1.0], evaluator=evaluator)
        assert result.n_train_rows.tolist() == [1, 1]
        expected_train = [train, train]
    assert result.metric.tolist() == [0.5, 0.5]
    assert evaluator.call_count == len(routers) == 2
    for router, expected in zip(routers, expected_train):
        router.fit.assert_called_once()
        pd.testing.assert_frame_equal(router.fit.call_args.args[0].reset_index(drop=True),
                                      expected.reset_index(drop=True))
