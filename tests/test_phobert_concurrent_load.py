"""Initialization concurrency only; synthetic logits, no checkpoint/network/ML imports."""
import builtins
from concurrent.futures import ThreadPoolExecutor
import socket
from threading import Barrier, Event, Lock

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter


TIMEOUT = 10  # Deadlock guard, not a latency assertion.
BACKENDS = ["pytorch", "pytorch_int8", "onnx"]


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {
            "torch", "transformers", "onnxruntime", "huggingface_hub", "pyvi",
        }:
            raise AssertionError(f"Heavy backend import forbidden: {name}")
        return original_import(name, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("Real backend loading/network forbidden")

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    for name in ["connect", "connect_ex"]:
        monkeypatch.setattr(socket.socket, name, forbidden)
    for name in ["create_connection", "getaddrinfo"]:
        monkeypatch.setattr(socket, name, forbidden)
    monkeypatch.setattr(PhoBERTRouter, "_load_pytorch_logits_fn", forbidden)
    monkeypatch.setattr(PhoBERTRouter, "_load_onnx_logits_fn", forbidden)


class ObservedLock:
    """Signal attempted lock entry *before* blocking on the real instance lock."""

    def __init__(self, lock, expected):
        self.lock = lock
        self.expected = expected
        self.count = 0
        self.guard = Lock()
        self.all_entered = Event()

    def __enter__(self):
        with self.guard:
            self.count += 1
            if self.count == self.expected:
                self.all_entered.set()
        self.lock.acquire()
        return self

    def __exit__(self, *exc):
        self.lock.release()


def content_logits(batch):
    values = np.array([int(text) for text in batch], dtype=float)
    return np.column_stack((values, -values, values / 2))


def expected_scores(batch):
    return 1 / (1 + np.exp(-content_logits(batch)))


def patch_loader(monkeypatch, router, loader):
    name = "_load_onnx_logits_fn" if router.backend == "onnx" else "_load_pytorch_logits_fn"
    monkeypatch.setattr(router, name, loader)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("workers", [2, 4])
def test_one_successful_load_for_contending_requests(tmp_path, monkeypatch, backend, workers):
    router = PhoBERTRouter(model_dir=tmp_path, backend=backend, batch_size=2, word_segment=False)
    observed = ObservedLock(router._load_lock, workers)
    router._load_lock = observed
    loading, release = Event(), Event()
    loads = []

    def loader(*args):
        loads.append(object())
        loading.set()
        assert release.wait(TIMEOUT)
        return content_logits

    patch_loader(monkeypatch, router, loader)
    batches = [[str(i - j) for j in range(i + 1)] for i in range(workers)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(router.predict_proba, batches[0])]
        try:
            assert loading.wait(TIMEOUT)
            futures.extend(pool.submit(router.predict_proba, batch) for batch in batches[1:])
            assert observed.all_entered.wait(TIMEOUT)
            assert len(loads) == 1
            assert not router.is_loaded and router._logits_fn is None
        finally:
            release.set()
        results = [future.result(TIMEOUT) for future in futures]
    assert len(loads) == 1 and router.is_loaded
    assert router._logits_fn is content_logits
    for batch, result in zip(batches, results):
        assert result.shape == (len(batch), 3)
        np.testing.assert_allclose(result, expected_scores(batch))
    assert all(not np.shares_memory(a, b) for i, a in enumerate(results) for b in results[i + 1:])


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("failures", [1, 3])
def test_failed_flight_releases_waiters_and_allows_retry(tmp_path, monkeypatch, backend, failures):
    router = PhoBERTRouter(model_dir=tmp_path, backend=backend, word_segment=False)
    observed = ObservedLock(router._load_lock, 3)
    router._load_lock = observed
    loading, release = Event(), Event()
    loads = []

    def loader(*args):
        loads.append(object())  # Each retry starts fresh; no partial callable escapes.
        if len(loads) == 1:
            loading.set()
            assert release.wait(TIMEOUT)
        if len(loads) <= failures:
            assert router._logits_fn is None and not router.is_loaded
            raise RuntimeError("injected initialization failure")
        return content_logits

    patch_loader(monkeypatch, router, loader)
    batches = [["1"], ["-2", "0"], ["3", "1", "-1"]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(router.predict_proba, batches[0])]
        try:
            assert loading.wait(TIMEOUT)
            futures.extend(pool.submit(router.predict_proba, batch) for batch in batches[1:])
            assert observed.all_entered.wait(TIMEOUT)
            assert not router.is_loaded and router._logits_fn is None
        finally:
            release.set()
        errors = 0
        for batch, future in zip(batches, futures):
            try:
                result = future.result(TIMEOUT)
            except RuntimeError as error:
                assert str(error) == "injected initialization failure"
                errors += 1
            else:
                np.testing.assert_allclose(result, expected_scores(batch))
    assert errors == failures
    if failures == 3:
        assert not router.is_loaded and router._logits_fn is None
    np.testing.assert_allclose(router.predict_proba(["2", "-3"]), expected_scores(["2", "-3"]))
    assert len(loads) == failures + 1
    assert router._logits_fn is content_logits


@pytest.mark.parametrize("backend", BACKENDS)
def test_independent_instances_can_initialize_simultaneously(tmp_path, monkeypatch, backend):
    routers = [PhoBERTRouter(model_dir=tmp_path, backend=backend, word_segment=False) for _ in range(2)]
    assert routers[0]._load_lock is not routers[1]._load_lock
    simultaneous = Barrier(2)
    loads = [0, 0]

    def make_loader(index):
        def loader(*args):
            loads[index] += 1
            simultaneous.wait(TIMEOUT)  # A global initialization lock would break this barrier.
            return content_logits
        return loader

    for index, router in enumerate(routers):
        patch_loader(monkeypatch, router, make_loader(index))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(router.predict_proba, [str(i)]) for i, router in enumerate(routers)]
        for i, future in enumerate(futures):
            np.testing.assert_allclose(future.result(TIMEOUT), expected_scores([str(i)]))
    assert loads == [1, 1]


def test_injected_logits_skip_initialization_even_when_load_lock_is_held(monkeypatch):
    router = PhoBERTRouter(logits_fn=content_logits, word_segment=False)

    def forbidden():
        raise AssertionError("Injected logits must not initialize a backend")

    monkeypatch.setattr(router, "_load_local_checkpoint", forbidden)
    with ThreadPoolExecutor(max_workers=2) as pool:
        router._load_lock.acquire()
        try:
            futures = [pool.submit(router.predict_proba, batch) for batch in [["1"], ["0", "-1"]]]
            np.testing.assert_allclose(futures[0].result(TIMEOUT), expected_scores(["1"]))
            np.testing.assert_allclose(futures[1].result(TIMEOUT), expected_scores(["0", "-1"]))
        finally:
            router._load_lock.release()
