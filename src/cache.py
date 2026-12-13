"""Math-safe semantic cache for Vietnamese math tutoring.

Key math-safety property:
In math word problems, changing a single number changes the answer even when
embedding cosine similarity is > 0.99. Therefore, SemanticCache supports:
1. Exact normalized-text lookup (fast path).
2. Cosine similarity lookup on L2-normalized embeddings (>= threshold), guarded
   by exact numeric-signature matching (require_same_numbers=True by default).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
import time
from typing import Any, Callable

import numpy as np

_NUMBER_RE = re.compile(r"(?<![A-Za-z_])-?\d+(?:[.,]\d+)?")
_WS_RE = re.compile(r"\s+")


def normalize_math_text(text: str) -> str:
    """Normalize whitespace and casing while preserving math symbols and numbers."""
    return _WS_RE.sub(" ", text.strip().lower())


def extract_number_signature(text: str) -> tuple[str, ...]:
    """Extract ordered numeric literals (normalizing decimal comma to dot) for math safety."""
    nums = []
    for match in _NUMBER_RE.findall(text):
        nums.append(match.replace(",", "."))
    return tuple(nums)


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError("Embedding vector must be non-empty and finite")
    norm = float(np.linalg.norm(arr))
    return arr / norm if norm > 0.0 else arr


@dataclass
class CacheEntry:
    question: str
    normalized: str
    numbers: tuple[str, ...]
    answer: str
    tier: str
    embedding: np.ndarray | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CacheLookupResult:
    hit: bool
    match_type: str | None  # "exact" | "semantic" | None
    similarity: float | None
    entry: CacheEntry | None
    latency_ms: float
    rejected_number_mismatch: bool = False


class SemanticCache:
    """In-memory math-safe semantic cache with optional embedding encoder."""

    def __init__(
        self,
        *,
        threshold: float = 0.95,
        require_same_numbers: bool = True,
        encoder: Callable[[str], np.ndarray] | None = None,
    ) -> None:
        if not (0.0 <= threshold <= 1.0) or not math.isfinite(threshold):
            raise ValueError("threshold must be a finite float in [0, 1]")
        self.threshold = float(threshold)
        self.require_same_numbers = bool(require_same_numbers)
        self.encoder = encoder
        self._entries: list[CacheEntry] = []
        self._exact_index: dict[str, CacheEntry] = {}
        self._matrix: np.ndarray | None = None
        self._matrix_entries: list[CacheEntry] = []
        self.hits = 0
        self.misses = 0
        self.number_mismatch_rejections = 0

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def hit_rate(self) -> float | None:
        total = self.hits + self.misses
        return (self.hits / total) if total > 0 else None

    def put(
        self,
        question: str,
        answer: str,
        tier: str,
        *,
        embedding: np.ndarray | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> CacheEntry:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        norm_text = normalize_math_text(question)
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
            metadata=dict(metadata or {}),
        )
        self._entries.append(entry)
        self._exact_index[norm_text] = entry

        if unit_vec is not None:
            self._matrix_entries.append(entry)
            row = unit_vec[None, :]
            if self._matrix is None:
                self._matrix = row
            else:
                if row.shape[1] != self._matrix.shape[1]:
                    raise ValueError(
                        f"Embedding dim mismatch: expected {self._matrix.shape[1]}, got {row.shape[1]}"
                    )
                self._matrix = np.vstack([self._matrix, row])
        return entry

    def get(
        self,
        question: str,
        *,
        embedding: np.ndarray | None = None,
    ) -> CacheLookupResult:
        t0 = time.perf_counter()
        if not isinstance(question, str) or not question.strip():
            self.misses += 1
            return CacheLookupResult(False, None, None, None, (time.perf_counter() - t0) * 1000.0)

        norm_text = normalize_math_text(question)
        exact = self._exact_index.get(norm_text)
        if exact is not None:
            self.hits += 1
            return CacheLookupResult(
                True, "exact", 1.0, exact, (time.perf_counter() - t0) * 1000.0
            )

        if self._matrix is None or not self._matrix_entries:
            self.misses += 1
            return CacheLookupResult(False, None, None, None, (time.perf_counter() - t0) * 1000.0)

        vec = embedding
        if vec is None and self.encoder is not None:
            vec = self.encoder(question)
        if vec is None:
            self.misses += 1
            return CacheLookupResult(False, None, None, None, (time.perf_counter() - t0) * 1000.0)

        q_vec = _l2_normalize(vec)
        sims = self._matrix @ q_vec
        order = np.argsort(sims)[::-1]
        q_nums = extract_number_signature(question)
        rejected_num = False

        for idx in order:
            sim = float(sims[int(idx)])
            if sim < self.threshold - 1e-12:
                break
            cand = self._matrix_entries[int(idx)]
            if self.require_same_numbers and cand.numbers != q_nums:
                rejected_num = True
                continue
            self.hits += 1
            return CacheLookupResult(
                True, "semantic", sim, cand, (time.perf_counter() - t0) * 1000.0
            )

        if rejected_num:
            self.number_mismatch_rejections += 1
        self.misses += 1
        return CacheLookupResult(
            False,
            None,
            float(sims[int(order[0])]) if len(order) else None,
            None,
            (time.perf_counter() - t0) * 1000.0,
            rejected_number_mismatch=rejected_num,
        )
