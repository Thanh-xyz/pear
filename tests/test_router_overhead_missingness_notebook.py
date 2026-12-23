"""Offline accounting/selection regression tests for AP379."""
import hashlib
import json
from pathlib import Path
import socket

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import pytest

from notebooks.router_overhead_missingness_view import (
    FIXTURE, FIXTURE_SHA256, filter_ledger, make_figure, offline_guard, run_experiment,
)


def test_paired_coverage_and_selection():
    rows, strata, summary = run_experiment()
    assert len(rows) == 16 and len(strata) == 4
    assert summary.n_calls.tolist() == [8, 8]
    assert summary.n_parse_errors.tolist() == [4, 4]
    assert summary.n_client_errors.tolist() == [0, 0]
    assert summary.known_cost_calls.tolist() == summary.known_latency_calls.tolist() == [6, 6]
    assert summary.unknown_cost_calls.tolist() == [2, 2]
    assert summary.known_cost_coverage_pct.tolist() == [75, 75]
    assert summary.total_router_cost_usd.isna().all()
    assert summary.known_router_cost_usd.tolist() == pytest.approx([1.07, 0.8])
    assert summary.known_only_mean_cost_usd.tolist() == pytest.approx([1.07/6, 0.8/6])
    assert summary.mean_router_latency_s.tolist() == pytest.approx([10.7/6, 8/6])
    assert strata.known_cost_calls.tolist() == [2, 4, 4, 2]
    assert rows.loc[rows.status.eq("fallback"), "tier"].eq(2).all()
    paired = rows.pivot(index="id", columns="schedule", values="tier")
    assert paired.iloc[:, 0].equals(paired.iloc[:, 1])
    for schedule, part in rows.groupby("schedule"):
        observed = summary.set_index("schedule").loc[schedule]
        assert part.cost_usd.sum(min_count=1) == pytest.approx(observed.known_router_cost_usd)
        assert set(part.loc[part.cost_usd.isna(), "id"]) == set(FIXTURE["missing_ids"][schedule])
    assert rows.review_status.eq("not_reviewed").all()


def test_usage_flags_filter_and_fixture_hash():
    rows, _, _ = run_experiment()
    selected = filter_ledger(rows, schedule="missing_in_parse", id="S1")
    assert len(selected) == 1 and pd.isna(selected.iloc[0].cost_usd)
    assert pd.isna(selected.iloc[0].input_tokens)  # usage_missing
    prior = filter_ledger(rows, schedule="missing_in_parse", id="S2").iloc[0]
    assert pd.isna(prior.cost_usd) and prior.input_tokens == 10
    selected.loc[:, "review_status"] = "changed"
    assert rows.review_status.eq("not_reviewed").all()
    assert FIXTURE_SHA256 == hashlib.sha256(json.dumps(
        FIXTURE, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert FIXTURE_SHA256 == "c776a1e4fa15d3dca4a5c3a012fb66c4b01d91946e4b06b1f044c55e79cf2981"


def test_guard_and_plot():
    with offline_guard():
        with pytest.raises(AssertionError, match="offline guard"):
            socket.create_connection(("example.invalid", 443))
        with pytest.raises(AssertionError, match="offline guard"):
            socket.getaddrinfo("example.invalid", 443)
        from src.routers.llm_router import LLMRouter
        with pytest.raises(AssertionError, match="offline guard"):
            LLMRouter().client_factory("flash")
        rows, strata, summary = run_experiment()
    fig = make_figure(strata, summary)
    assert len(fig.axes) == 2
    for ax in fig.axes:
        assert ax.get_ylim()[0] == 0 and ax.get_legend() is not None
        assert ax.get_xlabel() and ax.get_ylabel()
    plt.close(fig)


def test_notebook_structure():
    nb = json.loads(Path("notebooks/router_overhead_missingness_offline.ipynb").read_text())
    source = "\n".join("".join(c["source"]) for c in nb["cells"])
    assert "run_experiment" in source and "offline_guard" in source
    assert "week04:34,50" in source and "not_reviewed" in source
    assert "SYNTHETIC" in source and "FIXTURE_SHA256" in source
