"""Math-safe semantic cache for Vietnamese math tutoring.

Key math-safety property:
In math word problems, changing a single number changes the answer even when
embedding cosine similarity is > 0.99. Therefore, SemanticCache supports:
1. Case-preserving, whitespace-normalized exact lookup (fast path).
2. Cosine similarity lookup on L2-normalized embeddings (>= threshold), guarded
   by exact numeric-signature matching (require_same_numbers=True by default).
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import math
from numbers import Real
import re
import time
from threading import Lock
from typing import Any, Callable

import numpy as np

# Digits inside identifiers/subscripts and next to units are significant too.
# Do not skip the start of an attached digit run and then match only its suffix.
_NUMBER_RE = re.compile(r"[-−]?\d+(?:[.,]\d+)?")
_WS_RE = re.compile(r"\s+")


def normalize_math_text(text: str) -> str:
    """Legacy lowercase normalization; not a safe exact key for math symbols."""
    return _WS_RE.sub(" ", text.strip().lower())


def _exact_math_key(text: str) -> str:
    """Collapse whitespace only; never infer equivalence of mathematical symbols."""
    return _WS_RE.sub(" ", text.strip())


def extract_number_signature(text: str) -> tuple[str, ...]:
    """Extract ordered digit runs, including those attached to letters or underscores.

    Preserve optional ASCII '-' or U+2212 '−' verbatim (they remain distinct
    signatures); decimal comma becomes dot. Only an immediately adjacent sign
    is captured. Other dashes are not signs here, and binary subtraction is not
    parsed or evaluated. Identifier
    digits such as x12 and a_2 are significant; this is a conservative lexical
    guard, not an expression parser or a proof of mathematical equivalence.
    """
    nums = []
    for match in _NUMBER_RE.findall(text):
        nums.append(match.replace(",", "."))
    return tuple(nums)


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    # Reject the complex domain before float conversion can discard imaginary
    # components, including complex-typed vectors whose imaginary part is zero.
    if np.iscomplexobj(vec):
        raise ValueError("Embedding vector must be real-valued; complex vectors are not supported")
    try:
        # Casting extended-precision arrays can otherwise emit RuntimeWarning
        # and produce inf; oversized Python integers instead raise OverflowError.
        # Keep both failures inside the same data-domain validation boundary,
        # independent of the caller's NumPy warning/error policy.
        with np.errstate(over="raise", invalid="raise"):
            arr = np.array(vec, dtype=np.float64, copy=True)
    except (OverflowError, FloatingPointError, TypeError, ValueError) as exc:
        raise ValueError("Embedding vector conversion to finite float64 failed") from exc
    if arr.ndim != 1 or arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError("Embedding vector must be one-dimensional, non-empty and finite")
    # Scale first: even a finite vector can overflow a naive L2 norm.
    scale = float(np.max(np.abs(arr)))
    if scale == 0.0:
        raise ValueError("Embedding vector must have non-zero norm; cosine is undefined for zero vectors")
    arr /= scale
    arr /= np.linalg.norm(arr)
    unit = arr.astype(np.float32)
    unit.setflags(write=False)
    return unit


@dataclass(frozen=True, init=False)
class CacheEntry:
    """Published payload: immutable fields and detached metadata reads.

    Embeddings have immutable bytes backing, not merely a writeable=False flag
    on an owned NumPy allocation. Metadata follows deepcopy semantics; callers
    should supply ordinary data containers rather than custom copy hooks.
    """

    question: str
    normalized: str
    numbers: tuple[str, ...]
    answer: str
    tier: str
    embedding: np.ndarray | None = None
    _metadata: dict[str, Any] = field(default_factory=dict, repr=False)

    def __init__(
        self,
        question: str,
        normalized: str,
        numbers: tuple[str, ...],
        answer: str,
        tier: str,
        embedding: np.ndarray | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        object.__setattr__(self, "question", question)
        object.__setattr__(self, "normalized", normalized)
        object.__setattr__(self, "numbers", tuple(numbers))
        object.__setattr__(self, "answer", answer)
        object.__setattr__(self, "tier", tier)
        # A caller cannot re-enable writes, including through ndarray.base.
        owned = (None if embedding is None else
                 np.frombuffer(embedding.tobytes(), dtype=embedding.dtype)
                 .reshape(embedding.shape))
        object.__setattr__(self, "embedding", owned)
        object.__setattr__(self, "_metadata", deepcopy(metadata if metadata is not None else {}))

    @property
    def metadata(self) -> dict[str, Any]:
        """Return a detached, recursively copied metadata snapshot."""
        return deepcopy(self._metadata)


@dataclass
class CacheLookupResult:
    hit: bool
    match_type: str | None  # "exact" | "semantic" | None
    similarity: float | None
    entry: CacheEntry | None
    latency_ms: float
    rejected_number_mismatch: bool = False


class SemanticCache:
    """Thread-safe cache; lookups use a coherent, copy-on-write snapshot.

    Caller encoders run outside the lock. Published entries have immutable fields
    and embeddings; metadata reads return defensive copies. Concurrent misses may independently compute answers;
    this cache does not provide single-flight inference.

    Configuration is strict: threshold is a finite real scalar in [0, 1]
    (integers 0/1 accepted, booleans and strings rejected), and
    require_same_numbers must be a Python bool; encoder must be None or callable.
    Callable encoders are retained without invocation or truth-testing.
    Invalid configuration raises
    ValueError before any encoder use; no string/truthiness coercion is applied.
    """

    def __init__(
        self,
        *,
        threshold: float = 0.95,
        require_same_numbers: bool = True,
        encoder: Callable[[str], np.ndarray] | None = None,
    ) -> None:
        if (isinstance(threshold, (bool, np.bool_))
                or not isinstance(threshold, Real)
                or not (0 <= threshold <= 1)
                or not math.isfinite(threshold)):
            raise ValueError("threshold must be a finite real number in [0, 1], not bool")
        if not isinstance(require_same_numbers, bool):
            raise ValueError("require_same_numbers must be a bool")
        if encoder is not None and not callable(encoder):
            raise ValueError("encoder must be None or callable")
        self.threshold = float(threshold)
        self.require_same_numbers = require_same_numbers
        self.encoder = encoder
        self._lock = Lock()
        self._entries: list[CacheEntry] = []
        self._exact_index: dict[str, CacheEntry] = {}
        self._matrix: np.ndarray | None = None
        self._matrix_entries: list[CacheEntry] = []
        self.hits = 0
        self.misses = 0
        self.number_mismatch_rejections = 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    @property
    def hit_rate(self) -> float | None:
        with self._lock:
            total = self.hits + self.misses
            return (self.hits / total) if total > 0 else None

    def _record_lookup(self, *, hit: bool, rejected_numbers: bool = False) -> None:
        with self._lock:
            if hit:
                self.hits += 1
            else:
                self.misses += 1
                if rejected_numbers:
                    self.number_mismatch_rejections += 1

    def put(
        self,
        question: str,
        answer: str,
        tier: str,
        *,
        embedding: np.ndarray | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> CacheEntry:
        """Upsert one active entry per case-preserving exact key, atomically.

        Replace the entire payload, including its semantic row. With no supplied
        embedding, the configured encoder is used; absent both, replacement is
        exact-only. Failures leave the published snapshot unchanged. Readers
        already holding an earlier snapshot may still finish against that view.
        Answer must be a non-blank string (stored verbatim), and tier must be
        local, flash or pro. Invalid payloads raise ValueError before encoding.
        Semantic embeddings must be real, finite and non-zero (cosine needs a direction).
        """
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("answer must be a non-empty string")
        if not isinstance(tier, str) or tier not in ("local", "flash", "pro"):
            raise ValueError("tier must be one of local, flash, pro")
        norm_text = normalize_math_text(question)
        exact_key = _exact_math_key(question)
        nums = extract_number_signature(question)
        vec = embedding
        if vec is None and self.encoder is not None:
            vec = self.encoder(question)
        unit_vec = _l2_normalize(vec) if vec is not None else None

        entry = CacheEntry(
            question=question,
            normalized=norm_text,
            numbers=nums,
            answer=answer,
            tier=tier,
            embedding=unit_vec,
            metadata=metadata,
        )
        with self._lock:
            matrix = self._matrix
            matrix_entries = self._matrix_entries
            previous = self._exact_index.get(exact_key)
            if unit_vec is not None:
                row = unit_vec[None, :]
                if matrix is not None and row.shape[1] != matrix.shape[1]:
                    raise ValueError(
                        f"Embedding dim mismatch: expected {matrix.shape[1]}, got {row.shape[1]}"
                    )
            if previous is not None and previous.embedding is not None:
                # Never mutate a row in place: in-flight readers may still
                # hold the old matrix and its matching entry list.
                keep = [i for i, candidate in enumerate(matrix_entries)
                        if candidate is not previous]
                matrix = matrix[keep] if keep else None
                matrix_entries = [matrix_entries[i] for i in keep]
            if unit_vec is not None:
                row = unit_vec[None, :]
                # vstack stages an owned allocation even for a sole replacement.
                if previous is not None and matrix is None:
                    matrix = np.vstack([row])
                else:
                    matrix = row if matrix is None else np.vstack([matrix, row])
                matrix.setflags(write=False)
                matrix_entries = [*matrix_entries, entry]
            elif matrix is not None:
                matrix.setflags(write=False)
            # Stage every potentially failing allocation before publishing.
            entries = ([entry if candidate is previous else candidate
                        for candidate in self._entries] if previous is not None
                       else [*self._entries, entry])
            exact_index = {**self._exact_index, exact_key: entry}
            self._entries = entries
            self._exact_index = exact_index
            self._matrix = matrix
            self._matrix_entries = matrix_entries
        return entry

    def get(
        self,
        question: str,
        *,
        embedding: np.ndarray | None = None,
    ) -> CacheLookupResult:
        """Exact hits bypass embedding/encoder; semantic vectors must be non-zero.

        Explicit embeddings are validated on a non-exact lookup even when no
        semantic rows exist. An encoder is only needed when rows are available.
        Published cosine scores are clipped to [-1, 1] for float32 roundoff;
        ranking and threshold decisions retain the original computed scores.
        """
        t0 = time.perf_counter()
        if not isinstance(question, str) or not question.strip():
            self._record_lookup(hit=False)
            return CacheLookupResult(False, None, None, None, (time.perf_counter() - t0) * 1000.0)

        exact_key = _exact_math_key(question)
        with self._lock:
            exact = self._exact_index.get(exact_key)
            matrix = self._matrix
            matrix_entries = self._matrix_entries
        if exact is not None:
            self._record_lookup(hit=True)
            return CacheLookupResult(
                True, "exact", 1.0, exact, (time.perf_counter() - t0) * 1000.0
            )

        vec = embedding
        if vec is None and self.encoder is not None and matrix is not None:
            vec = self.encoder(question)
        if vec is None:
            self._record_lookup(hit=False)
            return CacheLookupResult(False, None, None, None, (time.perf_counter() - t0) * 1000.0)

        q_vec = _l2_normalize(vec)
        if matrix is None or not matrix_entries:
            self._record_lookup(hit=False)
            return CacheLookupResult(False, None, None, None, (time.perf_counter() - t0) * 1000.0)
        if q_vec.shape[0] != matrix.shape[1]:
            raise ValueError(
                f"Embedding dim mismatch: expected {matrix.shape[1]}, got {q_vec.shape[0]}"
            )
        sims = matrix @ q_vec
        order = np.argsort(sims)[::-1]
        q_nums = extract_number_signature(question)
        rejected_num = False

        for idx in order:
            sim = float(sims[int(idx)])
            if sim < self.threshold - 1e-12:
                break
            cand = matrix_entries[int(idx)]
            if self.require_same_numbers and cand.numbers != q_nums:
                rejected_num = True
                continue
            self._record_lookup(hit=True)
            return CacheLookupResult(
                True, "semantic", max(-1.0, min(1.0, sim)), cand,
                (time.perf_counter() - t0) * 1000.0
            )

        self._record_lookup(hit=False, rejected_numbers=rejected_num)
        return CacheLookupResult(
            False,
            None,
            max(-1.0, min(1.0, float(sims[int(order[0])])) ) if len(order) else None,
            None,
            (time.perf_counter() - t0) * 1000.0,
            rejected_number_mismatch=rejected_num,
        )
