from copy import deepcopy

import pandas as pd
import pytest

from examples.chain_tail_latency_offline import STEPS, run_example, summarize


@pytest.fixture(scope="module", params=[False, True], ids=["complete", "missing"])
def experiment(request):
    return request.param, run_example(missing=request.param)


def test_locked_tail_and_marginals(experiment):
    missing, data = experiment
    summary = data["summary"].set_index("schedule")
    assert summary["e2e_proxy_p95_known_s"].to_dict() == {"aligned": 30., "disjoint": 12.}
    assert summary["e2e_proxy_p50_known_s"].tolist() == [3., 3.]
    assert summary["sum_step_p95_known_s"].tolist() == [30., 30.]
    assert summary["total_calls"].tolist() == [300, 300]
    assert summary["known_requests"].tolist() == [99 if missing else 100] * 2
    assert summary["coverage"].tolist() == [.99 if missing else 1.] * 2
    for step in STEPS:
        traces = data["traces"]
        groups = [traces.loc[traces["schedule"].eq(schedule) & traces["step"].eq(step), "latency_s"]
                  for schedule in ("aligned", "disjoint")]
        assert sorted(groups[0].dropna()) == sorted(groups[1].dropna())
        assert groups[0].isna().sum() == groups[1].isna().sum()
    assert data["steps"]["p95_s"].tolist() == [10.] * 6
    assert data["steps"]["p50_s"].tolist() == [1.] * 6


def test_only_latency_pairing_changes(experiment):
    _, data = experiment
    left, right = data["runs"][:100], data["runs"][100:]
    for a, b in zip(left, right):
        a, b = deepcopy(a), deepcopy(b)
        a.pop("schedule")
        b.pop("schedule")
        for run in (a, b):
            run["result"].pop("latency_s")
            for trace in run["result"]["traces"]:
                trace.pop("latency_s")
            for call in run["ledger"]:
                call["response"].pop("latency_s")
        assert a == b  # Includes question, prompts, text, tiers, verdict, usage/cost.


def test_trace_total_and_unknown(experiment):
    missing, data = experiment
    for run in data["runs"]:
        result = run["result"]
        values = [t["latency_s"] for t in result["traces"]]
        assert values == [c["response"]["latency_s"] for c in run["ledger"]]
        expected = None if any(v is None for v in values) else sum(values)
        assert result["latency_s"] == expected
        assert result["cost_usd"] is None
        if missing and run["request_id"] == "099":
            assert result["latency_s"] is None
    steps = data["steps"].set_index(["schedule", "step"])
    assert steps.loc[("aligned", "analyze"), "coverage"] == (.99 if missing else 1.)


def test_all_unknown_has_no_quantiles_or_zero_totals():
    data = run_example()
    requests, traces = data["requests"].copy(), data["traces"].copy()
    requests["latency_s"] = None
    traces["latency_s"] = None
    steps, summary = summarize(requests, traces)
    assert steps["known"].eq(0).all()
    assert steps["coverage"].eq(0).all()
    assert steps[["p50_s", "p95_s"]].isna().all().all()
    assert summary["coverage"].eq(0).all()
    assert summary[["e2e_proxy_p50_known_s", "e2e_proxy_p95_known_s",
                    "sum_step_p95_known_s"]].isna().all().all()
    assert pd.isna(summary.iloc[0]["sum_step_p95_known_s"])
