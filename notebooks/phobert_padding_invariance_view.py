"""AP412 synthetic observation fixture; all inference/preprocessing uses the real adapter.

No audit, routing, mask-validation or probability rules are reimplemented here.
The numeric whitespace tokenizer and masked-sum oracle are NOT PhoBERT models.
"""
from contextlib import contextmanager
import builtins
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


FIXTURE = (("short", "1 2"), ("long", "1 2 3 4 5 6"),
           ("tiny", "2"), ("medium", "4 5 6 7"))
HEADS = ("local", "flash", "pro")


@contextmanager
def offline_modules(modules):
    """Inject only named fake dependencies and restore identities, even on failure."""
    missing = object()
    previous = {name: sys.modules.get(name, missing) for name in modules}
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        top = name.split(".")[0]
        if top in {"torch", "onnx", "huggingface_hub"}:
            raise AssertionError(f"Real model dependency forbidden: {name}")
        if top in modules and sys.modules.get(top) is not modules[top]:
            raise AssertionError(f"Real dependency forbidden: {name}")
        return original_import(name, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden in AP412")

    try:
        sys.modules.update(modules)
        with patch("builtins.__import__", guarded_import), \
             patch.object(socket, "create_connection", forbidden), \
             patch.object(socket.socket, "connect", forbidden):
            yield
    finally:
        for name, value in previous.items():
            if value is missing:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


def run_demo(work_root=None):
    """Return captured real-session feeds and ID-aligned controls, without a checkpoint."""
    state = SimpleNamespace(encoded=[], feeds=[], pad=17, ignore_mask=False,
                            pretrained=[], providers=[])

    class Tokenizer:
        @classmethod
        def from_pretrained(cls, directory, **kwargs):
            assert kwargs == {"local_files_only": True}
            state.pretrained.append(kwargs.copy())
            return cls()

        def __call__(self, batch, **kwargs):
            assert kwargs == dict(padding=True, truncation=True, max_length=32,
                                  return_tensors="np")
            tokens = [list(map(int, text.split())) for text in batch]
            width = max(map(len, tokens))
            ids = np.full((len(tokens), width), state.pad, dtype=np.int64)
            mask = np.zeros_like(ids)
            for i, row in enumerate(tokens):
                ids[i, :len(row)] = row
                mask[i, :len(row)] = 1
            encoded = {"input_ids": ids, "attention_mask": mask}
            state.encoded.append({k: v.copy() for k, v in encoded.items()})
            return encoded

    class Session:
        def __init__(self, path, *, providers):
            assert Path(path).name == "model.onnx"
            assert providers == ["CPUExecutionProvider"]
            state.providers.append(list(providers))

        def get_inputs(self):
            return [SimpleNamespace(name=n, type="tensor(int64)")
                    for n in ("attention_mask", "input_ids")]

        def run(self, outputs, feed):
            assert outputs is None
            captured = {k: v.copy() for k, v in feed.items()}
            # Oracle assumption: backend respects mask. Fault control ignores it.
            mask = np.ones_like(feed["attention_mask"]) if state.ignore_mask else feed["attention_mask"]
            sums = (feed["input_ids"] * mask).sum(axis=1).astype(float)
            logits = np.column_stack((sums / 10, -sums / 10, (sums - 10) / 10))
            state.feeds.append({"feed": captured, "logits": logits.copy()})
            return [logits]

    transformers = ModuleType("transformers")
    transformers.AutoTokenizer = Tokenizer
    runtime = ModuleType("onnxruntime")
    runtime.InferenceSession = Session
    modules = {"transformers": transformers, "onnxruntime": runtime}
    parent = (Path(work_root) if work_root is not None else
              Path(__file__).resolve().parents[1] / "data/processed/audits/AP412-fixtures")
    parent.mkdir(parents=True, exist_ok=True)
    observations = []
    scenarios = (("solo", 1, False, 17, False),
                 ("batch2", 2, False, 17, False),
                 ("batch4", 4, False, 17, False),
                 ("reordered", 4, True, 17, False),
                 ("pad_changed", 4, False, 97, False),
                 ("attended_changed", 4, False, 17, False),
                 ("ignored_mask", 4, False, 17, True))
    with TemporaryDirectory(prefix="padding-", dir=parent) as directory:
        # An empty sentinel satisfies path discovery only; it is never parsed.
        (Path(directory) / "model.onnx").touch()
        with offline_modules(modules):
            router = PhoBERTRouter(model_dir=directory, backend="onnx", device="cpu",
                                   word_segment=False, max_length=32)
            assert not router.is_loaded  # Never inject logits_fn.
            for condition, batch_size, reverse, pad, ignore_mask in scenarios:
                members = list(reversed(FIXTURE)) if reverse else list(FIXTURE)
                if condition == "attended_changed":
                    members = [(key, "1 3" if key == "short" else text) for key, text in members]
                router.batch_size = batch_size
                state.pad, state.ignore_mask = pad, ignore_mask
                start = len(state.feeds)
                probabilities = router.predict_proba([text for _, text in members])
                offset = 0
                for captured in state.feeds[start:]:
                    feed = captured["feed"]
                    for i in range(len(feed["input_ids"])):
                        key, text = members[offset]
                        ids, mask = feed["input_ids"][i], feed["attention_mask"][i]
                        observations.append(dict(
                            id=key, condition=condition, text=text, input_ids=ids.tolist(),
                            attention_mask=mask.tolist(), valid_tokens=int(mask.sum()),
                            pad_tokens=int((mask == 0).sum()),
                            pad_positions=np.flatnonzero(mask == 0).tolist(),
                            logits=captured["logits"][i].tolist(),
                            probability=probabilities[offset].tolist(), review_status="not_reviewed"))
                        offset += 1
                assert offset == len(members)
    rows = pd.DataFrame(observations)
    baseline = rows.loc[rows.condition.eq("solo"), ["id", "logits", "probability"]]
    joined = rows.loc[~rows.condition.eq("solo")].merge(
        baseline, on="id", suffixes=("", "_solo"), validate="many_to_one")
    comparisons = joined[["id", "condition"]].copy()
    for field in ("logits", "probability"):
        comparisons[f"max_abs_delta_{field}"] = [
            float(np.max(np.abs(np.array(a) - b)))
            for a, b in zip(joined[field], joined[f"{field}_solo"])]
    token_rows = [dict(id=r.id, condition=r.condition, position=pos, input_id=token,
                       attention_mask=mask, region="attend" if mask else "PAD (ignored)")
                  for r in rows.itertuples()
                  for pos, (token, mask) in enumerate(zip(r.input_ids, r.attention_mask))]
    fixture_payload = json.dumps(FIXTURE, separators=(",", ":"))
    metadata = dict(task_id="AP412", synthetic_only=True, review_status="not_reviewed",
                    seed=None, seed_note="Deterministic fixture; no random sampling",
                    fixture_sha256=hashlib.sha256(fixture_payload.encode()).hexdigest(),
                    checkpoint_cpu_latency_ms=None, checkpoint_quality=None,
                    word_segmentation_tested=False, real_runtime_tested=False,
                    n_ids=len(FIXTURE), n_conditions=len(scenarios), n_session_calls=len(state.feeds),
                    head_order=list(HEADS), probability_unit="independent sigmoid, 0..1; not softmax",
                    modules_restored=all(sys.modules.get(n) is not m for n, m in modules.items()))
    return dict(rows=rows, tokens=pd.DataFrame(token_rows), comparisons=comparisons,
                metadata=metadata, encoded=state.encoded, captures=state.feeds,
                pretrained=state.pretrained, providers=state.providers)


def select_rows(rows, *, id=None, condition=None):
    """Filter cached observations only; never trigger inference."""
    result = rows.copy(deep=True)
    for key, value in (("id", id), ("condition", condition)):
        if value is not None:
            result = result.loc[result[key].eq(value)].copy(deep=True)
    return result
