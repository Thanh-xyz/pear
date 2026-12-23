"""AP326: deterministic total-cost break-even experiment, no live clients."""
from __future__ import annotations

import json
from math import fsum
from types import SimpleNamespace

from src.routers.llm_router import LLMRouter


# Arbitrary USD/call fixtures, NOT a provider price catalog. Binary-exact values
# make the zero-saving scenario exact rather than a rounding convention.
PRICES = {"router": 0.25, "local": 1.0, "flash": 1.0, "pro": 2.0}
TIERS = ("local", "flash", "pro")
N = 8


def complete_sum(values):
    """An absent call costs zero; an observed call with unknown cost does not."""
    values = list(values)
    return None if any(v is None for v in values) else fsum(values)


def measured_cost(response):
    extra = response.get("extra", {})
    if extra.get("usage_missing") or extra.get("prior_attempt_usage_unknown"):
        return None
    return response.get("cost_usd")


class FixtureClient:
    """Only generate() writes the call ledger; no config/env/key loading."""

    def __init__(self, ledger, unknown):
        self.ledger, self.unknown = ledger, unknown

    def call(self, sample_id, role, tier, *, difficulty=1, failure=None):
        def generate(prompt):
            response = {
                "text": json.dumps({"difficulty": difficulty, "reason": "fixture"})
                if role == "router" else "synthetic answer",
                "input_tokens": 10, "output_tokens": 2, "thinking_tokens": 0,
                "latency_s": 0.5, "error": None,
                "cost_usd": PRICES["router" if role == "router" else tier],
            }
            if failure == "parse":
                response["text"] = "invalid difficulty JSON"
            elif failure == "client":
                response["error"] = "synthetic_failure"
            mode = self.unknown.get((sample_id, role))
            if mode == "usage":
                # Keep raw numeric defaults: the missing-usage flag must win.
                response["extra"] = {"usage_missing": True}
            elif mode == "cost":
                response["cost_usd"] = None
            self.ledger.append({"id": sample_id, "role": role, "tier": tier,
                                "cost_usd": measured_cost(response)})
            return response
        return SimpleNamespace(generate=generate)


def run_scenario(n_cheap, *, unknown=None):
    """Eight requests; one failed cheap solve retries once on Pro.

    Two other requests exercise router parse/client failure -> direct Pro.
    These are solver costs, NOT extra fallback solves. Difficulty 1/3 covers
    both cheap tiers; threshold and routing implementation remain unchanged.
    """
    if type(n_cheap) is not int or not 1 <= n_cheap <= N - 2:
        raise ValueError("n_cheap must be an integer in [1, 6]")
    ledger, rows = [], []
    factory = FixtureClient(ledger, unknown or {})
    for i in range(N):
        sample_id = f"synthetic-{i:02d}"
        failure = "parse" if i == N - 2 else "client" if i == N - 1 else None
        difficulty = (1 if i % 2 == 0 else 3) if i < n_cheap else 5
        router = LLMRouter(examples=(), client_factory=lambda tier: factory.call(
            sample_id, "router", tier, difficulty=difficulty, failure=failure))
        tiers, observations = router.route_with_telemetry([sample_id], 0.5)
        tier = TIERS[tiers[0]]
        # Per-request observation, not cumulative router history.
        ledger[-1]["cost_usd"] = observations[0]["cost_usd"]
        solver = factory.call(sample_id, "solver", tier,
                              failure="client" if i == 0 else None).generate(sample_id)
        if solver["error"]:
            factory.call(sample_id, "fallback", "pro").generate(sample_id)
        factory.call(sample_id, "baseline", "pro").generate(sample_id)
        calls = [c for c in ledger if c["id"] == sample_id]
        costs = {role + "_cost_usd": complete_sum(
            c["cost_usd"] for c in calls if c["role"] == role)
            for role in ("router", "solver", "fallback", "baseline")}
        rows.append({"id": sample_id, "solver_tier": tier,
                     "router_failure": failure, **costs,
                     "adaptive_cost_usd": complete_sum(
                         c["cost_usd"] for c in calls if c["role"] != "baseline")})
    totals = {role + "_cost_usd": complete_sum(
        c["cost_usd"] for c in ledger if c["role"] == role)
        for role in ("router", "solver", "fallback", "baseline")}
    adaptive = complete_sum(c["cost_usd"] for c in ledger if c["role"] != "baseline")
    baseline = totals["baseline_cost_usd"]
    savings = None if adaptive is None or baseline is None else baseline - adaptive
    return {"n": N, "n_cheap_attempts": n_cheap, "cheap_fraction": n_cheap / N,
            "n_solver_fallbacks": 1, "solver_fallback_fraction": 1 / N,
            "break_even_cheap_fraction": (PRICES["router"] + PRICES["pro"] / N)
            / (PRICES["pro"] - PRICES["local"]),
            **totals, "adaptive_cost_usd": adaptive, "savings_usd": savings,
            "savings_fraction": None if savings is None else savings / baseline,
            "unknown_calls": sum(c["cost_usd"] is None for c in ledger),
            "rows": rows, "ledger": ledger}


def run_example():
    return {"kind": "synthetic_offline_not_val_or_provider_benchmark",
            "synthetic_prices_usd_per_call": dict(PRICES), "real_prices": None,
            "scenarios": [run_scenario(n) for n in (2, 4, 6)]}


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
