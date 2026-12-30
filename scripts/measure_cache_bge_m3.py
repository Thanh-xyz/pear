"""Offline BGE-M3 measurements for :class:`src.cache.SemanticCache`.

The BGE-M3 dependency is imported only by ``load_bge_m3``.  The command never
downloads a model: ``SentenceTransformer`` is constructed for CPU with
``local_files_only=True``.  Threshold selection is deliberately gated on a
pair file containing at least one confirmed ``same=true`` pair; number-changed
pairs generated from validation questions are adversarial probes, not
paraphrase labels.

Example (with a locally cached model)::

    .venv/bin/python scripts/measure_cache_bge_m3.py \
      --pairs reviewed_pairs.jsonl --output report.json

The ``--pairs`` format is JSONL with only the required fields ``q1``, ``q2``
and boolean ``same``.  No LLM, API, or network is used by this script.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, Iterable, Sequence

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.cache import SemanticCache  # noqa: E402


DEFAULT_VAL = ROOT / "data/processed/audits/2026-12-27/kaggle-bundle-v3/questions_all.jsonl"
DEFAULT_MODEL = "BAAI/bge-m3"
DEFAULT_THRESHOLDS = (0.80, 0.85, 0.90, 0.95, 0.98, 0.99)
_NUMBER_RE = re.compile(r"[-−]?\d+(?:[.,]\d+)?")


@dataclass(frozen=True)
class Pair:
    q1: str
    q2: str
    same: bool


def load_bge_m3(model_name: str = DEFAULT_MODEL) -> Any:
    """Load a cached SentenceTransformer on CPU without permitting downloads."""
    try:
        # This import must stay inside the loader: offline tests do not need the
        # optional package, and importing this module must not initialize it.
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise RuntimeError(
            "sentence-transformers is required only for the real BGE-M3 run"
        ) from exc
    try:
        return SentenceTransformer(
            model_name, device="cpu", local_files_only=True
        )
    except TypeError as exc:  # compatibility with older sentence-transformers
        if "local_files_only" not in str(exc):
            raise
        return SentenceTransformer(
            model_name,
            device="cpu",
            model_kwargs={"local_files_only": True},
        )


def load_val_questions(path: Path, limit: int = 100) -> list[str]:
    """Read only the first ``limit`` questions whose split is ``val``.

    Other fields, including labels and answers, are never consumed.  In
    particular, a test row is skipped and is not used to fill the val sample.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    questions: list[str] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON at {path}:{line_number}") from exc
            if not isinstance(row, dict) or row.get("split") != "val":
                continue
            question = row.get("question")
            if isinstance(question, str) and question.strip():
                questions.append(question)
            if len(questions) == limit:
                break
    return questions


def _increment_number(raw: str) -> str:
    """Increment a numeric token while retaining its sign and decimal shape."""
    sign = raw[:1] if raw[:1] in {"-", "−"} else ""
    body = raw[len(sign):]
    separator = "." if "." in body else ("," if "," in body else None)
    if separator is None:
        changed = str(int(body) + 1)
    else:
        integer, fraction = body.split(separator, 1)
        # Keep a stable visual shape where possible (e.g. 09.5 -> 10.5).
        changed_integer = str(int(integer) + 1).zfill(len(integer))
        changed = changed_integer + separator + fraction
    return sign + changed


def number_changed_question(question: str) -> str | None:
    """Return a deterministic one-number mutation, or ``None`` if absent."""
    match = _NUMBER_RE.search(question)
    if match is None:
        return None
    return question[:match.start()] + _increment_number(match.group()) + question[match.end():]


def generate_number_changed_pairs(questions: Sequence[str]) -> list[dict[str, Any]]:
    """Create deterministic negative pairs from question text only."""
    pairs: list[dict[str, Any]] = []
    for question in questions:
        changed = number_changed_question(question)
        if changed is not None and changed != question:
            pairs.append({"q1": question, "q2": changed, "same": False})
    return pairs


def read_pairs(path: Path) -> list[Pair]:
    """Read the explicit pair contract (q1, q2, same) from JSONL."""
    pairs: list[Pair] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid pair JSON at {path}:{line_number}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"pair at {path}:{line_number} must be an object")
            q1, q2, same = row.get("q1"), row.get("q2"), row.get("same")
            if (not isinstance(q1, str) or not q1.strip()
                    or not isinstance(q2, str) or not q2.strip()
                    or not isinstance(same, bool)):
                raise ValueError(
                    f"pair at {path}:{line_number} needs non-empty q1/q2 and boolean same"
                )
            pairs.append(Pair(q1=q1, q2=q2, same=same))
    return pairs


