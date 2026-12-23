"""AP706 synthetic evidence only; cache rules stay in src.cache."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pandas as pd

from src.cache import SemanticCache


def payload(entry):
    if entry is None:
        return None
    return dict(question=entry.question, answer=entry.answer, tier=entry.tier,
                metadata=entry.metadata,
                embedding=None if entry.embedding is None else entry.embedding.tolist())


def snapshot(cache):
    # Private fields are inspected only as evidence, under the production lock.
    with cache._lock:
        return dict(entries=[payload(e) for e in cache._entries],
                    index={k: payload(v) for k, v in cache._exact_index.items()},
                    matrix=None if cache._matrix is None else cache._matrix.tolist(),
                    matrix_entries=[payload(e) for e in cache._matrix_entries])


def run_demo():
    def deny(*args, **kwargs):
        raise AssertionError("AP706 network disabled")

    with ExitStack() as stack:
        for target in ("socket.socket.connect", "socket.socket.connect_ex",
                       "socket.create_connection", "urllib.request.urlopen",
                       "requests.sessions.Session.request"):
            stack.enter_context(patch(target, side_effect=deny))
        return _run_guarded()


def _run_guarded():
    ledger = []
    cache = SemanticCache()  # Production default threshold; not calibrated here.

    def record(row_id, operation, entry=None, result=None, target=cache):
        ledger.append(dict(id=row_id, operation=operation, entry_count=len(target),
                           hit=None if result is None else result.hit,
                           match_type=None if result is None else result.match_type,
                           payload=payload(entry if result is None else result.entry),
                           review_status="not_reviewed"))

    def lookup(row_id, text, vector=None):
        result = cache.get(text, **({} if vector is None else {"embedding": vector}))
        record(row_id, "lookup", result=result)
        return result

    record("insert_seed", "insert", cache.put("seed 7", "old", "local",
           embedding=[1, 0, 0], metadata={"revision": "old"}))
    record("insert_control", "insert", cache.put("control 7", "control", "flash",
           embedding=[0, 0, 1], metadata={"revision": "control"}))
    lookup("before_exact", "seed 7")
    lookup("before_old_region", "probe 7", [1, 0, 0])
    lookup("before_new_region", "probe 7", [0, 1, 0])
    record("replace_seed", "replace", cache.put(" seed   7 ", "new", "pro",
           embedding=[0, 1, 0], metadata={"revision": "new"}))
    lookup("after_exact", "seed 7")
    lookup("after_old_region", "probe 7", [1, 0, 0])
    lookup("after_new_region", "probe 7", [0, 1, 0])
    lookup("control_exact", "control 7")
    lookup("control_semantic", "probe 7", [0, 0, 1])
    active = snapshot(cache)
    faults = []
    # Dimension fails inside lock; encoder fails before entering publication.
    for name, expected_error in (("dimension", ValueError), ("encoder", RuntimeError),
                                 ("allocation", MemoryError)):
        before = snapshot(cache)

        def failed_encoder(_):
            raise RuntimeError("synthetic encoder failure")

        error = None
        try:
            if name == "encoder":
                cache.encoder = failed_encoder
                cache.put(" seed   7 ", "bad", "local")
            elif name == "allocation":
                with patch("src.cache.np.vstack", side_effect=MemoryError("synthetic allocation")):
                    cache.put(" seed   7 ", "bad", "local", embedding=[1, 0, 0])
            else:
                cache.put(" seed   7 ", "bad", "local", embedding=[1, 0])
        except expected_error as exc:
            error = type(exc).__name__
        finally:
            cache.encoder = None
        assert error is not None, f"fault did not fire: {name}"
        after = snapshot(cache)
        exact = cache.get("seed 7")
        semantic = cache.get("probe 7", embedding=[0, 1, 0])
        control = cache.get("control 7")
        assert before == after == active
        faults.append(dict(id=name, error=error, unchanged=before == after,
                           before=before, after=after, exact=payload(exact.entry),
                           semantic=payload(semantic.entry), control=payload(control.entry),
                           entry_count=len(cache)))

    # get() snapshots matrix/list before calling the user-supplied encoder.
    entered, release = Event(), Event()
    concurrent = SemanticCache()
    concurrent.put("seed 7", "old", "local", embedding=[1, 0, 0],
                   metadata={"revision": "old"})
    concurrent.put("control 7", "control", "flash", embedding=[0, 0, 1],
                   metadata={"revision": "control"})
    schedule = []

    def encode(_):
        entered.set()
        if not release.wait(10):
            raise TimeoutError("writer did not release old reader")
        return [1, 0, 0]

    concurrent.encoder = encode
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(concurrent.get, "reader probe 7")
        try:
            assert entered.wait(10), "reader did not reach post-snapshot encoder"
            schedule.append(dict(id="reader_snapshot_acquired", payload=None))
            concurrent.put(" seed   7 ", "new", "pro", embedding=[0, 1, 0],
                           metadata={"revision": "new"})
            schedule.append(dict(id="writer_published", state=snapshot(concurrent)))
            release.set()
            old_result = future.result(timeout=10)
        finally:
            release.set()
    concurrent.encoder = None
    schedule.append(dict(id="old_reader_finished", hit=old_result.hit,
                         match_type=old_result.match_type, payload=payload(old_result.entry)))
    for row_id, text, vec in (("new_exact", "seed 7", None),
                              ("new_old_region", "probe 7", [1, 0, 0]),
                              ("new_new_region", "probe 7", [0, 1, 0]),
                              ("new_control", "probe 7", [0, 0, 1])):
        result = concurrent.get(text, **({} if vec is None else {"embedding": vec}))
        schedule.append(dict(id=row_id, hit=result.hit, match_type=result.match_type,
                             payload=payload(result.entry), entry_count=len(concurrent)))
    fixtures = dict(seed=706, vectors=dict(old=[1, 0, 0], new=[0, 1, 0], control=[0, 0, 1]),
                    threshold=cache.threshold, review_status="not_reviewed")
    return dict(fixtures=fixtures,
                fixture_sha256=sha256(json.dumps(fixtures, sort_keys=True).encode()).hexdigest(),
                source_sha256=sha256(Path(__file__).resolve().parents[1].joinpath("src/cache.py").read_bytes()).hexdigest(),
                ledger=ledger, faults=faults, schedule=schedule, active=active)


def tables(evidence):
    """All tables are small synthetic ledgers, not a dataset dump."""
    ledger = pd.json_normalize(evidence["ledger"])
    faults = pd.DataFrame([{k: f[k] for k in ("id", "error", "unchanged", "entry_count")}
                           for f in evidence["faults"]])
    schedule = pd.json_normalize(evidence["schedule"])
    return ledger, faults, schedule
