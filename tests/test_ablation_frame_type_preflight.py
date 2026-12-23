"""Container preflight on synthetic frames; no live inference or held-out data."""
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from eval.ablation import (
    run_feature_ablation,
    run_loso_ablation,
    run_train_size_ablation,
)


PAIRED = [run_train_size_ablation, run_feature_ablation]


class FrameImpostor:
    """A duck-typed input must be rejected without probing its attributes."""

    def __getattr__(self, name):
        raise AssertionError(f"Invalid container attribute accessed: {name}")


class AttributeTrapFrame(pd.DataFrame):
    """A real frame whose attributes must wait for the OTHER input's type."""

    def __getattribute__(self, name):
        if name in {"columns", "empty", "copy"}:
            raise AssertionError(f"Frame accessed before all types validated: {name}")
        return super().__getattribute__(name)


class FrameSubclass(pd.DataFrame):
    @property
    def _constructor(self):
        return FrameSubclass


def frame(prefix):
    return pd.DataFrame({
        "id": [prefix], "group_id": [prefix], "source": [prefix],
        "question": [f"question {prefix}"], "label": [1],
    })


def invoke(entry, train, evaluation, factory, evaluator):
    if entry is run_loso_ablation:
        return entry(train, factory, evaluator=evaluator)
    if entry is run_feature_ablation:
        return entry(train, evaluation, {"base": factory}, evaluator=evaluator)
    return entry(train, evaluation, factory, fractions=[1.0], evaluator=evaluator)


@pytest.fixture(params=["none", "list", "dict", "ndarray", "impostor"])
def invalid_frame(request):
    return {
        "none": lambda: None,
        "list": lambda: [{"group_id": "x"}],
        "dict": lambda: {"group_id": ["x"]},
        "ndarray": lambda: np.array([[1]]),
        "impostor": FrameImpostor,
    }[request.param]()


@pytest.mark.parametrize("entry", PAIRED)
@pytest.mark.parametrize("side", ["train_df", "eval_df"])
def test_invalid_paired_frame_names_argument_without_callbacks(entry, side, invalid_frame):
    train, evaluation = frame("t"), frame("e")
    if side == "train_df":
        train = invalid_frame
    else:
        evaluation = invalid_frame
    router, evaluator = Mock(), Mock()
    factory = Mock(return_value=router)
    with pytest.raises(TypeError, match=rf"\b{side}\b.*DataFrame"):
        invoke(entry, train, evaluation, factory, evaluator)
    for callback in (factory, router.fit, evaluator):
        callback.assert_not_called()


def test_invalid_loso_frame_names_argument_without_callbacks(invalid_frame):
    router, evaluator = Mock(), Mock()
    factory = Mock(return_value=router)
    with pytest.raises(TypeError, match=r"\bdf\b.*DataFrame"):
        invoke(run_loso_ablation, invalid_frame, None, factory, evaluator)
    for callback in (factory, router.fit, evaluator):
        callback.assert_not_called()


@pytest.mark.parametrize("entry", PAIRED)
@pytest.mark.parametrize("invalid_side", ["train_df", "eval_df"])
@pytest.mark.parametrize("valid_kind", ["trap", "empty", "duplicate", "normal"])
def test_all_types_checked_before_either_frame_is_inspected(entry, invalid_side, valid_kind):
    valid = frame("valid")
    if valid_kind == "trap":
        valid = AttributeTrapFrame(valid)
    elif valid_kind == "empty":
        valid = valid.iloc[:0]
    elif valid_kind == "duplicate":
        valid = pd.concat([valid, valid[["id"]]], axis=1)
    train, evaluation = (None, valid) if invalid_side == "train_df" else (valid, None)
    router, evaluator = Mock(), Mock()
    factory = Mock(return_value=router)
    with pytest.raises(TypeError, match=rf"\b{invalid_side}\b.*DataFrame"):
        invoke(entry, train, evaluation, factory, evaluator)
    for callback in (factory, router.fit, evaluator):
        callback.assert_not_called()


@pytest.mark.parametrize("entry", [*PAIRED, run_loso_ablation])
def test_dataframe_subclass_preserves_results_membership_and_callbacks(entry):
    train, evaluation = frame("t"), frame("e")
    if entry is run_loso_ablation:
        train = pd.concat([train, evaluation], ignore_index=True)

    def run(train_arg, eval_arg):
        fits, evaluations = [], []

        def factory():
            router = Mock()
            router.fit.side_effect = lambda rows: fits.append(pd.DataFrame(rows))
            return router

        def evaluator(router, rows):
            evaluations.append(pd.DataFrame(rows))
            return {"metric": 0.75}

        result = invoke(entry, train_arg, eval_arg, factory, evaluator)
        return result, fits, evaluations

    baseline = run(train, evaluation)
    subclass = run(FrameSubclass(train), FrameSubclass(evaluation))
    pd.testing.assert_frame_equal(baseline[0], subclass[0])
    expected_calls = 2 if entry is run_loso_ablation else 1
    for baseline_rows, subclass_rows in zip(baseline[1:], subclass[1:]):
        assert len(baseline_rows) == len(subclass_rows) == expected_calls
        for expected, actual in zip(baseline_rows, subclass_rows):
            pd.testing.assert_frame_equal(expected, actual)
