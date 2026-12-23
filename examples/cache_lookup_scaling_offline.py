"""Synthetic lookup-only SemanticCache microbenchmark; no model or network."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
from time import perf_counter
from typing import Callable

import numpy as np
import pandas as pd

from src.cache import SemanticCache


THETA = 0.95  # Fixture constant only, never a production recommendation.
QUERY_TYPES = ("exact_hit", "semantic_hit", "miss")


def _integer(name: str, value: int, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")


def make_fixture(size: int, dimension: int, seed: int) -> dict:
    """Reserve orthogonal target/miss axes; random distractors cannot win."""
    _integer("size", size, 1)
    _integer("dimension", dimension, 4)
    _integer("seed", seed, 0)
    rng = np.random.default_rng(seed)
    vectors = rng.normal(size=(size, dimension)).astype(np.float32)
    vectors[:, :2] = 0
    vectors[0] = 0
    vectors[0, 0] = 1
    semantic = np.zeros(dimension, dtype=np.float32)
    semantic[0], semantic[2] = 0.99, 0.1
    miss = np.zeros(dimension, dtype=np.float32)
    miss[1] = 1
    payload = {
        "version": 1, "seed": seed, "dimension": dimension, "size": size,
        "threshold": THETA, "vectors": vectors.tolist(),
        "queries": [
            ["exact_hit", "fixture item 0", vectors[0].tolist(), "entry-0"],
            ["semantic_hit", "fixture paraphrase 0", semantic.tolist(), "entry-0"],
            ["miss", "unrelated fixture", miss.tolist(), None],
        ],
    }
    digest = sha256(json.dumps(payload, sort_keys=True, allow_nan=False,
                               separators=(",", ":")).encode()).hexdigest()
    return {"vectors": vectors, "queries": payload["queries"], "hash": digest}


def forbidden_encoder(_text: str) -> np.ndarray:
    """Fake encoder fails closed if a precomputed embedding is omitted."""
    raise AssertionError("benchmark must not generate embeddings during lookup")


def _check_result(result, query_type: str, expected_id: str | None) -> None:
    returned_id = result.entry.metadata.get("id") if result.entry else None
    expected_match = {"exact_hit": "exact", "semantic_hit": "semantic", "miss": None}
    if (returned_id != expected_id or result.hit != (expected_id is not None)
            or result.match_type != expected_match[query_type]):
        raise AssertionError(f"incorrect {query_type}: returned {returned_id!r}")


def run_benchmark(*, sizes=(16, 128, 512), dimension: int = 32, seed: int = 120,
                  warmup: int = 3, repeats: int = 30,
                  clock: Callable[[], float] = perf_counter) -> pd.DataFrame:
    """Time only public get (including its own bookkeeping), in milliseconds.

    Each (size, query type) has a fresh cache, including on reordered runs.
    Vector creation, put, warmup and correctness checks are never timed.
    """
    _integer("warmup", warmup, 0)
    _integer("repeats", repeats, 1)
    sizes = tuple(sizes)
    if not sizes or len(set(sizes)) != len(sizes):
        raise ValueError("sizes must be nonempty and unique")
    rows = []
    for size in sizes:
        fixture = make_fixture(size, dimension, seed)
        for query_type, text, vector, expected_id in fixture["queries"]:
            cache = SemanticCache(threshold=THETA, require_same_numbers=True,
                                  encoder=forbidden_encoder)
            for i, embedding in enumerate(fixture["vectors"]):
                cache.put(f"fixture item {i}", f"synthetic answer {i}", "local",
                          embedding=embedding, metadata={"id": f"entry-{i}"})
            if len(cache) != size or cache.hits != 0 or cache.misses != 0:
                raise AssertionError("cache must be fresh and fully populated")
            query_vector = np.asarray(vector, dtype=np.float32)
            # Preflight correctness even when warmup=0.
            _check_result(cache.get(text, embedding=query_vector), query_type, expected_id)
            for _ in range(warmup):
                _check_result(cache.get(text, embedding=query_vector), query_type, expected_id)
            samples = []
            for _ in range(repeats):
                start = clock()
                result = cache.get(text, embedding=query_vector)
                end = clock()
                # No checking, percentile computation or embedding work in bracket.
                _check_result(result, query_type, expected_id)
                elapsed_ms = (end - start) * 1000.0
                if (not math.isfinite(start) or not math.isfinite(end)
                        or not math.isfinite(elapsed_ms) or elapsed_ms < 0):
                    raise ValueError("invalid clock sample: finite nonnegative duration required")
                samples.append(elapsed_ms)
            p50, p95 = np.percentile(samples, [50, 95], method="linear")
            rows.append({
                "cache_size": size, "dimension": dimension, "query_type": query_type,
                "warmup": warmup, "preflight": 1, "repeats": repeats, "seed": seed,
                "fixture_sha256": fixture["hash"], "threshold_fixture_only": THETA,
                "expected_id": expected_id, "correctness_checked": True,
                "p50_ms": float(p50), "p95_ms": float(p95), "samples_ms": samples,
                "scope": "lookup-only", "percentile_method": "linear",
            })
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[16, 128, 512])
    parser.add_argument("--dimension", type=int, default=32)
    parser.add_argument("--seed", type=int, default=120)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    frame = run_benchmark(sizes=args.sizes, dimension=args.dimension, seed=args.seed,
                          warmup=args.warmup, repeats=args.repeats)
    payload = {
        "scope": "synthetic local lookup-only; not end-to-end or SLA evidence",
        "clock": "time.perf_counter seconds converted to ms",
        "python": platform.python_version(), "numpy": np.__version__,
        "pandas": pd.__version__, "platform": platform.platform(),
        "cache_source_sha256": sha256(Path(SemanticCache.__module__.replace(".", "/")
                                                   + ".py").read_bytes()).hexdigest(),
        "rows": frame.to_dict(orient="records"),
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(frame.drop(columns=["samples_ms"]).to_string(index=False))
    if not args.output:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
