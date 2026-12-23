"""AP208: fixed marginal latencies, different request-level coupling; offline only."""
from __future__ import annotations

import json

import pandas as pd

from src.chains.chain import run_chain


STEPS = ("analyze", "solve", "verify")
SCHEDULES = ("aligned", "disjoint")
N_REQUESTS = 100
RESPONSES = (
    json.dumps(dict(dang_bai="cộng", kien_thuc=["cộng"], ke_hoach=["tính tổng"])),
    "Đáp án: 2",
    '{"hop_le": true, "loi": ""}',
)
LIMITATION = (
    "Synthetic seconds, not measured wall-clock latency or a real benchmark. "
    "End-to-end proxy = sum of sequential response latencies; excludes overhead. "
    "Real usage, pricing and cost unknown. No configuration selection."
)


def latency_schedule(schedule, request_index, *, missing=False):
    """Locked before execution: 10 slow observations per step, each out of 100."""
    if schedule not in SCHEDULES:
        raise ValueError("unknown schedule")
    values = []
    for step_index in range(3):
        start = 0 if schedule == "aligned" else 10 * step_index
        value = 10.0 if start <= request_index < start + 10 else 1.0
        values.append(value)
    # Same missing observation in both schedules, outside every slow block.
    if missing and request_index == 99:
        values[0] = None
    return tuple(values)


class FakeClient:
    """Response telemetry only: no clock, sleeping, config, credentials or network."""

    def __init__(self, latencies):
        self.latencies = latencies
        self.ledger = []

    def generate(self, prompt):
        index = len(self.ledger)
        response = dict(text=RESPONSES[index], latency_s=self.latencies[index])
        self.ledger.append(dict(prompt=prompt, response=response.copy()))
        return response


def summarize(requests, traces):
    """Linear empirical quantiles on known values, with explicit denominators."""
    steps = []
    summaries = []
    for schedule, group in traces.groupby("schedule", sort=False):
        for step, calls in group.groupby("step", sort=False):
            values = calls["latency_s"].astype(float)
            steps.append(dict(schedule=schedule, step=step, calls=len(calls),
                              known=int(values.notna().sum()), coverage=values.notna().mean(),
                              p50_s=values.quantile(.5, interpolation="linear"),
                              p95_s=values.quantile(.95, interpolation="linear")))
    step_table = pd.DataFrame(steps)
    for schedule, group in requests.groupby("schedule", sort=False):
        values = group["latency_s"].astype(float)
        p95s = step_table.loc[step_table["schedule"] == schedule, "p95_s"]
        summaries.append(dict(
            schedule=schedule, requests=len(group), total_calls=int(group["total_calls"].sum()),
            known_requests=int(values.notna().sum()), coverage=values.notna().mean(),
            e2e_proxy_p50_known_s=values.quantile(.5, interpolation="linear"),
            e2e_proxy_p95_known_s=values.quantile(.95, interpolation="linear"),
            sum_step_p95_known_s=p95s.sum(min_count=len(STEPS)),
        ))
    return step_table, pd.DataFrame(summaries)


def run_example(*, missing=False):
    rows, calls, runs = [], [], []
    for schedule in SCHEDULES:
        for index in range(N_REQUESTS):
            question = f"[AP208:{index:03}] Tính 1 + 1."
            latencies = latency_schedule(schedule, index, missing=missing)
            client = FakeClient(latencies)
            result = run_chain(question, config="C2", max_verify_retries=0,
                               client_factory=lambda tier: client)
            # Reconcile raw response telemetry -> trace -> strict request total.
            assert result.total_calls == len(client.ledger) == len(result.traces) == 3
            assert tuple(t.step for t in result.traces) == STEPS
            assert tuple(t.latency_s for t in result.traces) == latencies
            expected = None if None in latencies else sum(latencies)
            assert result.latency_s == expected
            assert result.verify_passed is True and result.verify_loops == 1
            key = dict(schedule=schedule, request_id=f"{index:03}")
            rows.append(dict(**key, question=question, latency_s=result.latency_s,
                             total_calls=result.total_calls))
            for trace in result.traces:
                calls.append(dict(**key, step=trace.step, latency_s=trace.latency_s))
            runs.append(dict(**key, result=result.to_dict(), ledger=client.ledger))
    # Object dtype preserves None in per-request/trace evidence; pandas quantiles
    # use explicit float copies, where NaN is an unknown, never an imputed zero.
    requests = pd.DataFrame(rows, dtype=object)
    traces = pd.DataFrame(calls, dtype=object)
    steps, summary = summarize(requests, traces)
    return dict(requests=requests, traces=traces, steps=steps, summary=summary,
                runs=runs, limitation=LIMITATION)


def main():
    for missing in (False, True):
        result = run_example(missing=missing)
        print(f"\nmissing_latency={missing}")
        print(result["steps"].to_string(index=False))
        print(result["summary"].to_string(index=False))
    print(LIMITATION)


if __name__ == "__main__":
    main()
