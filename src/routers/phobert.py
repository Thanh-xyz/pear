"""Offline R4 inference for a Kaggle-exported three-head PhoBERT router."""
from __future__ import annotations

from collections.abc import Callable, Sequence
import math
from numbers import Integral, Real
from pathlib import Path
import re
from time import perf_counter
from typing import Any

from threading import Lock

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
    """Segment prose only, preserving math; segmenters must return nonblank strings."""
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
        segmented = segmenter(normalized.strip())
        if not isinstance(segmented, str):
            raise TypeError("segmenter output must be a nonempty string (not whitespace-only)")
        segmented = segmented.strip()
        if not segmented:
            raise ValueError("segmenter output must be a nonempty string (not whitespace-only)")
        return prefix + segmented + suffix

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


_SUPPORTED_BACKENDS = ("pytorch", "pytorch_int8", "onnx")


def _resolve_onnx_path(model_dir: Path, hint: str) -> Path:
    """Locate the exported ONNX graph inside model_dir, failing closed if missing or ambiguous."""
    default_path = model_dir / "model.onnx"
    if default_path.is_file():
        return default_path
    onnx_files = sorted(model_dir.glob("*.onnx"))
    if len(onnx_files) == 1:
        return onnx_files[0]
    if len(onnx_files) > 1:
        raise RuntimeError(f"Multiple .onnx files found in {model_dir}; expected model.onnx")
    raise FileNotFoundError(f"Missing ONNX model file (expected model.onnx) in {model_dir}. {hint}")


