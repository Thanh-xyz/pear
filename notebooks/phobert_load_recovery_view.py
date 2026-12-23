"""Synthetic lifecycle observability; all loading/routing logic stays in src."""
import builtins
from contextlib import ExitStack, nullcontext
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.routers.phobert import PhoBERTRouter
from src.routers import phobert_checkpoint


class InjectedFault(RuntimeError):
    """Deliberately scheduled fake-backend failure, not a model error."""


class Tensor:
    def __init__(self, values):
        self.values = np.asarray(values)

    def to(self, device):
        assert device == "cpu"
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self.values.copy()


def run_recovery_demo():
    """Four deterministic schedules, with scoped modules and network guards."""
    events, snapshots, comparisons = [], [], []
    scenarios = [("tokenizer", "pytorch"), ("eval", "pytorch"),
                 ("session", "onnx"), ("inference", "pytorch")]
    for fault, backend in scenarios:
        resources = []
        state = SimpleNamespace(armed=True, owner="recovery", phase="initial")

        def event(kind, resource="", outcome="ok"):
            events.append(dict(scenario=fault, backend=backend, owner=state.owner,
                               phase=state.phase, event=kind, resource=resource,
                               outcome=outcome, synthetic=True))

        def trip(stage):
            if state.armed and fault == stage:
                raise InjectedFault(stage)

        class Resource:
            def __init__(self, kind):
                self.key = f"{kind}-{len(resources) + 1}"
                self.poisoned = False
                self.ready = False
                resources.append(self)
                event("created", self.key)

            def use(self):
                assert not self.poisoned and self.ready, "Incomplete resource reused"
                event("use", self.key)

        class Tokenizer(Resource):
            @classmethod
            def from_pretrained(cls, directory, **kwargs):
                assert kwargs == {"local_files_only": True}
                event("tokenizer_attempt")
                trip("tokenizer")
                obj = cls("tokenizer")
                obj.ready = True
                return obj

            def __call__(self, batch, **kwargs):
                self.use()
                values = np.ones((len(batch), 2), dtype=np.int64)
                return {"input_ids": Tensor(values) if kwargs["return_tensors"] == "pt" else values}

        class Model(Resource):
            @classmethod
            def from_pretrained(cls, directory, **kwargs):
                assert kwargs == {"local_files_only": True}
                event("model_attempt")
                return cls("model")

            def to(self, device):
                assert device == "cpu"
                return self

            def eval(self):
                event("eval_attempt", self.key)
                trip("eval")
                self.ready = True
                return self

            def __call__(self, **inputs):
                self.use()
                event("inference_attempt", self.key)
                trip("inference")
                return SimpleNamespace(logits=Tensor(np.tile(
                    [0.0, np.log(3), -np.log(3)], (len(inputs["input_ids"].values), 1))))

        class Session(Resource):
            def __init__(self, path, *, providers):
                assert providers == ["CPUExecutionProvider"]
                event("session_attempt")
                trip("session")
                super().__init__("session")
                self.ready = True

            def get_inputs(self):
                return [SimpleNamespace(name="input_ids", type="tensor(int64)", shape=[None, 2])]

            def run(self, outputs, feed):
                self.use()
                event("inference_attempt", self.key)
                return [np.tile([0.0, np.log(3), -np.log(3)], (len(feed["input_ids"]), 1))]

        modules = {name: ModuleType(name) for name in ("torch", "transformers", "onnxruntime")}
        modules["torch"].inference_mode = nullcontext
        modules["transformers"].AutoTokenizer = Tokenizer
        modules["transformers"].AutoModelForSequenceClassification = Model
        modules["onnxruntime"].InferenceSession = Session
        original_import = builtins.__import__

        def guarded_import(name, *args, **kwargs):
            if name in modules:
                return modules[name]
            if name.split(".")[0] in {"torch", "transformers", "onnxruntime", "pyvi", "huggingface_hub"}:
                raise AssertionError(f"Real backend forbidden: {name}")
            return original_import(name, *args, **kwargs)

        def forbidden(*args, **kwargs):
            raise AssertionError("Network/checkpoint access forbidden")

        def snapshot(router, phase):
            snapshots.append(dict(scenario=fault, phase=phase, is_loaded=router.is_loaded,
                                  published=router._logits_fn is not None,
                                  failure_kind="inference" if fault == "inference" else "load",
                                  synthetic=True))

        with TemporaryDirectory(prefix="phobert-synthetic-") as directory, ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, modules))
            stack.enter_context(patch.object(builtins, "__import__", guarded_import))
            for target, name in [(socket.socket, "connect"), (socket.socket, "connect_ex"),
                                 (socket, "create_connection"), (socket, "getaddrinfo"),
                                 (phobert_checkpoint, "load_notebook_checkpoint")]:
                stack.enter_context(patch.object(target, name, forbidden))
            if backend == "onnx":
                Path(directory, "model.onnx").write_bytes(b"synthetic marker, not an ONNX graph")
            router = PhoBERTRouter(model_dir=directory, backend=backend, word_segment=False)
            original_router = router
            assert router.predict_proba([]).shape == (0, 3)
            snapshot(router, "empty")
            assert not resources
            try:
                router.predict_proba(["Câu hỏi synthetic, not_reviewed"])
            except InjectedFault as error:
                assert str(error) == fault
                event("failure", outcome="inference_failure" if fault == "inference" else "load_failure")
            else:
                raise AssertionError("Scheduled fault did not fire")
            snapshot(router, "failed")
            assert router.is_loaded == (fault == "inference")
            published = router._logits_fn
            stale = [] if router.is_loaded else list(resources)
            for resource in stale:
                resource.poisoned = True
                event("abandoned", resource.key)
            state.armed = False
            state.phase = "retry"
            event("retry")
            scores = router.predict_proba(["Câu hỏi synthetic, not_reviewed"])
            assert router is original_router and router.is_loaded
            if fault == "inference":
                assert router._logits_fn is published
            snapshot(router, "recovered")
            tier = router.route(["Câu hỏi synthetic, not_reviewed"], threshold=0.7)[0]
            state.phase = "warm"
            before = len(resources)
            np.testing.assert_array_equal(router.predict_proba(["Câu hỏi synthetic, not_reviewed"]), scores)
            assert len(resources) == before
            state.owner, state.phase = "fresh", "control"
            fresh = PhoBERTRouter(model_dir=directory, backend=backend, word_segment=False)
            control = fresh.predict_proba(["Câu hỏi synthetic, not_reviewed"])
            control_tier = fresh.route(["Câu hỏi synthetic, not_reviewed"], threshold=0.7)[0]
            np.testing.assert_array_equal(scores, control)
            np.testing.assert_allclose(scores, [[0.5, 0.75, 0.25]], rtol=1e-14)
            assert tier == control_tier == 1
            comparisons.append(dict(scenario=fault, score_local=scores[0, 0],
                                    score_flash=scores[0, 1], score_pro=scores[0, 2],
                                    tier=tier, fresh_tier=control_tier, scores_equal=True,
                                    same_instance=True, review_status="not_reviewed", synthetic=True))
    ledger = pd.DataFrame(events)
    ledger.insert(0, "event_id", range(1, len(ledger) + 1))
    counts = (ledger.groupby(["scenario", "owner", "event"]).size()
              .unstack("event", fill_value=0).reset_index())
    return ledger, pd.DataFrame(snapshots), pd.DataFrame(comparisons), counts
