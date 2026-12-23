"""Reproducible fake LLMRouter -> ProxyPipeline -> SQLite accounting example.

Run: .venv/bin/python -m examples.router_overhead_offline
All costs/tokens/provider latencies are synthetic fixtures, not real prices.
"""
from __future__ import annotations

import json
from math import fsum, isclose
from types import SimpleNamespace
from typing import Any

from proxy.pipeline import ProxyPipeline, question_sha256
from proxy.store import RequestStore
from src.routers.llm_router import LLMRouter


QUESTION = "Tính 12 + 35."
DIFFICULTY = 3
SCENARIOS = ("valid", "repeat", "usage_unknown", "parse_fallback", "force_bypass")


class FakeFactory:
    """Record actual generate invocations, including their role and tier.

    Distinct router costs on successive calls expose accidental history reuse.
    These arbitrary nonzero fixture amounts are NOT a provider price catalog.
    """

    def __init__(self, role: str) -> None:
        self.role = role
        self.scenario = "valid"
        self.calls: list[dict[str, Any]] = []

    def __call__(self, tier: str) -> Any:
        def generate(prompt: str) -> dict[str, Any]:
            ordinal = len(self.calls) + 1
            router = self.role == "router"
            response = {
                "text": (json.dumps({"difficulty": DIFFICULTY, "reason": "synthetic fixture"})
                         if router else "[SYNTHETIC solver] 47"),
                "input_tokens": 11 if router else 23,
                "output_tokens": 3 if router else 5,
                "thinking_tokens": 2 if router else 7,
                "cost_usd": (ordinal * (0.001 if tier == "local" else 0.003)
                             if router else 0.02),
                "latency_s": 9.0 if router else 17.0,
                "error": None,
            }
            if router and self.scenario == "parse_fallback":
                response["text"] = "not JSON"
            if router and self.scenario == "usage_unknown":
                # Deliberately retain raw defaults: usage_missing must override them.
                response["extra"] = {"usage_missing": True}
            self.calls.append({"role": self.role, "tier": tier, "prompt": prompt,
                               "response": response})
            return response

        return SimpleNamespace(generate=generate)


def _cost(calls: list[dict[str, Any]]) -> float | None:
    if any(c["response"].get("extra", {}).get("usage_missing")
           or c["response"].get("cost_usd") is None for c in calls):
        return None
    return fsum(c["response"]["cost_usd"] for c in calls)


def _same_cost(left: float | None, right: float | None) -> bool:
    return left is right if left is None or right is None else isclose(left, right)


def run_example() -> dict[str, Any]:
    """Ten requests; fresh memory stores per router tier, repeated shared pipeline.

    No cache, cascade, network, model config loading or default client factory.
    C1 makes fallback Pro exactly one solver invocation, not a multi-step chain.
    """
    rows = []
    stats = {}
    for router_tier in ("local", "flash"):
        router_factory, solver_factory = FakeFactory("router"), FakeFactory("solver")
        router = LLMRouter(router_tier=router_tier, client_factory=router_factory)
        # Diagnostic history is intentionally poisoned; it is not request accounting.
        router.telemetry.append({"cost_usd": 999.0, "input_tokens": 999999})
        with RequestStore(":memory:") as store:
            pipeline = ProxyPipeline(router=router, client_factory=solver_factory,
                                     store=store, enable_cache=False, pro_chain_config="C1")
            for scenario in SCENARIOS:
                router_factory.scenario = scenario
                nr, ns = len(router_factory.calls), len(solver_factory.calls)
                result = pipeline.answer(QUESTION, force_tier=(
                    "flash" if scenario == "force_bypass" else None))
                rcalls, scalls = router_factory.calls[nr:], solver_factory.calls[ns:]
                router_cost, solver_cost = _cost(rcalls), _cost(scalls)
                total = (None if router_cost is None or solver_cost is None
                         else fsum((router_cost, solver_cost)))
                stored = store._db.execute(
                    "SELECT question_hash, tier, cost, tokens_in, tokens_out, thinking_tokens "
                    "FROM requests ORDER BY id DESC LIMIT 1").fetchone()
                if not (_same_cost(total, result["cost_usd"]) and
                        _same_cost(total, stored[2]) and
                        stored[:2] == (question_sha256(QUESTION), result["tier"]) and
                        stored[3:] == (result["tokens_in"], result["tokens_out"],
                                       result["thinking_tokens"])):
                    raise AssertionError("Factory ledger / pipeline / SQLite mismatch")
                rows.append({
                    "router_tier": router_tier, "scenario": scenario,
                    "question": QUESTION, "difficulty_fixture": DIFFICULTY,
                    "solver_tier": result["tier"],
                    "router_calls": len(rcalls), "solver_calls": len(scalls),
                    "solver_call_tiers": [c["tier"] for c in scalls],
                    "router_cost": router_cost, "solver_cost": solver_cost,
                    "total_cost": total, "pipeline_cost": result["cost_usd"],
                    "store_cost": stored[2],
                    "tokens_in": result["tokens_in"], "tokens_out": result["tokens_out"],
                    "thinking_tokens": result["thinking_tokens"],
                    "x_router": {"tier": router_tier, "cost_usd": router_cost,
                                 "bypassed": not rcalls},
                    "synthetic_logged_latency": {
                        "unit": "seconds", "router": [c["response"]["latency_s"] for c in rcalls],
                        "solver": [c["response"]["latency_s"] for c in scalls]},
                    "measured_in_process_wall_clock_ms": {
                        "router": result["router_ms"], "request": result["latency_ms"]},
                })
            stats[router_tier] = store.get_stats()
    return {"kind": "synthetic_offline_fixture_not_provider_benchmark",
            "currency": "USD (arbitrary synthetic fixture amounts)",
            "real_prices": None, "real_provider_latency": None,
            "rows": rows, "store_stats": stats}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
