"""Compare injected PhoBERT outputs and harness timings, never checkpoint speed."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import json
import math

import numpy as np
import pandas as pd

from src.routers.base import _questions, validate_threshold
from src.routers.phobert import PhoBERTRouter


BACKENDS = ("pytorch", "pytorch_int8", "onnx")
QUESTIONS = ("Học sinh tính 2+2", "Học sinh tính 3+3", "Học sinh tính 4+4")
FIXTURE_LOGITS = ((2., -1., 0.), (-2., 2., 0.), (-2., -1., -3.))


def fixture_logits() -> dict[str, Callable]:
    """Separate stateless fake callbacks; backend names do not activate runtimes."""
    lookup = dict(zip(QUESTIONS, FIXTURE_LOGITS))

    def predict(batch):
        return np.asarray([lookup[q.replace("Học_sinh", "Học sinh")] for q in batch])

    return {backend: predict for backend in BACKENDS}


def compare_backends(
    logits_fns: Mapping[str, Callable], questions: Sequence[str] = QUESTIONS, *,
    threshold: float = .5, warmup: int = 2, max_length: int = 256,
    batch_size: int = 2, word_segment: bool = False,
    segmenter: Callable[[str], str] | None = None, probability_atol: float = 1e-8,
) -> dict:
    """Use PyTorch-named injection as reference; no threshold fitting or simulator.

    Output collection precedes timing. Timings use the router's single-question
    benchmark: configured batch_size applies to parity, not throughput measurement.
    """
    if set(logits_fns) != set(BACKENDS) or not all(callable(f) for f in logits_fns.values()):
        raise ValueError("Provide callable injected logits for exactly all three backends")
    values = _questions(questions)
    if not values:
        raise ValueError("Questions must not be empty")
    threshold = validate_threshold(threshold)
    if isinstance(warmup, bool) or not isinstance(warmup, int) or warmup < 0:
        raise ValueError("warmup must be a nonnegative integer")
    if (isinstance(probability_atol, bool) or not isinstance(probability_atol, (int, float))
            or not math.isfinite(probability_atol) or probability_atol < 0):
        raise ValueError("probability_atol must be finite and nonnegative")
    if word_segment and segmenter is None:
        raise ValueError("Offline segmentation requires an injected segmenter")

    rows, outputs = [], {}
    reference_probabilities = reference_routes = None
    for backend in BACKENDS:
        router = PhoBERTRouter(
            backend=backend, device="cpu", logits_fn=logits_fns[backend],
            max_length=max_length, batch_size=batch_size,
            word_segment=word_segment, segmenter=segmenter,
        )
        probabilities = router.predict_proba(values)
        routes = router.route(values, threshold)
        if reference_probabilities is None:
            reference_probabilities, reference_routes = probabilities, routes
        max_error = float(np.max(np.abs(probabilities - reference_probabilities)))
        route_changes = sum(a != b for a, b in zip(routes, reference_routes))
        timing = router.benchmark_latency_ms(values, warmup=warmup)
        rows.append({
            **timing, "measurement_kind": "injected_logits", "max_length": max_length,
            "batch_size": batch_size, "timed_batch_size": 1, "warmup": warmup,
            "threshold": threshold, "temperature": router.temperature,
            "latency_unit": "ms/question", "reference_backend": BACKENDS[0],
            "max_abs_probability_error": max_error, "route_changes": route_changes,
            "probability_atol": probability_atol,
            "parity_pass": max_error <= probability_atol and route_changes == 0,
        })
        outputs[backend] = {"probabilities": probabilities.tolist(), "routes": routes}
    return {
        "measurement_kind": "injected_logits", "model_inference_measured": False,
        "checkpoint_cpu_latency_ms": None, "questions": values,
        "table": pd.DataFrame(rows), "outputs": outputs,
    }


def main():
    result = compare_backends(fixture_logits())
    print(json.dumps({**result, "table": result["table"].to_dict(orient="records")},
                     ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
