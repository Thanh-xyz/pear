"""Clock-deterministic tooling checks, not deployment performance assertions."""
import json

import numpy as np
import pandas as pd
import pytest

from examples import cache_lookup_scaling_offline as bench
from src.cache import CacheEntry


def clock_for(groups, durations=(0.001, 0.002, 0.003, 0.004)):
    # Each group repeats the same durations regardless of configuration order.
    values = []
    for _ in range(groups):
        for duration in durations:
            values.extend((0.0, duration))
    return iter(values).__next__


def test_units_percentiles_and_three_sizes():
    table = bench.run_benchmark(sizes=(2, 5, 9), dimension=8, warmup=2,
                                repeats=4, clock=clock_for(9))
    assert len(table) == 9
    assert set(table.query_type) == set(bench.QUERY_TYPES)
    assert table.correctness_checked.all()
    assert table.p50_ms.tolist() == pytest.approx([2.5] * 9)
    assert table.p95_ms.tolist() == pytest.approx([3.85] * 9)
    assert all(samples == [1., 2., 3., 4.] for samples in table.samples_ms)
    assert table.fixture_sha256.str.len().eq(64).all()


def test_reverse_order_fresh_state(monkeypatch):
    caches = []
    original = bench.SemanticCache

    def factory(**kwargs):
        cache = original(**kwargs)
        caches.append(cache)
        return cache

    monkeypatch.setattr(bench, "SemanticCache", factory)
    options = dict(dimension=8, warmup=2, repeats=4)
    forward = bench.run_benchmark(sizes=(2, 5, 9), clock=clock_for(9), **options)
    reverse = bench.run_benchmark(sizes=(9, 5, 2), clock=clock_for(9), **options)
    key = ["cache_size", "query_type"]
    pd.testing.assert_frame_equal(forward.sort_values(key).reset_index(drop=True),
                                  reverse.sort_values(key).reset_index(drop=True))
    assert len({id(cache) for cache in caches}) == 18
    for cache in caches:
        assert cache.hits + cache.misses == 7  # preflight + warmup + measured


@pytest.mark.parametrize("values", [(2., 1.), (0., float("nan")),
                                    (float("inf"), float("inf")),
                                    (-1e308, 1e308)])
def test_reject_invalid_timings(values):
    with pytest.raises(ValueError, match="invalid clock sample"):
        bench.run_benchmark(sizes=(1,), repeats=1, warmup=0,
                            clock=iter(values).__next__)


def test_only_get_inside_clock_brackets(monkeypatch):
    active = False
    calls = 0
    original_cache = bench.SemanticCache
    original_check = bench._check_result

    class GuardedCache(original_cache):
        def put(self, *args, **kwargs):
            assert not active
            return super().put(*args, **kwargs)

        def get(self, *args, **kwargs):
            nonlocal calls
            if active:
                calls += 1
            return super().get(*args, **kwargs)

    def check(*args):
        assert not active
        return original_check(*args)

    def clock():
        nonlocal active
        active = not active
        return 0. if active else 0.001

    monkeypatch.setattr(bench, "SemanticCache", GuardedCache)
    monkeypatch.setattr(bench, "_check_result", check)
    bench.run_benchmark(sizes=(2,), repeats=2, clock=clock)
    assert calls == 6
    assert not active


def test_incorrect_entry_rejected_before_timing(monkeypatch):
    original = bench.SemanticCache.get

    def wrong(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        if result.entry:
            entry = result.entry
            result.entry = CacheEntry(
                question=entry.question,
                normalized=entry.normalized,
                numbers=entry.numbers,
                answer=entry.answer,
                tier=entry.tier,
                embedding=entry.embedding,
                metadata={**entry.metadata, "id": "wrong-id"},
            )
        return result

    def unused_clock():
        pytest.fail("incorrect preflight must fail before clock")

    monkeypatch.setattr(bench.SemanticCache, "get", wrong)
    with pytest.raises(AssertionError, match="incorrect exact_hit"):
        bench.run_benchmark(sizes=(2,), clock=unused_clock)


def test_fixture_reproducible_seeded_and_encoder_closed():
    first = bench.make_fixture(5, 8, 120)
    assert first["hash"] == bench.make_fixture(5, 8, 120)["hash"]
    assert first["hash"] != bench.make_fixture(5, 8, 121)["hash"]
    with pytest.raises(AssertionError, match="must not generate"):
        bench.forbidden_encoder("any")


@pytest.mark.parametrize("kwargs", [{"sizes": ()}, {"sizes": (2, 2)},
                                   {"sizes": (0,)}, {"dimension": 3},
                                   {"repeats": 0}, {"warmup": -1}, {"seed": -1}])
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        bench.run_benchmark(**kwargs)


def test_real_clock_smoke_and_json(tmp_path):
    table = bench.run_benchmark(sizes=(2, 4, 8), repeats=2, warmup=1)
    timings = table[["p50_ms", "p95_ms"]].to_numpy()
    assert np.isfinite(timings).all()
    assert (timings >= 0).all()  # Deliberately no latency/SLA ceiling.
    output = tmp_path / "lookup.json"
    assert bench.main(["--sizes", "2", "4", "8", "--repeats", "2",
                       "--output", str(output)]) == 0
    payload = json.loads(output.read_text())
    assert len(payload["rows"]) == 9
    assert len(payload["cache_source_sha256"]) == 64
