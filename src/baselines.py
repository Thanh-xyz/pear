"""Offline baseline replay through the shared hash-bound label validator."""
from __future__ import annotations

from hashlib import sha256
import json
import math
from numbers import Real

import pandas as pd

from src.labeling import TIERS, build_labels, validate_contract
from src.metrics import apgr, cpt, pgr, summarize_observations

DEFAULT_SHARES = tuple(i / 10 for i in range(11))


def _share_grid(shares):
    values = list(shares)
    if (any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v)
            or not 0 <= v <= 1 for v in values) or len(set(values)) != len(values)
            or not values or min(values) != 0 or max(values) != 1):
        raise ValueError("Unique finite shares including 0 and 1 are required")
    return sorted(float(v) for v in values)


def _draw(seed, identifier):
    data = json.dumps([seed, identifier], ensure_ascii=False, separators=(",", ":")).encode()
    return int.from_bytes(sha256(data).digest()[:8], "big") / 2**64


def _replay(labels, routes, policy):
    observations = pd.DataFrame([
        {name: row[f"{name}_{tier}"] for name in ("correct", "cost_usd", "latency_s")}
        for row, tier in zip(labels.to_dict("records"), routes)
    ])
    result = summarize_observations(observations)
    result.update(policy=policy, strong_call_share=routes.count("pro") / len(routes),
                  tier_calls={t: routes.count(t) for t in TIERS},
                  latency_mean_s=(float(observations["latency_s"].mean())
                                  if observations["latency_s"].notna().all() else None))
    return result


def _mixture(local, pro, share):
    if share == 0:
        return local
    if share == 1:
        return pro
    return None if local is None or pro is None else (1 - share) * local + share * pro


def baseline_report(dataset, identity, responses, *, contract, split="val", scope_ids=None,
                    seed=42, shares=DEFAULT_SHARES, check_only=False):
    """Evaluate a complete, single-split scope; never filter to complete cases.

    Missing telemetry may block USD comparison without blocking answer accuracy.
    B* tier-order follows existing label semantics. Observed-cost B* is separate.
    All-wrong rows route to local, incurring its logged cost/latency, not zero.
    """
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    validate_contract(contract, identity)
    grid = _share_grid(shares)
    frame = pd.DataFrame(dataset)
    if split not in {"train", "val", "test"}:
        raise ValueError("Unknown evaluation split")
    scope = list(frame.loc[frame["split"].eq(split), "id"]) if scope_ids is None else list(scope_ids)
    by_id = frame.set_index("id")
    if not scope or set(scope) - set(by_id.index) or not by_id.loc[scope, "split"].eq(split).all():
        raise ValueError("Scope must be nonempty known IDs from exactly the declared split")
    labels, coverage, findings = build_labels(frame, identity, responses, contract=contract, scope_ids=scope)
    labels = labels.sort_values("id").reset_index(drop=True)
    result = dict(**identity, split=split, seed=seed,
                  scope_ids_sha256=sha256(json.dumps(sorted(scope), separators=(",", ":")).encode()).hexdigest(),
                  status="INCOMPLETE" if coverage["unknown_rows"] else "READY",
                  evidence_kind=("synthetic_fixture" if contract.get("evidence_kind") == "synthetic_fixture"
                                 else "validated_saved_responses"), coverage=coverage, findings=findings,
                  results=[], random_realized=[], random_expectation=[], curve_metrics=None, routes={},
                  oracle_cost_status="NOT_EVALUATED", oracle_cost_ambiguous_ids=[],
                  conventions=dict(random="SHA256(seed,ID) uniform threshold; nested local/pro dispatch",
                    random_expectation="analytic mixture, not an observed dispatch or quantile estimate",
                    all_wrong_fallback="local", tier_oracle="first correct local/flash/pro; not USD minimum",
                    cost_oracle="minimum logged USD among correct tiers; ties use tier order",
                    latency_scope="selected_model_log_replay_excludes_router_and_oracle_overhead",
                    curve_dedup="one point per realized pro-count; nested duplicate assignments are identical",
                    accuracy_scope="full declared scope only; no complete-case filtering"))
    if coverage["unknown_rows"] or check_only:
        return result
    rows = labels.to_dict("records")
    policies = {f"B{i}_{t}": [t] * len(rows) for i, t in enumerate(TIERS)}
    policies["B*_tier_order"] = [next((t for t in TIERS if r[f"correct_{t}"]), "local") for r in rows]
    ambiguous = [r["id"] for r in rows if any(r[f"correct_{t}"] and pd.isna(r[f"cost_usd_{t}"]) for t in TIERS)]
    result["oracle_cost_ambiguous_ids"] = ambiguous
    result["oracle_cost_status"] = "BLOCKED_UNKNOWN_CORRECT_COST" if ambiguous else "READY"
    if not ambiguous:
        policies["B*_observed_cost"] = [min((t for t in TIERS if r[f"correct_{t}"]),
            key=lambda t: (r[f"cost_usd_{t}"], TIERS.index(t)), default="local") for r in rows]
    records = [_replay(labels, route, policy) for policy, route in policies.items()]
    weak, _, strong = records[:3]
    for record in records:
        record["pgr"] = pgr(record["accuracy"], weak["accuracy"], strong["accuracy"])
    result["results"] = records
    for share in grid:
        route = ["pro" if share == 1 or _draw(seed, r["id"]) < share else "local" for r in rows]
        policy = "B3_p_" + repr(share)
        policies[policy] = route
        actual = _replay(labels, route, policy)
        actual.update(requested_pro_share=share,
                      pgr=pgr(actual["accuracy"], weak["accuracy"], strong["accuracy"]))
        result["random_realized"].append(actual)
        result["random_expectation"].append(dict(strong_call_share=share,
            accuracy=_mixture(weak["accuracy"], strong["accuracy"], share),
            cost_usd=_mixture(weak["cost_usd"], strong["cost_usd"], share),
            latency_mean_s=_mixture(weak["latency_mean_s"], strong["latency_mean_s"], share),
            latency_p50_s=None, latency_p95_s=None,
            metric_kind="analytic_random_expectation_not_observed_dispatch"))
    actual_curve = pd.DataFrame(result["random_realized"]).drop_duplicates("strong_call_share")
    def curve_metrics(curve):
        return dict(apgr_trapezoid=apgr(curve, weak["accuracy"], strong["accuracy"]),
                    cpt50_observed_grid=cpt(curve, .5, weak["accuracy"], strong["accuracy"]),
                    cpt80_observed_grid=cpt(curve, .8, weak["accuracy"], strong["accuracy"]))
    result["curve_metrics"] = dict(realized=curve_metrics(actual_curve),
                                     analytic_expectation=curve_metrics(result["random_expectation"]))
    result["routes"] = {p: [dict(id=r["id"], tier=t) for r, t in zip(rows, route)] for p, route in policies.items()}
    return result


