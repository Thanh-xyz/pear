"""AP379 synthetic fixture/presentation; routing and accounting come from src."""
from contextlib import contextmanager
import hashlib
import json
import math
import socket
from unittest.mock import patch

import matplotlib.pyplot as plt
import pandas as pd

from src.routers.llm_router import LLMRouter


SEED = 379  # Locked deterministic fixture; no random sampling.
FIXTURE = {
    "seed": SEED,
    "scope": "SYNTHETIC, not deployment budget or validation benchmark",
    "calls": [
        {"id": f"S{i+1}", "text": '{"difficulty": 2}', "cost_usd": cost,
         "latency_s": cost * 10}
        for i, cost in enumerate((0.01, 0.02, 0.03, 0.04))
    ] + [
        {"id": f"F{i+1}", "text": "invalid JSON", "cost_usd": cost,
         "latency_s": cost * 10}
        for i, cost in enumerate((0.1, 0.2, 0.3, 0.4))
    ],
    "missing_ids": {"missing_in_parse": ["S1", "S2"],
                    "missing_in_fallback": ["F1", "F2"]},
    "threshold_demo": 0.5,
}
FIXTURE_SHA256 = hashlib.sha256(
    json.dumps(FIXTURE, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()


@contextmanager
def offline_guard():
    """Deny network and default client construction, restoring both on exit."""
    def deny(*args, **kwargs):
        raise AssertionError("AP379 offline guard: forbidden network/default client")
    with patch("socket.socket.connect", deny), patch("socket.socket.connect_ex", deny), \
         patch("socket.create_connection", deny), patch("socket.getaddrinfo", deny), \
         patch("src.routers.llm_router._default_client_factory", deny):
        yield


class FixtureClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.n_calls = 0

    def generate(self, prompt):
        self.n_calls += 1
        return next(self.responses)


def run_experiment():
    """Replay two missingness masks over identical IDs and parse outcomes."""
    ledger, summaries = [], []
    with offline_guard():
        for schedule, missing_ids in FIXTURE["missing_ids"].items():
            responses = []
            for call in FIXTURE["calls"]:
                response = {k: v for k, v in call.items() if k != "id"}
                response.update(input_tokens=10, output_tokens=2, thinking_tokens=0)
                if call["id"] in missing_ids:
                    # Nonzero raw cost is deliberately present: src must mask it.
                    flag = ("usage_missing" if call["id"] == missing_ids[0]
                            else "prior_attempt_usage_unknown")
                    response["extra"] = {flag: True}
                    response["latency_s"] = None
                responses.append(response)
            client = FixtureClient(responses)
            router = LLMRouter(client_factory=lambda tier: client, examples=())
            tiers, observations = router.route_with_telemetry(
                [f"SYNTHETIC {c['id']}" for c in FIXTURE["calls"]],
                threshold=FIXTURE["threshold_demo"],
            )
            summary = router.telemetry_summary()  # authoritative accounting
            assert client.n_calls == len(FIXTURE["calls"])
            costs = [o["cost_usd"] for o in observations if o["cost_usd"] is not None]
            assert math.isclose(summary["known_router_cost_usd"], math.fsum(costs))
            assert summary["total_router_cost_usd"] is None
            summary.update(schedule=schedule, known_cost_calls=len(costs),
                           known_cost_coverage_pct=100 * len(costs) / len(observations),
                           known_only_mean_cost_usd=math.fsum(costs) / len(costs),
                           known_latency_calls=sum(o["latency_s"] is not None for o in observations))
            summaries.append(summary)
            for call, tier, obs in zip(FIXTURE["calls"], tiers, observations, strict=True):
                ledger.append({"schedule": schedule, "id": call["id"],
                               "status": "fallback" if obs["difficulty"] is None else "parse_success",
                               "tier": tier, **obs, "review_status": "not_reviewed"})
    rows = pd.DataFrame(ledger)
    # Nullable dtype: unknown survives as pd.NA rather than a misleading zero.
    rows[["cost_usd", "latency_s"]] = rows[["cost_usd", "latency_s"]].astype("Float64")
    strata = rows.groupby(["schedule", "status"], sort=False).agg(
        n_calls=("id", "size"), known_cost_calls=("cost_usd", "count"),
        known_latency_calls=("latency_s", "count"),
        known_cost_usd=("cost_usd", lambda x: x.sum(min_count=1)),
        known_only_mean_cost_usd=("cost_usd", "mean"),
        known_only_mean_latency_s=("latency_s", "mean"),
    ).reset_index()
    strata["coverage_pct"] = 100 * strata.known_cost_calls / strata.n_calls
    summary = pd.DataFrame(summaries)
    summary["total_router_cost_usd"] = pd.array(summary.total_router_cost_usd, dtype="Float64")
    return rows, strata, summary


def filter_ledger(rows, *, schedule=None, status=None, id=None):
    result = rows.copy(deep=True)
    for key, value in (("schedule", schedule), ("status", status), ("id", id)):
        if value is not None:
            result = result.loc[result[key].eq(value)].copy(deep=True)
    return result


def render_table(frame):
    """Complete HTML view: explicit unknowns, no hidden columns or imputation."""
    from IPython.display import HTML
    visible = frame.astype(object).where(frame.notna(), "unknown")
    return HTML(visible.to_html(index=False, na_rep="unknown", float_format=lambda x: f"{x:.12g}"))


def make_figure(strata, summary):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    schedules = list(summary.schedule)
    for offset, status in ((-0.18, "parse_success"), (0.18, "fallback")):
        part = strata.loc[strata.status.eq(status)].set_index("schedule").loc[schedules]
        bars = axes[0].bar([i + offset for i in range(2)], part.coverage_pct,
                           width=0.36, label=status)
        axes[0].bar_label(bars, labels=[f"{n}/{d}" for n, d in zip(part.known_cost_calls, part.n_calls)])
    axes[0].set(xticks=range(2), xticklabels=schedules, ylim=(0, 115),
                xlabel="Synthetic missingness schedule", ylabel="Known cost / stratum calls (%)",
                title="Same overall coverage: 6/8 = 75%")
    bars = axes[1].bar(schedules, summary.known_only_mean_cost_usd,
                       label="Known-only mean; NOT total / all calls")
    axes[1].bar_label(bars, fmt="%.4f", padding=3)
    axes[1].set(xlabel="Synthetic missingness schedule", ylabel="USD / known-cost call (n=6 each)",
                ylim=(0, 0.22), title="Selection changes the observed mean")
    for ax in axes:
        ax.legend(loc="upper center", fontsize=8)
        ax.tick_params(axis="x", labelsize=8)
    return fig
