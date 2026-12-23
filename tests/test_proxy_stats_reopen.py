"""File-backed /stats lifecycle evidence; no inference, sockets or AP105 helpers."""
import socket
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.store import RequestStore


@pytest.fixture(autouse=True)
def offline_resources(monkeypatch, tmp_path):
    """Fail on network attempts or SQLite outside tmp_path; audit all DB closes."""
    real_socket = socket.socket
    real_connect = sqlite3.connect
    connections = []

    def denied(*args, **kwargs):
        raise AssertionError("Socket/DNS access forbidden in persistence tests")

    class OfflineSocket(real_socket):
        def __init__(self, family=socket.AF_INET, *args, **kwargs):
            if family in (socket.AF_INET, socket.AF_INET6):
                denied()
            super().__init__(family, *args, **kwargs)

    def connect(database, *args, **kwargs):
        from pathlib import Path

        assert Path(database).resolve().is_relative_to(tmp_path.resolve())
        connection = real_connect(database, *args, **kwargs)
        connections.append(connection)
        return connection

    monkeypatch.setattr(socket, "socket", OfflineSocket)
    for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex",
                 "gethostbyaddr", "create_connection"):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.setattr(sqlite3, "connect", connect)
    yield
    for connection in connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")


def expected(n, counts, hits, known, unknown, p50, p95):
    """Assemble hand-calculated oracle values, never call store/NumPy helpers."""
    total_cost = known if unknown == 0 else None
    savings = n - total_cost if n and total_cost is not None else None
    return {
        "total_requests": n,
        "tier_counts": dict(zip(("local", "flash", "pro"), counts)),
        "tier_percentages": dict(zip(
            ("local", "flash", "pro"),
            (100 * count / n if n else None for count in counts),
        )),
        "cache_hits": hits,
        "cache_hit_rate": hits / n if n else None,
        "known_cost_usd": known,
        "total_cost_usd": total_cost,
        "unknown_cost_requests": unknown,
        "latency_ms_p50": p50,
        "latency_ms_p95": p95,
        "estimated_savings_vs_always_pro_usd": savings,
        "estimated_savings_pct": 100 * savings / n if savings is not None else None,
    }


@pytest.fixture(params=["empty", "zero", "unknown", "mixed", "complete"])
def ledger(request):
    # Row tuples: tier, cached, cost USD, latency ms. Append is always a
    # measured-free cache hit (local, True, 0, 50), not an unknown-cost hit.
    cases = {
        "empty": ([], expected(0, (0, 0, 0), 0, None, 0, None, None),
                  expected(1, (1, 0, 0), 1, 0, 0, 50, 50), (0, 0)),
        "zero": ([("local", False, 0, 0)],
                 expected(1, (1, 0, 0), 0, 0, 0, 0, 0),
                 expected(2, (2, 0, 0), 1, 0, 0, 25, 47.5), (1, 1)),
        "unknown": ([("pro", False, None, None)],
                    expected(1, (0, 0, 1), 0, None, 1, None, None),
                    expected(2, (1, 0, 1), 1, 0, 1, 50, 50), (0, 0)),
        "mixed": ([("local", True, 0, 0), ("flash", False, .25, 10),
                   ("pro", False, None, None)],
                  expected(3, (1, 1, 1), 1, .25, 1, 5, 9.5),
                  expected(4, (2, 1, 1), 2, .25, 1, 10, 46), (2, 2)),
        "complete": ([("local", True, 0, 0), ("flash", False, .25, 10),
                      ("pro", False, .75, 30)],
                     expected(3, (1, 1, 1), 1, 1, 0, 10, 28),
                     expected(4, (2, 1, 1), 2, 1, 0, 20, 47), (3, 3)),
    }
    return cases[request.param]


def log(store, row, index):
    tier, cached, cost, latency = row
    return store.log_request(
        question_hash=f"AP124-synthetic-{index}", tier=tier, cached=cached,
        cost=cost, latency_ms=latency, tokens_in=None, tokens_out=0,
        router_ms=None, ts="2026-01-01T00:00:00+00:00",
    )


def read_stats(store, oracle):
    with TestClient(create_app(store=store, always_pro_cost_per_req=1)) as client:
        response = client.get("/stats")
        assert response.status_code == 200
        actual = response.json()
        assert actual.keys() == oracle.keys()
        for key, value in oracle.items():
            if isinstance(value, dict):
                assert actual[key].keys() == value.keys()
                for subkey, subvalue in value.items():
                    if subvalue is None:
                        assert actual[key][subkey] is None
                    else:
                        assert actual[key][subkey] == pytest.approx(subvalue)
            elif value is None:
                assert actual[key] is None, key
            else:
                assert actual[key] == pytest.approx(value), key
        # Reads must not themselves log requests or alter any statistic.
        assert client.get("/stats").json() == actual
    return actual


def stored_rows(path, coverage):
    # SQL NULL coverage is checked independently: /stats exposes cost coverage
    # but no latency coverage field. Never infer missing latency as zero.
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT COUNT(cost), COUNT(latency_ms) FROM requests").fetchone() == coverage
        return db.execute(
            "SELECT id, question_hash, tier, cached, cost, latency_ms FROM requests ORDER BY id"
        ).fetchall()


def test_stats_file_close_reopen_append(tmp_path, ledger):
    rows, before_oracle, after_oracle, coverage = ledger
    path = tmp_path / "requests.sqlite3"
    with RequestStore(path) as first:
        ids = [log(first, row, index) for index, row in enumerate(rows)]
        before = read_stats(first, before_oracle)
    assert path.is_file()
    original_rows = stored_rows(path, coverage)

    with RequestStore(path) as reopened:
        assert reopened is not first
        assert read_stats(reopened, before_oracle) == before
        assert stored_rows(path, coverage) == original_rows
        appended_id = log(reopened, ("local", True, 0, 50), len(rows))
        assert appended_id > max(ids, default=0)
        after = read_stats(reopened, after_oracle)

    appended_coverage = tuple(value + 1 for value in coverage)
    appended_rows = stored_rows(path, appended_coverage)
    assert appended_rows[:-1] == original_rows
    assert appended_rows[-1][2:] == ("local", 1, 0, 50)
    with RequestStore(path) as third:
        assert read_stats(third, after_oracle) == after
    assert stored_rows(path, appended_coverage) == appended_rows


def test_resources_close_on_exception(tmp_path):
    path = tmp_path / "exception.sqlite3"
    with pytest.raises(RuntimeError, match="synthetic failure"):
        with RequestStore(path) as store:
            log(store, ("local", False, 0, 0), 0)
            with TestClient(create_app(store=store)) as client:
                assert client.get("/stats").status_code == 200
                raise RuntimeError("synthetic failure")
    # Committed telemetry survives caller failure; fixture audits closed DBs.
    with RequestStore(path) as reopened:
        read_stats(reopened, expected(1, (1, 0, 0), 0, 0, 0, 0, 0))