def baseline_figure(report):
    """Plot USD/accuracy only for complete metrics; label evidence explicitly."""
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    if report["status"] != "READY" or not report["results"]:
        raise ValueError("Complete evaluated observations are required for a figure")
    if any(r["cost_usd"] is None for r in report["random_realized"] + report["results"]):
        raise ValueError("USD/accuracy plot requires complete selected-policy costs")
    fig, ax = plt.subplots(figsize=(9, 5.3))
    expected = pd.DataFrame(report["random_expectation"])
    realized = pd.DataFrame(report["random_realized"])
    ax.plot(expected.cost_usd, expected.accuracy, color="#6d7782", linestyle="--", label="B3 analytic expectation")
    ax.plot(realized.cost_usd, realized.accuracy, color="#31688e", marker="o", label="B3 seeded realization", alpha=.8)
    markers = ["s", "^", "D", "P", "X"]
    for r, marker in zip(report["results"], markers):
        ax.scatter([r["cost_usd"]], [r["accuracy"]], s=85, marker=marker, label=r["policy"], zorder=4)
    kind = "SYNTHETIC FIXTURE — NO PROVIDER BENCHMARK" if report["evidence_kind"] == "synthetic_fixture" else "Offline saved-response replay"
    ax.set(title=kind + f"\n{report['split']} scope, n={report['coverage']['scope_rows']}, seed={report['seed']}",
           xlabel="Selected model USD total in scope", ylabel="Accuracy", xlim=(0, None), ylim=(0, 1.05))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.grid(alpha=.18); ax.set_axisbelow(True)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False, fontsize=9)
    fig.text(.02, .015, "Oracles use hindsight. All-wrong fallback: local. Router overhead and provider bills are not measured.", fontsize=8)
    fig.tight_layout(rect=(0, .05, 1, 1))
    return fig
