"""Deterministic preprocessing/batch demo; no tokenizer, weights or timing."""
from __future__ import annotations

import hashlib
import json

import numpy as np

from src.routers.phobert import PhoBERTRouter, segment_vietnamese_for_phobert


FORMULAS = (
    r"$x^2  + \frac{1}{y}$", r"$$a + b = c$$", r"\(m_1 \leq m_2\)",
    r"\[\sqrt{x + y}\]", r"\begin{align}x &= a + b\end{align}",
    r"\frac{a + \sqrt{b}}{c}",
)
# Synthetic, authored strings: not training data or gold routing labels.
FIXTURES = tuple(
    (f"vi-math-{index:02d}", f"Học sinh tính {formula} bằng bao nhiêu",
     (float(index - 3), float(3 - index), 0.0))
    for index, formula in enumerate(FORMULAS, start=1)
) + (("vi-price-07", r"Học sinh tính 3,14 và 2.5 bằng tiền \$5", (2.0, 1.0, 0.0)),)


def fake_segmenter(prose: str) -> str:
    """Toy phrase replacement, deliberately NOT a Vietnamese word tokenizer."""
    return prose.replace("Học sinh", "Học_sinh").replace("bằng bao nhiêu", "bằng_bao_nhiêu")


def fixture_sha256() -> str:
    """SHA-256 over UTF-8 canonical JSON (IDs, inputs and fake logits)."""
    payload = json.dumps(FIXTURES, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_example(*, batch_size: int = 2) -> dict:
    texts = [text for _, text, _ in FIXTURES]
    segmented = [segment_vietnamese_for_phobert(text, segmenter=fake_segmenter) for text in texts]
    # Independent expected strings: never derive the lookup keys using the helper.
    expected = [fake_segmenter(text) for text in texts]
    if segmented != expected or len(set(expected)) != len(expected):
        raise AssertionError("Unexpected segmentation or colliding fixture keys")
    lookup = dict(zip(expected, (logits for _, _, logits in FIXTURES)))
    batches = []

    def fake_logits(batch):
        batches.append(list(batch))
        return np.asarray([lookup[text] for text in batch], dtype=float)

    router = PhoBERTRouter(
        segmenter=fake_segmenter, logits_fn=fake_logits, batch_size=batch_size,
        max_length=256, device="cpu", temperature=1.0,
    )
    batched = router.predict_proba(texts)
    batch_inputs = list(batches)
    batches.clear()
    single = np.vstack([router.predict_proba([text]) for text in texts])
    np.testing.assert_array_equal(batched, single)
    return {
        "fixture_sha256": fixture_sha256(), "measurement_kind": "injected_logits",
        "model_inference_measured": False, "checkpoint_cpu_latency_ms": None,
        "device": router.device, "max_length": router.max_length,
        "tokenization_exercised": False, "batch_size": batch_size,
        "batch_inputs": batch_inputs, "single_batch_parity": True,
        "probability_columns": ["local", "flash", "pro"],
        "rows": [
            {"id": ident, "input": text, "segmented": processed,
             "logits": list(logits), "probabilities": scores.tolist(),
             "single_probabilities": one.tolist()}
            for (ident, text, logits), processed, scores, one
            in zip(FIXTURES, segmented, batched, single)
        ],
    }


def main():
    print(json.dumps(run_example(), ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