class PhoBERTRouter(Router):
    """Independent local, Flash and Pro correctness scores from a local checkpoint.

    ``device`` must be a nonblank string, passed through unchanged to PyTorch;
    the ONNX and PyTorch int8 backends only accept the exact string ``"cpu"``.
    Device availability and PyTorch-specific names are resolved by the backend.
    """

    def __init__(
        self, *, model_dir: str | Path | None = None, max_length: int = 256,
        batch_size: int = 16, word_segment: bool = True, device: str = "cpu",
        backend: str = "pytorch", temperature: float = 1.0,
        segmenter: Callable[[str], str] | None = None,
        logits_fn: Callable[[list[str]], np.ndarray] | None = None,
    ):
        if type(word_segment) is not bool:
            raise ValueError("word_segment must be a Python bool")
        if segmenter is not None and not callable(segmenter):
            raise ValueError("segmenter must be None or callable")
        if logits_fn is not None and not callable(logits_fn):
            raise ValueError("logits_fn must be None or callable")
        self.max_length = _integer(max_length, "max_length", 8)
        self.batch_size = _integer(batch_size, "batch_size", 1)
        if not isinstance(backend, str) or backend not in _SUPPORTED_BACKENDS:
            raise ValueError(f"backend must be one of {_SUPPORTED_BACKENDS}, got {backend!r}")
        if not isinstance(device, str) or not device.strip():
            raise ValueError("device must be a nonempty string (not whitespace-only)")
        if backend in ("pytorch_int8", "onnx") and device != "cpu":
            raise ValueError(f"{backend} backend only supports device='cpu'")
        if isinstance(temperature, (bool, np.bool_)) or not isinstance(temperature, Real):
            raise ValueError("temperature must be a finite positive number")
        try:
            converted_temperature = float(temperature)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("temperature must be a finite positive number") from error
        if not math.isfinite(converted_temperature) or converted_temperature <= 0:
            raise ValueError("temperature must be a finite positive number")
        self.temperature = converted_temperature
        self.model_dir = Path(model_dir) if model_dir is not None else None
        self.device = device
        self.backend = backend
        self.word_segment = word_segment
        self.segmenter = segmenter
        self._logits_fn = logits_fn
        self._load_lock = Lock()
        self.checkpoint_metadata: dict[str, Any] = {}

    @property
    def is_loaded(self) -> bool:
        return self._logits_fn is not None

    def _load_pytorch_logits_fn(self) -> Callable[[list[str]], np.ndarray]:
        directory = str(self.model_dir)
        from src.routers.phobert_checkpoint import MANIFEST, load_notebook_checkpoint
        custom_checkpoint = (self.model_dir / MANIFEST).is_file()
        if custom_checkpoint:
            if self.device != "cpu":
                raise ValueError("Notebook custom checkpoint only supports device='cpu'")
            tokenizer, model, self.checkpoint_metadata = load_notebook_checkpoint(self.model_dir)

        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as error:
            raise RuntimeError("Local PhoBERT inference requires torch and transformers") from error

        if not custom_checkpoint:
            tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True)
            model = AutoModelForSequenceClassification.from_pretrained(directory, local_files_only=True)
        model.to(self.device)
        model.eval()
        if self.backend == "pytorch_int8":
            ao_quant = getattr(getattr(torch, "ao", None), "quantization", None)
            quantize_dynamic = getattr(ao_quant, "quantize_dynamic", None)
            if quantize_dynamic is None:
                quantize_dynamic = getattr(getattr(torch, "quantization", None), "quantize_dynamic", None)
            if quantize_dynamic is None:
                raise RuntimeError("pytorch_int8 backend requires torch.ao.quantization.quantize_dynamic")
            model = quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)

        def checkpoint_logits(batch: list[str]) -> np.ndarray:
            inputs = tokenizer(
                batch, padding=True, truncation=True, max_length=self.max_length, return_tensors="pt",
            )
            if "input_ids" not in inputs:
                raise RuntimeError("Tokenizer output missing PyTorch input_ids")
            # Inspect without casting or replacing the tensors forwarded below.
            # Do not infer a vocabulary bound from tokenizer/model defaults.
            token_shape = None
            for name in ["input_ids", *(key for key in inputs if key != "input_ids")]:
                try:
                    values = np.asarray(inputs[name].cpu().numpy())
                except (AttributeError, TypeError, ValueError, OverflowError) as error:
                    raise ValueError(f"PyTorch input {name!r} must be an integer tensor") from error
                if values.dtype.kind not in "iu":
                    raise ValueError(f"PyTorch input {name!r} must have an integer dtype (not bool)")
                if values.ndim != 2 or values.shape[0] != len(batch) or values.shape[1] == 0:
                    raise ValueError(
                        f"PyTorch input {name!r} must have shape (batch={len(batch)}, tokens>0), "
                        f"got {values.shape}"
                    )
                if values.shape[1] > self.max_length:
                    raise ValueError(
                        f"PyTorch input {name!r} token length {values.shape[1]} "
                        f"exceeds max_length={self.max_length}"
                    )
                if token_shape is not None and values.shape != token_shape:
                    raise ValueError(f"PyTorch input {name!r} shape {values.shape} does not match {token_shape}")
                token_shape = values.shape
                if name in {"input_ids", "token_type_ids"} and np.any(values < 0):
                    raise ValueError(f"PyTorch input {name!r} must contain only non-negative token IDs")
                if name == "attention_mask":
                    if not np.all((values == 0) | (values == 1)):
                        raise ValueError("PyTorch input 'attention_mask' must contain only 0 or 1")
                    if not np.all(np.any(values == 1, axis=1)):
                        raise ValueError("PyTorch input 'attention_mask' must attend at least one token per row")
            with torch.inference_mode():
                output = model(**{name: tensor.to(self.device) for name, tensor in inputs.items()})
                raw_logits = getattr(output, "logits", None)
                if raw_logits is None:
                    raise ValueError("PyTorch output must provide logits")
                # Preserve the original dtype: float() would discard imaginary
                # components, accept bools and overflow finite float64 values.
                # NumPy cannot represent bfloat16; widening it to float32 is
                # lossless (unlike narrowing arbitrary floating-point tensors).
                if str(getattr(raw_logits, "dtype", None)) == "torch.bfloat16":
                    raw_logits = raw_logits.float()
                try:
                    logits = np.asarray(raw_logits.cpu().numpy())
                except (AttributeError, TypeError, ValueError, OverflowError) as error:
                    raise ValueError("PyTorch logits must be a finite floating tensor") from error
                if logits.dtype.kind != "f" or not np.isfinite(logits).all():
                    raise ValueError("PyTorch logits must be finite real floating numbers")
                if logits.shape != (len(batch), 3):
                    raise ValueError(
                        f"PyTorch logits must have shape {(len(batch), 3)}, got {logits.shape}"
                    )
                return logits

        return checkpoint_logits

    def _load_onnx_logits_fn(self, hint: str) -> Callable[[list[str]], np.ndarray]:
        """Load CPU inference with name, dtype and shape preflight checks.

        Missing/None shape means undeclared rank (legacy compatibility).
        Declared shapes must be lists/tuples of rank two: nonnegative integer
        dimensions are static, while strings and None are dynamic. Symbolic
        names do not impose equality constraints between dimensions. Other
        containers/dimension types, bools and negative sizes are unsupported.
        Every static dimension is checked against each actual tokenizer batch,
        including the shorter final batch; no implicit padding or reshaping.
        """
        onnx_path = _resolve_onnx_path(self.model_dir, hint)
        try:
            import onnxruntime as ort
            from transformers import AutoTokenizer
        except ImportError as error:
            raise RuntimeError("ONNX PhoBERT inference requires onnxruntime and transformers") from error

        tokenizer = AutoTokenizer.from_pretrained(str(self.model_dir), local_files_only=True)
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        input_metadata = session.get_inputs()
        if not input_metadata:
            raise RuntimeError(
                f"ONNX model {onnx_path} reports no inputs; missing required input 'input_ids'"
            )
        supported_dtypes = {"tensor(int32)": np.dtype(np.int32),
                            "tensor(int64)": np.dtype(np.int64)}
        input_dtypes = {}
        input_shapes = {}
        for index, inp in enumerate(input_metadata):
            name = getattr(inp, "name", None)
            if not isinstance(name, str) or not name.strip():
                raise RuntimeError(
                    f"ONNX model {onnx_path} input metadata at index {index} "
                    f"has missing or invalid name {name!r}; expected a nonempty string"
                )
            if name in input_dtypes:
                raise RuntimeError(
                    f"ONNX model {onnx_path} input metadata at index {index} "
                    f"has duplicate name {name!r}"
                )
            declared_type = getattr(inp, "type", None)
            if not isinstance(declared_type, str) or declared_type not in supported_dtypes:
                raise RuntimeError(
                    f"ONNX input {name!r} has missing or unsupported dtype metadata "
                    f"{declared_type!r}; expected tensor(int32) or tensor(int64)"
                )
            input_dtypes[name] = supported_dtypes[declared_type]
            shape = getattr(inp, "shape", None)
            if shape is not None:
                if not isinstance(shape, (list, tuple)):
                    raise RuntimeError(f"ONNX input {name!r} has unsupported shape metadata {shape!r}")
                if len(shape) != 2:
                    raise RuntimeError(f"ONNX input {name!r} shape metadata must have rank 2, got {shape!r}")
                for dim in shape:
                    if dim is None or isinstance(dim, str):
                        continue
                    if (isinstance(dim, (bool, np.bool_))
                            or not isinstance(dim, (int, np.integer)) or dim < 0):
                        raise RuntimeError(f"ONNX input {name!r} has unsupported shape dimension {dim!r}")
                shape = tuple(shape)
            input_shapes[name] = shape
        if "input_ids" not in input_dtypes:
            raise RuntimeError(
                f"ONNX model {onnx_path} input metadata is missing required input 'input_ids'"
            )
        input_names = list(input_dtypes)

        def onnx_logits(batch: list[str]) -> np.ndarray:
            encoded = tokenizer(
                batch, padding=True, truncation=True, max_length=self.max_length, return_tensors="np",
            )
            missing = [name for name in input_names if name not in encoded]
            if missing:
                raise RuntimeError(f"Tokenizer output missing ONNX inputs: {missing}")
            # Validate before casting: astype/asarray(dtype=...) can silently
            # truncate floats, accept strings/bools or wrap unsigned integers.
            feed = {}
            token_shape = None
            for name in input_names:
                try:
                    values = np.asarray(encoded[name])
                except (TypeError, ValueError, OverflowError) as error:
                    raise ValueError(f"ONNX input {name!r} must be a rectangular integer tensor") from error
                if values.dtype.kind not in "iu":
                    raise ValueError(f"ONNX input {name!r} must have an integer dtype (not bool)")
                if values.ndim != 2 or values.shape[0] != len(batch) or values.shape[1] == 0:
                    raise ValueError(
                        f"ONNX input {name!r} must have shape (batch={len(batch)}, tokens>0), "
                        f"got {values.shape}"
                    )
                if values.shape[1] > self.max_length:
                    raise ValueError(
                        f"ONNX input {name!r} token length {values.shape[1]} "
                        f"exceeds max_length={self.max_length}"
                    )
                if token_shape is not None and values.shape != token_shape:
                    raise ValueError(f"ONNX input {name!r} shape {values.shape} does not match {token_shape}")
                token_shape = values.shape
                declared_shape = input_shapes[name]
                if declared_shape is not None:
                    for axis, (declared, actual) in enumerate(zip(declared_shape, values.shape)):
                        if isinstance(declared, (int, np.integer)) and declared != actual:
                            raise ValueError(
                                f"ONNX input {name!r} shape {values.shape} does not match "
                                f"static dimension {axis}: expected {declared}, got {actual}"
                            )
                target_dtype = input_dtypes[name]
                limits = np.iinfo(target_dtype)
                if int(values.min()) < limits.min or int(values.max()) > limits.max:
                    raise ValueError(f"ONNX input {name!r} contains integers outside the {target_dtype.name} range")
                if name in {"input_ids", "token_type_ids"} and np.any(values < 0):
                    raise ValueError(f"ONNX input {name!r} must contain only non-negative token IDs")
                if name == "attention_mask":
                    if not np.all((values == 0) | (values == 1)):
                        raise ValueError("ONNX input 'attention_mask' must contain only 0 or 1")
                    if not np.all(np.any(values == 1, axis=1)):
                        raise ValueError("ONNX input 'attention_mask' must attend at least one token per row")
                feed[name] = values.astype(target_dtype, copy=False)
            outputs = session.run(None, feed)
            if not outputs:
                raise RuntimeError("ONNX InferenceSession returned no outputs")
            return np.asarray(outputs[0])

        return onnx_logits

    def _load_local_checkpoint(self) -> None:
        if self.is_loaded:
            return
        # Single-flight initialization only: inference itself is not serialized.
        # Recheck after acquiring the instance-local lock; a previous waiter may
        # have completed loading. Exceptions release the lock without publishing
        # a callable, so another request can retry from scratch.
        with self._load_lock:
            if self.is_loaded:
                return
            hint = "Export the Kaggle checkpoint and tokenizer to models/phobert_router/ and set model_dir."
            if self.model_dir is None:
                raise RuntimeError(f"PhoBERT is not loaded. {hint}")
            if not self.model_dir.is_dir():
                raise FileNotFoundError(f"Missing PhoBERT checkpoint directory {self.model_dir}. {hint}")

            if self.backend == "onnx":
                self._logits_fn = self._load_onnx_logits_fn(hint)
            else:
                self._logits_fn = self._load_pytorch_logits_fn()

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
                logits = logits.astype(np.float64, copy=False)
            if not np.isfinite(logits).all():
                raise ValueError("PhoBERT logits must be finite after float64 conversion")
            # Division by a small temperature may legitimately saturate sigmoid;
            # only conversion overflow above is invalid input.
            with np.errstate(over="ignore", under="ignore"):
                batch_scores[:] = _sigmoid(logits / self.temperature)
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
            "backend": self.backend,
            "word_segment": self.word_segment,
        }
