"""Offline R4 inference for a Kaggle-exported three-head PhoBERT router."""
from __future__ import annotations

from collections.abc import Callable, Sequence
import math
from numbers import Integral, Real
from pathlib import Path
import re
from time import perf_counter
from typing import Any

import numpy as np

from src.routers.base import Router, _probabilities, _questions


_MATH_OR_WORD = re.compile(
    r"\\\$|\$\$.*?\$\$|\$(?:\\.|[^\\$])*\$|\\\(.*?\\\)|\\\[.*?\\\]"
    r"|\\begin\{(?P<env>\w+\*?)\}.*?\\end\{(?P=env)\}"
    r"|\\[a-zA-Z]+(?:\[[^\]]*\]|\{(?:[^{}]|\{[^{}]*\})*\})*"
    r"|(?:[a-zA-Z]\s+)?[^\s$\\]*[\d+*/^_=<>±×÷π%(){}²³\u2070-\u209f\u2190-\u22ff-]"
    r"[^\s$\\]*(?:\s+[a-zA-Z](?!\w))?"
    r"|(?P<word>[^\s$\\]+)",
    re.DOTALL,
)


def segment_vietnamese_for_phobert(
    text: str, *, segmenter: Callable[[str], str] | None = None
) -> str:
    """Segment prose only, keeping delimited TeX, commands and numeric expressions verbatim."""
    if segmenter is None:
        try:
            from pyvi import ViTokenizer
        except (ImportError, OSError):
            pass
        else:
            segmenter = ViTokenizer.tokenize

    def prose(span: str) -> str:
        normalized = re.sub(r"\s+", " ", span)
        if segmenter is None or not any(char.isalpha() for char in normalized):
            return normalized
        prefix = " " if normalized.startswith(" ") else ""
        suffix = " " if normalized.endswith(" ") else ""
        return prefix + segmenter(normalized.strip()).strip() + suffix

    parts = []
    start = 0
    for match in _MATH_OR_WORD.finditer(text):
        if match.lastgroup == "word":
            continue
        parts.extend((prose(text[start:match.start()]), match.group()))
        start = match.end()
    parts.append(prose(text[start:]))
    return "".join(parts).strip()


def _sigmoid(logits: np.ndarray) -> np.ndarray:
    """Evaluate both signs using only non-positive arguments to exp."""
    logits = np.asarray(logits, dtype=float)
    with np.errstate(under="ignore"):
        decay = np.exp(-np.abs(logits))
        return np.where(logits >= 0, 1.0, decay) / (1.0 + decay)


def _integer(value: int, name: str, minimum: int) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return int(value)


def _nonempty_questions(questions: Sequence[str]) -> list[str]:
    values = _questions(questions)
    if not values:
        raise ValueError("Questions must contain at least one nonempty string")
    return values


class PhoBERTRouter(Router):
    """Independent local, Flash and Pro correctness scores from a local checkpoint."""

    def __init__(
        self, *, model_dir: str | Path | None = None, max_length: int = 256,
        batch_size: int = 16, word_segment: bool = True, device: str = "cpu",
        temperature: float = 1.0, segmenter: Callable[[str], str] | None = None,
        logits_fn: Callable[[list[str]], np.ndarray] | None = None,
    ):
        self.max_length = _integer(max_length, "max_length", 8)
        self.batch_size = _integer(batch_size, "batch_size", 1)
        if (isinstance(temperature, (bool, np.bool_)) or not isinstance(temperature, Real)
                or not math.isfinite(temperature) or temperature <= 0):
            raise ValueError("temperature must be a finite positive number")
        self.temperature = float(temperature)
        self.model_dir = Path(model_dir) if model_dir is not None else None
        self.device = device
        self.word_segment = word_segment
        self.segmenter = segmenter
        self._logits_fn = logits_fn

    @property
    def is_loaded(self) -> bool:
        return self._logits_fn is not None

    def _load_local_checkpoint(self) -> None:
        if self.is_loaded:
            return
        hint = "Export the Kaggle checkpoint and tokenizer to models/phobert_router/ and set model_dir."
        if self.model_dir is None:
            raise RuntimeError(f"PhoBERT is not loaded. {hint}")
        if not self.model_dir.is_dir():
            raise FileNotFoundError(f"Missing PhoBERT checkpoint directory {self.model_dir}. {hint}")

        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as error:
            raise RuntimeError("Local PhoBERT inference requires torch and transformers") from error

        directory = str(self.model_dir)
        tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(directory, local_files_only=True)
        model.to(self.device)
        model.eval()

        def checkpoint_logits(batch: list[str]) -> np.ndarray:
            inputs = tokenizer(
                batch, padding=True, truncation=True, max_length=self.max_length, return_tensors="pt",
            )
            with torch.inference_mode():
                output = model(**{name: tensor.to(self.device) for name, tensor in inputs.items()})
                return output.logits.float().cpu().numpy()

        self._logits_fn = checkpoint_logits

    def predict_proba(self, questions: Sequence[str]) -> np.ndarray:
        values = _questions(questions)
        if not values:
            return np.empty((0, 3), dtype=float)
        if not self.is_loaded:
            self._load_local_checkpoint()

        scores = np.empty((len(values), 3), dtype=float)
        for start in range(0, len(values), self.batch_size):
            batch = values[start:start + self.batch_size]
            batch_scores = scores[start:start + self.batch_size]
            if self.word_segment:
                batch = [segment_vietnamese_for_phobert(text, segmenter=self.segmenter) for text in batch]
            logits = np.asarray(self._logits_fn(batch))
            if logits.shape != batch_scores.shape:
                raise ValueError(f"PhoBERT logits must have shape {batch_scores.shape}, got {logits.shape}")
            if logits.dtype.kind not in "iuf" or not np.isfinite(logits).all():
                raise ValueError("PhoBERT logits must be finite real numbers")
            with np.errstate(over="ignore", under="ignore"):
                batch_scores[:] = _sigmoid(logits.astype(float, copy=False) / self.temperature)
        return _probabilities(scores, len(values))

    def benchmark_latency_ms(self, questions: Sequence[str], *, warmup: int = 1) -> dict[str, Any]:
        """Time end-to-end single-question predictions, excluding warmup calls."""
        values = _nonempty_questions(questions)
        for _ in range(_integer(warmup, "warmup", 0)):
            self.predict_proba([values[0]])

        durations = []
        for question in values:
            start = perf_counter()
            self.predict_proba([question])
            durations.append((perf_counter() - start) * 1000.0)
        median, p95 = np.percentile(durations, [50, 95])
        return {
            "n": len(values),
            "mean_ms": float(np.mean(durations)),
            "p50_ms": float(median),
            "p95_ms": float(p95),
            "device": self.device,
            "word_segment": self.word_segment,
        }
