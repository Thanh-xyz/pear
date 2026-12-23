"""Characterization tests: passing does not resolve reported production findings."""
import asyncio
from pathlib import Path
import runpy
import sqlite3

import pytest

from examples.proxy_fault_matrix_offline import CASES, offline_guard, run_case, run_matrix


def test_import_has_no_app_db_or_network_side_effects(monkeypatch):
    import proxy.app

    def denied(*args, **kwargs):
        raise AssertionError("Import constructed runtime resources")

    monkeypatch.setattr(proxy.app, "create_app", denied)
    monkeypatch.setattr(sqlite3, "connect", denied)
    with offline_guard():
        namespace = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                                      "examples/proxy_fault_matrix_offline.py"))
    assert "app" not in namespace
    assert callable(namespace["run_matrix"])


def test_matrix_existing_contract_and_post_fault_health():
    rows = run_matrix()
    assert [row["case"] for row in rows] == list(CASES)
    for row in rows:
        assert row["stats_status"] == row["health_status"] == 200
        assert row["health"] == {"status": "ok", "pipeline_configured": True,
                                 "store_configured": True}
        assert row["stats_delta"]["cache_hits"] == 0
        assert row["cached"] in (None, False)
        assert row["total_cost_usd"] is None
        assert row["succeeded_from_stats"] is row["failed_from_stats"] is None
        if expected := row["expected_existing_contract"]:
            assert row["status"] == expected["status"]
            assert row["envelope"] == expected["envelope"]
            assert row["stats_delta"]["total_requests"] == expected["logged_delta"]
            assert not row["violations"]
            assert not row["unresolved"]


@pytest.mark.parametrize("case", ["generation_error", "generation_missing_content"])
def test_reproducer_dependency_failure_is_not_safety_signoff(case):
    with offline_guard():
        row = asyncio.run(run_case(case))
    assert row["status"] == 200
    assert row["has_completion"]
    assert row["stats_delta"] == {"total_requests": 1, "cache_hits": 0,
                                  "unknown_cost_requests": 1}
    assert "dependency_failure_is_success_completion" in row["violations"]
    assert row["unresolved"]
    assert row["private_marker_present"] is (case == "generation_error")
    assert row["completion_nonempty"] is (case == "generation_error")


def test_pipeline_exception_is_not_completion_and_is_sanitized():
    with offline_guard():
        row = asyncio.run(run_case("pipeline_exception"))
    assert row["status"] == 500
    assert row["envelope"] == "plain_text"
    assert not row["has_completion"]
    assert not row["private_marker_present"]
    assert not row["violations"]
    assert row["stats_delta"]["total_requests"] == 0
    assert row["unresolved"]


def test_guard_rejects_network_dns_and_default_factory():
    import socket
    from src.chains import chain

    with offline_guard():
        for call in (lambda: socket.create_connection(("offline.invalid", 80)),
                     lambda: socket.getaddrinfo("offline.invalid", 80),
                     lambda: chain._default_client_factory("flash")):
            with pytest.raises(AssertionError, match="AP112 forbids"):
                call()
