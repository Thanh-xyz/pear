"""AP483: eager encoder validation with offline synthetic callable fixtures."""
from unittest.mock import Mock

import pytest

from src.cache import SemanticCache


@pytest.mark.parametrize("encoder", [
    True, False, 0, 1, 0.5, 1j, "", "encoder", [], [1], {}, {"encoder": 1},
])
def test_non_callable_encoder_rejected_at_construction(encoder):
    with pytest.raises(ValueError) as exc:
        SemanticCache(encoder=encoder)
    assert str(exc.value) == "encoder must be None or callable"


class RecordingEncoder:
    def __init__(self):
        self.calls = []

    def __call__(self, text):
        self.calls.append(text)
        return [1.0, 0.0]


class FalseyEncoder(RecordingEncoder):
    def __bool__(self):
        return False


class NoTruthTestEncoder(RecordingEncoder):
    def __bool__(self):
        raise AssertionError("encoder must not be truth-tested")


@pytest.mark.parametrize("factory", [
    RecordingEncoder, FalseyEncoder, NoTruthTestEncoder,
])
def test_callable_identity_lazy_use_and_exact_hit_bypass(factory):
    encoder = factory()
    cache = SemanticCache(encoder=encoder)
    assert cache.encoder is encoder
    assert encoder.calls == []
    # Empty-cache misses do not need an encoder either.
    assert not cache.get("Empty 7").hit
    assert encoder.calls == []
    entry = cache.put("Sum 7", "stored answer", "local")
    assert encoder.calls == ["Sum 7"]
    exact = cache.get("  Sum   7 ")
    assert exact.hit and exact.match_type == "exact" and exact.entry is entry
    assert encoder.calls == ["Sum 7"]
    semantic = cache.get("Paraphrase 7")
    assert semantic.hit and semantic.match_type == "semantic"
    assert semantic.entry is entry
    assert encoder.calls == ["Sum 7", "Paraphrase 7"]
    explicit = cache.get("Explicit 7", embedding=[1, 0])
    assert explicit.hit and explicit.entry is entry
    assert encoder.calls == ["Sum 7", "Paraphrase 7"]


def test_function_encoder_is_not_called_at_construction():
    def encoder(text):
        raise AssertionError("must not encode at construction")

    cache = SemanticCache(encoder=encoder)
    assert cache.encoder is encoder


def test_none_encoder_supports_exact_only_and_explicit_embeddings():
    cache = SemanticCache(encoder=None)
    assert cache.encoder is None
    exact_entry = cache.put("Exact 7", "exact answer", "local")
    assert exact_entry.embedding is None
    assert cache.get(" Exact  7 ").entry is exact_entry
    assert not cache.get("Missing 7").hit
    assert not cache.get("Missing 7", embedding=[1, 0]).hit
    semantic_entry = cache.put("Vector 7", "vector answer", "flash", embedding=[1, 0])
    assert not cache.get("Paraphrase 7").hit
    result = cache.get("Paraphrase 7", embedding=[1, 0])
    assert result.hit and result.match_type == "semantic"
    assert result.entry is semantic_entry


def test_proxy_preserves_callable_without_encoding():
    from proxy.pipeline import ProxyPipeline

    encoder = NoTruthTestEncoder()
    factory = Mock(side_effect=AssertionError("no model client allowed"))
    cache = SemanticCache(encoder=encoder)
    pipeline = ProxyPipeline(cache=cache, client_factory=factory)
    assert pipeline._caches["full"] is cache
    assert pipeline._caches["hint"].encoder is encoder
    assert encoder.calls == []
    factory.assert_not_called()
