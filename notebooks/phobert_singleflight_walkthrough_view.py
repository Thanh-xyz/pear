"""Observed offline schedules around the real router, not a replacement loader algorithm."""
import builtins
from contextlib import ExitStack
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock, Thread, local
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.routers.phobert import PhoBERTRouter

TIMEOUT = 10  # Deadlock guard in seconds; never interpreted as latency.
BACKENDS = ("pytorch", "pytorch_int8", "onnx")


class InjectedLoadError(RuntimeError):
    pass


class ObservedLock:
    """Only observe entry attempts; delegate mutual exclusion to the original lock."""

    def __init__(self, lock, emit, expected):
        self.lock, self.emit, self.expected = lock, emit, expected
        self.guard, self.all_entered = Lock(), Event()
        self.count = 0

    def __enter__(self):
        with self.guard:
            self.count += 1
            self.emit("lock_attempt")
            if self.count == self.expected:
                self.all_entered.set()
        assert self.lock.acquire(timeout=TIMEOUT), "Instance lock timeout"
        return self

    def __exit__(self, *exc):
        self.lock.release()


def run_walkthrough():
    """Three backends × success/contention, failure/retry, independent instances."""
    ledger, results, summaries = [], [], []
    guard, context = Lock(), local()
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {"torch", "transformers", "onnxruntime", "pyvi", "huggingface_hub"}:
            raise AssertionError(f"Heavy import forbidden: {name}")
        return original_import(name, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network/real backend forbidden")

    with TemporaryDirectory(prefix="phobert-singleflight-") as directory, ExitStack() as stack:
        stack.enter_context(patch("builtins.__import__", guarded_import))
        for name in ("connect", "connect_ex"):
            stack.enter_context(patch.object(socket.socket, name, forbidden))
        for name in ("create_connection", "getaddrinfo"):
            stack.enter_context(patch.object(socket, name, forbidden))
        for name in ("_load_pytorch_logits_fn", "_load_onnx_logits_fn"):
            stack.enter_context(patch.object(PhoBERTRouter, name, forbidden))
        for backend in BACKENDS:
            for scenario in ("contention", "failure_retry", "independent"):
                start = len(ledger)
                release, loading = Event(), Event()
                simultaneous = Barrier(2)
                threads, errors = [], []
                count = 2 if scenario == "independent" else 3
                routers, locks = {}, {}
                attempts = {}

                def emit(event, instance=None, flight=None, question=""):
                    with guard:
                        ledger.append(dict(seq=len(ledger) + 1, backend=backend,
                                           scenario=scenario, instance=instance or context.instance,
                                           caller=getattr(context, "caller", "controller"),
                                           flight=getattr(context, "flight", 0) if flight is None else flight,
                                           event=event, question=question))

                def make_loader(instance):
                    def loader(*args):
                        attempts[instance] += 1  # Protected by the actual instance load lock.
                        flight = attempts[instance]
                        context.flight = flight
                        emit("load_start", instance, flight)
                        if scenario == "independent":
                            simultaneous.wait(TIMEOUT)
                            emit("both_loaders_entered", instance, flight)
                        elif flight == 1:
                            loading.set()
                            assert release.wait(TIMEOUT), "Release timeout"
                        if scenario == "failure_retry" and flight == 1:
                            assert not routers[instance].is_loaded
                            assert routers[instance]._logits_fn is None
                            emit("load_error", instance, flight)
                            raise InjectedLoadError("scheduled first-flight failure")
                        emit("load_success", instance, flight)

                        def logits(batch):
                            context.flight = flight
                            for text in batch:
                                emit("inference", instance, flight, text)
                            values = np.asarray([float(text) for text in batch])
                            return np.column_stack((values, -values, values / 2))

                        return logits
                    return loader

                for instance in (("A", "B") if scenario == "independent" else ("A",)):
                    router = PhoBERTRouter(model_dir=Path(directory), backend=backend,
                                           device="cpu", word_segment=False, batch_size=2)
                    routers[instance], attempts[instance] = router, 0
                    observed = ObservedLock(router._load_lock,
                                            lambda event, i=instance: emit(event, i), count)
                    locks[instance] = router._load_lock = observed
                    name = "_load_onnx_logits_fn" if backend == "onnx" else "_load_pytorch_logits_fn"
                    setattr(router, name, make_loader(instance))

                def call(index):
                    context.caller, context.flight = f"caller-{index}", 0
                    context.instance = "B" if scenario == "independent" and index == 1 else "A"
                    text = ("1", "-2", "3")[index]
                    emit("call_start", question=text)
                    try:
                        output = routers[context.instance].predict_proba([text])
                        value = float(text)
                        expected = 1 / (1 + np.exp(-np.array([value, -value, value / 2])))
                        np.testing.assert_allclose(output[0], expected)
                        emit("call_ok", question=text)
                        row = dict(backend=backend, scenario=scenario, instance=context.instance,
                                   caller=context.caller, flight=context.flight, question=text,
                                   p1=float(output[0, 0]), p2=float(output[0, 1]),
                                   p3=float(output[0, 2]), matches_question=True,
                                   review_status="not_reviewed")
                        with guard:
                            results.append(row)
                    except InjectedLoadError:
                        emit("call_error", question=text)
                    except BaseException as error:
                        with guard:
                            errors.append(error)

                def launch(index):
                    thread = Thread(target=call, args=(index,), name=f"AP709-{backend}-{scenario}-{index}")
                    thread.start()
                    threads.append(thread)

                try:
                    launch(0)
                    if scenario != "independent":
                        assert loading.wait(TIMEOUT), "First loader did not enter"
                    for index in range(1, count):
                        launch(index)
                    if scenario != "independent":
                        assert locks["A"].all_entered.wait(TIMEOUT), "Contenders missing"
                        assert attempts["A"] == 1 and not routers["A"].is_loaded
                        emit("all_contenders_observed", "A", 1)
                finally:
                    release.set()
                    for thread in threads:
                        thread.join(TIMEOUT)
                    simultaneous.abort()
                    assert not any(thread.is_alive() for thread in threads), "Leaked thread"
                if errors:
                    raise errors[0]
                events = ledger[start:]
                successes = sum(e["event"] == "load_success" for e in events)
                failures = sum(e["event"] == "load_error" for e in events)
                assert successes == (2 if scenario == "independent" else 1)
                assert failures == int(scenario == "failure_retry")
                assert all(router.is_loaded for router in routers.values())
                summaries.append(dict(backend=backend, scenario=scenario, callers=count,
                                      instances=len(routers), load_attempts=sum(attempts.values()),
                                      load_successes=successes, load_errors=failures,
                                      caller_ok=sum(e["event"] == "call_ok" for e in events),
                                      caller_errors=sum(e["event"] == "call_error" for e in events),
                                      joined_threads=len(threads), alive_threads=0))
    return {"ledger": pd.DataFrame(ledger), "results": pd.DataFrame(results),
            "summary": pd.DataFrame(summaries)}


def display_walkthrough(tables):
    """Display the same actual records as readable HTML and machine-checkable JSON."""
    from IPython.display import HTML, display

    for name, frame in tables.items():
        display(HTML(f"<h3>{name}: {len(frame)} rows</h3>" + frame.to_html(index=False)))
    display({"application/json": {name: frame.to_dict(orient="records")
                                  for name, frame in tables.items()}}, raw=True)
