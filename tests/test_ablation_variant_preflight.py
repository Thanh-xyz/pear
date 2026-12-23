"""Generic feature ablation configuration must fail before any callback."""
from collections import UserDict
from types import MappingProxyType
from unittest.mock import Mock

import pandas as pd
import pytest

from eval.ablation import run_feature_ablation


@pytest.fixture
def frames():
    return (
        pd.DataFrame({"id": ["t"], "group_id": ["train"], "question": ["train q"]}),
        pd.DataFrame({"id": ["e"], "group_id": ["eval"], "question": ["eval q"]}),
    )


@pytest.mark.parametrize("bad_name", [None, 3, False, ("source",), "", " \t\n", "\u00a0"])
def test_later_invalid_name_prevents_all_callbacks(frames, bad_name):
    router, evaluator = Mock(), Mock()
    first, second = Mock(return_value=router), Mock(return_value=router)
    with pytest.raises(ValueError, match="variant.*position 1") as error:
        run_feature_ablation(frames[0], frames[1],
                             {"base": first, bad_name: second}, evaluator=evaluator)
    assert repr(bad_name) in str(error.value)
    assert first.call_count + second.call_count + router.fit.call_count + evaluator.call_count == 0


@pytest.mark.parametrize("bad_factory", [None, 0, "factory", {}, object()])
def test_later_noncallable_factory_prevents_all_callbacks(frames, bad_factory):
    router, evaluator = Mock(), Mock()
    first = Mock(return_value=router)
    with pytest.raises(TypeError, match="variant 'later_SOURCE'.*callable"):
        run_feature_ablation(frames[0], frames[1],
                             {"base": first, "later_SOURCE": bad_factory}, evaluator=evaluator)
    assert first.call_count + router.fit.call_count + evaluator.call_count == 0


@pytest.mark.parametrize("variants", [None, [], [("base", Mock())], "base", 42])
def test_non_mapping_is_rejected_explicitly(frames, variants):
    evaluator = Mock()
    with pytest.raises(TypeError, match="variant_factories.*Mapping"):
        run_feature_ablation(*frames, variants, evaluator=evaluator)
    evaluator.assert_not_called()


def test_empty_mapping_is_configuration_error(frames):
    evaluator = Mock()
    with pytest.raises(ValueError, match="variant_factories.*at least one variant"):
        run_feature_ablation(*frames, {}, evaluator=evaluator)
    evaluator.assert_not_called()


@pytest.mark.parametrize("mapping_type", [dict, UserDict, MappingProxyType])
def test_valid_mapping_preserves_names_order_metrics_and_diagnostics(frames, mapping_type):
    routers = [Mock(), Mock(), Mock()]
    names = [" Z base ", " Source diagnostic ", "manual"]
    factories = [Mock(return_value=router) for router in routers]
    evaluator = Mock(side_effect=[
        {"metric": 0.75, "unknown_metric": None, "variant": "ignored", "diagnostic_only": True}
        for _ in routers
    ])
    before = [frame.copy(deep=True) for frame in frames]
    result = run_feature_ablation(*frames, mapping_type(dict(zip(names, factories))), evaluator=evaluator)
    assert result.variant.tolist() == names
    assert result.diagnostic_only.tolist() == [False, True, False]
    assert result.metric.tolist() == [0.75] * 3
    assert result.unknown_metric.tolist() == [None] * 3
    assert [call.args[0] for call in evaluator.call_args_list] == routers
    for factory, router in zip(factories, routers):
        factory.assert_called_once_with()
        pd.testing.assert_frame_equal(router.fit.call_args.args[0], frames[0])
        assert router.fit.call_count == 1
    for call in evaluator.call_args_list:
        pd.testing.assert_frame_equal(call.args[1], frames[1])
    for actual, original in zip(frames, before):
        pd.testing.assert_frame_equal(actual, original)


def test_execution_uses_snapshot_even_if_factory_mutates_mapping(frames):
    first_router, second_router = Mock(), Mock()
    second = Mock(return_value=second_router)
    forbidden = Mock(side_effect=AssertionError("must not reread mutated mapping"))

    def first():
        variants.clear()
        variants.update({"replacement": forbidden, "later": None})
        return first_router

    variants = {"base": first, "later_SOURCE": second}
    evaluator = Mock(return_value={"metric": 0.5})
    result = run_feature_ablation(*frames, variants, evaluator=evaluator)
    assert result.variant.tolist() == ["base", "later_SOURCE"]
    assert result.diagnostic_only.tolist() == [False, True]
    second.assert_called_once_with()
    forbidden.assert_not_called()
    assert first_router.fit.call_count == second_router.fit.call_count == 1
    assert evaluator.call_count == 2
