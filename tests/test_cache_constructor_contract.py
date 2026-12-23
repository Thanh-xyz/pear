"""AP430: strict cache configuration with synthetic, offline encoders only."""
from fractions import Fraction
from unittest.mock import Mock

import numpy as np
import pytest

from src.cache import SemanticCache


@pytest.mark.parametrize("value", [
    "false", "true", "", 0, 1, None, [], [False], {}, {"guard": True},
    (), (True,), set(), np.bool_(True), np.array([True]),
])
def test_guard_rejects_non_bool_before_encoding(value):
    encoder = Mock(side_effect=AssertionError("must not encode"))
    with pytest.raises(ValueError, match="require_same_numbers"):
        SemanticCache(require_same_numbers=value, encoder=encoder)
    encoder.assert_not_called()


@pytest.mark.parametrize("value", [
    True, False, np.bool_(False), "0.95", "false", "", None,
    0.5 + 0j, 0.5 + 1j, np.complex128(0.5),
    float("nan"), float("inf"), float("-inf"), np.float32("nan"),
    -0.01, 1.01, -10**400, 10**400, [], {}, np.array([0.5]),
])
def test_threshold_rejects_invalid_values_before_encoding(value):
    encoder = Mock(side_effect=AssertionError("must not encode"))
    with pytest.raises(ValueError, match="threshold"):
        SemanticCache(threshold=value, encoder=encoder)
    encoder.assert_not_called()


@pytest.mark.parametrize("threshold", [
    0, 1, 0.0, 1.0, 0.95, np.float32(0.5), np.float64(0.75),
    np.int64(1), Fraction(1, 2),
])
@pytest.mark.parametrize("guard", [True, False])
def test_valid_configuration_preserves_guard_and_semantic_branch(threshold, guard):
    encoder = Mock(side_effect=lambda _: np.array([1.0, 0.0]))
    cache = SemanticCache(threshold=threshold, require_same_numbers=guard, encoder=encoder)
    encoder.assert_not_called()
    assert cache.threshold == float(threshold)
    assert type(cache.threshold) is float
    assert cache.require_same_numbers is guard
    cache.put("Tính tổng 12 và 35", "synthetic stored answer", "local")
    same_numbers = cache.get("Hãy cộng 12 với 35")
    assert same_numbers.hit and same_numbers.match_type == "semantic"
    changed = cache.get("Hãy cộng 12 với 36")
    assert changed.hit is (not guard)
    assert changed.rejected_number_mismatch is guard
    if guard:
        assert changed.entry is None
    else:
        assert changed.match_type == "semantic"
        assert changed.entry.answer == "synthetic stored answer"
    assert encoder.call_count == 3


def test_defaults_and_proxy_constructor_caller_remain_compatible():
    from proxy.pipeline import ProxyPipeline

    factory = Mock(side_effect=AssertionError("no model clients"))
    encoder = Mock(side_effect=AssertionError("no embeddings at construction"))
    default = SemanticCache()
    assert default.threshold == 0.95
    assert default.require_same_numbers is True
    cache = SemanticCache(threshold=0.75, encoder=encoder)
    pipeline = ProxyPipeline(cache=cache, client_factory=factory)
    assert pipeline._caches["full"] is cache
    hint = pipeline._caches["hint"]
    assert hint.threshold == 0.75
    assert hint.require_same_numbers is True
    assert hint.encoder is encoder
    ProxyPipeline(client_factory=factory)
    with pytest.raises(ValueError, match="require_same_numbers=True"):
        ProxyPipeline(cache=SemanticCache(require_same_numbers=False), client_factory=factory)
    encoder.assert_not_called()
    factory.assert_not_called()
