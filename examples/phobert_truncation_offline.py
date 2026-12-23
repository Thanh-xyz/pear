"""Synthetic truncation through real PhoBERTRouter loaders; no ML dependencies.

Run: .venv/bin/python -m examples.phobert_truncation_offline
"""
from __future__ import annotations

from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.routers.phobert import PhoBERTRouter


SPECIAL_TOKENS = 2  # BOS=1, EOS=2; PAD=0 (not counted as retained).
VOCAB = {"đệm": 3, "2": 4, "9": 5}
LIMITS = (8, 10)


def question_cases():
    """Eight whitespace tokens; changed numeric fact at content index 5/6/7 (1-based)."""
    return [
        {"question_id": f"{position}_{fact}", "position": position,
         "fact_index": index, "fact": fact,
         "question": " ".join(["đệm"] * (index - 1) + [fact]
                              + ["đệm"] * (8 - index))}
        for position, index in (("before", 5), ("boundary", 6), ("after", 7))
        for fact in ("2", "9")
    ]


class Tensor:
    def __init__(self, values):
        self.values = np.asarray(values)

    def to(self, device):
        assert device == "cpu"
        return self

    def float(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self.values.copy()


def fake_modules(directory, state):
    """Explicit whitespace vocabulary, two specials, right truncation, batch padding."""
    class Tokenizer:
        @classmethod
        def from_pretrained(cls, path, **kwargs):
            assert path == str(directory)
            assert kwargs == {"local_files_only": True}
            state["loads"].append("tokenizer")
            return cls()

        def __call__(self, batch, *, padding, truncation, max_length, return_tensors):
            assert padding is True and truncation is True
            assert return_tensors in ("pt", "np")
            state["token_calls"].append({"batch": list(batch), "max_length": max_length,
                                         "return_tensors": return_tensors})
            rows = [[1] + [VOCAB[t] for t in text.split()][:max_length - SPECIAL_TOKENS]
                    + [2] for text in batch]
            width = max(map(len, rows))
            ids = np.asarray([row + [0] * (width - len(row)) for row in rows], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": (ids != 0).astype(np.int64)}
            return {k: Tensor(v) for k, v in feed.items()} if return_tensors == "pt" else feed

    def logits(feed):
        state["feeds"].extend([
            {name: value[i].tolist() for name, value in feed.items()}
            for i in range(len(feed["input_ids"]))
        ])
        # Token 4 -> eligible Local; token 5 -> eligible Flash; no fact -> Pro.
        # This is a fixture response rule, NOT a learned notion of difficulty.
        return np.asarray([[4, -4, -4] if 4 in row else
                           [-4, 4, -4] if 5 in row else [-4, -4, 4]
                           for row in feed["input_ids"]], dtype=float)

    class Model:
        @classmethod
        def from_pretrained(cls, path, **kwargs):
            assert path == str(directory)
            assert kwargs == {"local_files_only": True}
            state["loads"].append("model")
            return cls()

        def to(self, device):
            assert device == "cpu"
            return self

        def eval(self):
            return self

        def __call__(self, **feed):
            return SimpleNamespace(logits=Tensor(logits({k: v.values for k, v in feed.items()})))

    class Session:
        def __init__(self, path, *, providers):
            assert path == str(directory / "model.onnx")
            assert providers == ["CPUExecutionProvider"]
            state["loads"].append("session")

        def get_inputs(self):
            # Match the tokenizer's int64, rank-two arrays; production validates
            # ONNX metadata before allowing inference.
            return [SimpleNamespace(name=name, type="tensor(int64)", shape=[None, None])
                    for name in ("input_ids", "attention_mask")]

        def run(self, outputs, feed):
            assert outputs is None
            return [logits(feed)]

    torch = ModuleType("torch")
    torch.inference_mode = nullcontext
    transformers = ModuleType("transformers")
    transformers.AutoTokenizer = Tokenizer
    transformers.AutoModelForSequenceClassification = Model
    ort = ModuleType("onnxruntime")
    ort.InferenceSession = Session
    return {"torch": torch, "transformers": transformers, "onnxruntime": ort}


def run_truncation():
    """Return auditable records; temporary global module patches are restored on exit.

    Intended for a standalone offline process, not concurrent inference threads.
    Neither loader nor tokenizer is bypassed with logits_fn.
    """
    def no_network(*args, **kwargs):
        raise AssertionError("Network forbidden in synthetic truncation example")

    records, traces = [], []
    cases = question_cases()
    questions = [case["question"] for case in cases]
    original = questions.copy()
    with TemporaryDirectory(prefix="AP219-", dir="/tmp/opencode") as temp:
        directory = Path(temp)
        (directory / "model.onnx").write_bytes(b"fake graph; never parsed")
        for backend in ("pytorch", "onnx"):
            for limit in LIMITS:
                state = {"loads": [], "token_calls": [], "feeds": []}
                with patch.dict(sys.modules, fake_modules(directory, state)), \
                     patch.object(socket.socket, "connect", no_network), \
                     patch.object(socket.socket, "connect_ex", no_network), \
                     patch.object(socket, "create_connection", no_network), \
                     patch.object(socket, "getaddrinfo", no_network):
                    router = PhoBERTRouter(model_dir=directory, backend=backend,
                                           max_length=limit, batch_size=4,
                                           word_segment=False, device="cpu")
                    assert not router.is_loaded
                    decisions = router.route(questions, 0.5)
                    assert router.is_loaded
                assert questions == original
                traces.append({"backend": backend, "max_length": limit, **state})
                for case, feed, decision in zip(cases, state["feeds"], decisions):
                    retained = sum(feed["attention_mask"])
                    records.append({
                        **case, "question_sha256": hashlib.sha256(case["question"].encode()).hexdigest(),
                        "backend": backend, "max_length": limit,
                        "special_tokens": SPECIAL_TOKENS, "original_tokens": 10,
                        "retained_tokens": retained, "dropped_tokens": 10 - retained,
                        "fact_retained": VOCAB[case["fact"]] in feed["input_ids"],
                        "model_input": feed, "routing_tier": decision,
                    })
    return {"measurement_kind": "synthetic_tokenizer_truncation",
            "real_model_measured": False, "real_accuracy": None, "real_latency_ms": None,
            "vocabulary": VOCAB, "details": pd.DataFrame(records), "traces": traces}


def main():
    result = run_truncation()
    result["details"] = result["details"].to_dict(orient="records")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