def _encode(encoder: Any, texts: Sequence[str]) -> np.ndarray:
    """Encode text with SentenceTransformer or a small offline fake encoder."""
    if not texts:
        return np.empty((0, 0), dtype=np.float32)
    if hasattr(encoder, "encode"):
        try:
            values = encoder.encode(
                list(texts), batch_size=32, convert_to_numpy=True,
                normalize_embeddings=False, show_progress_bar=False,
            )
        except TypeError:
            # Minimal fake embedders often accept just the text list.  This
            # fallback is for tests only; the real loader uses the first call.
            values = encoder.encode(list(texts))
    elif callable(encoder):
        values = [encoder(text) for text in texts]
    else:
        raise TypeError("encoder must be callable or expose encode")
    array = np.asarray(values, dtype=np.float64)
    if array.ndim == 1 and len(texts) == 1:
        array = array[None, :]
    if array.ndim != 2 or array.shape[0] != len(texts):
        raise ValueError("encoder must return one vector per question")
    if not np.all(np.isfinite(array)):
        raise ValueError("encoder returned non-finite embeddings")
    return array


def _stats(samples: Sequence[float]) -> dict[str, Any]:
    values = np.asarray(samples, dtype=np.float64)
    return {
        "n": int(values.size),
        "mean_ms": float(np.mean(values)),
        "p50_ms": float(np.percentile(values, 50)),
        "p95_ms": float(np.percentile(values, 95)),
        "min_ms": float(np.min(values)),
        "max_ms": float(np.max(values)),
    }


def measure_latency(
    encoder: Any,
    base_question: str,
    repeats: int = 20,
    threshold: float = 0.95,
) -> dict[str, Any]:
    """Measure semantic hit and miss lookup latency, excluding model loading."""
    if repeats <= 0:
        raise ValueError("repeats must be positive")
    base_vector = _encode(encoder, [base_question])[0]
    hit_cache = SemanticCache(threshold=threshold, require_same_numbers=True)
    hit_cache.put(base_question, "offline probe answer", "local", embedding=base_vector)
    # Punctuation/text changes the exact key but retains the same supplied
    # vector, so this exercises the semantic-hit path deterministically.
    hit_question = base_question + " [semantic-hit-probe]"
    miss_cache = SemanticCache(threshold=threshold, require_same_numbers=True)
    miss_cache.put(base_question, "offline probe answer", "local", embedding=base_vector)
    miss_question = base_question + " [semantic-miss-probe]"
    miss_vector = -np.asarray(base_vector, dtype=np.float64)

    hit_samples: list[float] = []
    miss_samples: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter()
        hit = hit_cache.get(hit_question, embedding=base_vector)
        hit_samples.append((time.perf_counter() - started) * 1000.0)
        if not hit.hit or hit.match_type != "semantic":
            raise AssertionError("semantic hit probe did not hit")
        started = time.perf_counter()
        miss = miss_cache.get(miss_question, embedding=miss_vector)
        miss_samples.append((time.perf_counter() - started) * 1000.0)
        if miss.hit:
            raise AssertionError("semantic miss probe unexpectedly hit")
    return {
        "threshold": float(threshold),
        "repeats": repeats,
        "hit": _stats(hit_samples),
        "miss": _stats(miss_samples),
        "hit_match_type": "semantic",
        "miss_match_type": None,
    }


def sweep_thresholds(
    pairs: Sequence[Pair],
    encoder: Any,
    thresholds: Iterable[float],
) -> list[dict[str, Any]]:
    """Evaluate true and false cache hits using the shared SemanticCache."""
    thresholds = [float(theta) for theta in thresholds]
    if any(not np.isfinite(theta) or not 0 <= theta <= 1 for theta in thresholds):
        raise ValueError("thresholds must be finite numbers in [0, 1]")
    texts = list(dict.fromkeys(text for pair in pairs for text in (pair.q1, pair.q2)))
    vectors = _encode(encoder, texts)
    by_text = dict(zip(texts, vectors, strict=True))
    rows: list[dict[str, Any]] = []
    for theta in thresholds:
        true_hits = false_hits = 0
        n_same = sum(pair.same for pair in pairs)
        n_different = len(pairs) - n_same
        for pair in pairs:
            cache = SemanticCache(threshold=theta, require_same_numbers=True)
            cache.put(pair.q1, "cached answer", "local", embedding=by_text[pair.q1])
            result = cache.get(pair.q2, embedding=by_text[pair.q2])
            if result.hit and pair.same:
                true_hits += 1
            elif result.hit and not pair.same:
                false_hits += 1
        rows.append({
            "theta": theta,
            "true_hits": true_hits,
            "n_same": n_same,
            "true_hit_rate": true_hits / n_same if n_same else None,
            "false_hits": false_hits,
            "n_different": n_different,
            "false_hit_rate": false_hits / n_different if n_different else None,
        })
    return rows


def select_theta(rows: Sequence[dict[str, Any]]) -> tuple[float | None, str]:
    """Choose a conservative theta only when both labelled pair classes exist."""
    if not rows or not any(row["n_same"] > 0 for row in rows):
        return None, "missing_paraphrase_pairs"
    if not any(row["n_different"] > 0 for row in rows):
        return None, "missing_number_changed_pairs"
    zero_false = [row for row in rows if row["false_hit_rate"] == 0]
    candidates = zero_false or list(rows)
    # Prefer recall, then lower false-hit rate, then a higher threshold as a
    # conservative tie-breaker.  This is a pair-sample heuristic, not a global
    # validation claim.
    best = max(candidates, key=lambda row: (
        row["true_hit_rate"],
        -(row["false_hit_rate"] or 0.0),
        row["theta"],
    ))
    return float(best["theta"]), "selected_from_explicit_pairs"


def _write_jsonl(path: Path, rows: Sequence[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def run_measurement(
    encoder: Any,
    *,
    val_path: Path = DEFAULT_VAL,
    pairs_path: Path | None = None,
    thresholds: Iterable[float] = DEFAULT_THRESHOLDS,
    latency_repeats: int = 20,
    generated_pairs_path: Path | None = None,
    model_name: str = DEFAULT_MODEL,
) -> dict[str, Any]:
    """Build the complete JSON-serialisable offline measurement report."""
    val_questions = load_val_questions(val_path, limit=100)
    generated = generate_number_changed_pairs(val_questions)
    if generated_pairs_path is not None:
        _write_jsonl(generated_pairs_path, generated)

    if val_questions:
        latency = measure_latency(encoder, val_questions[0], repeats=latency_repeats)
    else:
        latency = {"status": "missing_val_questions", "hit": None, "miss": None}

    if pairs_path is None or not pairs_path.exists():
        pairs_status = "missing"
        pairs: list[Pair] = []
        sweep: list[dict[str, Any]] = []
        selected_theta, selection_status = None, "missing_paraphrase_pairs"
    else:
        pairs = read_pairs(pairs_path)
        pairs_status = "loaded"
        sweep = sweep_thresholds(pairs, encoder, thresholds) if pairs else []
        selected_theta, selection_status = select_theta(sweep)

    return {
        "schema_version": 1,
        "mode": "offline_semantic_cache_measurement",
        "model": {
            "name": model_name,
            "device": "cpu",
            "local_files_only": True,
        },
        "val": {
            "path": str(val_path),
            "requested_questions": 100,
            "questions_used": len(val_questions),
            "number_changed_pairs": len(generated),
            "number_changed_pairs_skipped": len(val_questions) - len(generated),
        },
        "latency": latency,
        "pairs": {
            "path": str(pairs_path) if pairs_path is not None else None,
            "status": pairs_status,
            "pair_count": len(pairs),
            "paraphrase_pairs": sum(pair.same for pair in pairs),
            "number_changed_pairs": sum(not pair.same for pair in pairs),
            "thresholds": sweep,
            "selected_theta": selected_theta,
            "selection_status": selection_status,
        },
    }


def _parse_thresholds(value: str) -> list[float]:
    try:
        result = [float(item.strip()) for item in value.split(",") if item.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("thresholds must be comma-separated numbers") from exc
    if not result:
        raise argparse.ArgumentTypeError("thresholds cannot be empty")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, help="JSONL q1,q2,same pairs; no LLM generation")
    parser.add_argument("--val", type=Path, default=DEFAULT_VAL)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--thresholds", type=_parse_thresholds,
                        default=list(DEFAULT_THRESHOLDS))
    parser.add_argument("--latency-repeats", type=int, default=20)
    parser.add_argument("--generated-pairs", type=Path,
                        help="optional JSONL destination for deterministic number-changed pairs")
    parser.add_argument("--output", type=Path, help="optional JSON report destination")
    args = parser.parse_args(argv)
    try:
        encoder = load_bge_m3(args.model)
        report = run_measurement(
            encoder, val_path=args.val, pairs_path=args.pairs,
            thresholds=args.thresholds, latency_repeats=args.latency_repeats,
            generated_pairs_path=args.generated_pairs, model_name=args.model,
        )
    except (OSError, RuntimeError, TypeError, ValueError, AssertionError) as exc:
        parser.error(str(exc))
    encoded = json.dumps(report, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8", newline="")
    print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
