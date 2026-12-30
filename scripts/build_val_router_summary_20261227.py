#!/usr/bin/env python
"""Build a provenance-preserving val router summary; no inference or APIs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report/results/router-summary-val-20261227"
INPUTS = {
    "router_metrics": "report/results/val-router-20261226/routers.csv",
    "router_bounds": "report/results/val-router-20261226/router_bounds.csv",
    "heldout_bounds_comparison": "report/results/val-heldout-comparison-20261226/router_bounds_comparison.csv",
    "phobert_val_auc": "report/results/phobert-val-20261227/auc_val.csv",
    "phobert_latency": "report/results/phobert-latency-kaggle-20261227/latency_kaggle_cpu.json",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    p = {key: ROOT / rel for key, rel in INPUTS.items()}
    absent = [str(path.relative_to(ROOT)) for path in p.values() if not path.is_file()]
    if absent:
        raise FileNotFoundError(f"missing required inputs: {absent}")
    routers = pd.read_csv(p["router_metrics"])
    bounds = pd.read_csv(p["router_bounds"])
    comparison = pd.read_csv(p["heldout_bounds_comparison"])
    auc = pd.read_csv(p["phobert_val_auc"])
    latency = json.loads(p["phobert_latency"].read_text())
    b = bounds.set_index("router")
    c = comparison.set_index("router")
    r = routers.set_index("router")
    auc_by_tier = auc.set_index("tier")
    latency_by_variant = {x["variant"]: x for x in latency["results"]}
    rows: list[dict] = []

    def source_value(rel: str, col: str) -> str:
        return f"{rel}:{col}"

    for name in r.index:
        rr, bb, cc = r.loc[name], b.loc[name], c.loc[name]
        rows.append({
            "router": name,
            "auc": rr["local_auc"] if pd.notna(rr["local_auc"]) else "không có trong nguồn",
            "accuracy_lower": bb["lower_bound"],
            "accuracy_upper": bb["upper_bound"],
            "coverage": cc["val_coverage"],
            "denominator": "475 assigned; 493 val IDs tổng, 18 excluded/không assigned",
            "router_latency_p50_ms": rr["cpu_p50_ms"],
            "router_latency_p95_ms": rr["cpu_p95_ms"],
            "latency_hardware": "không có trong nguồn (đo CPU local; phần cứng không ghi trong CSV)",
            "cost": None,
            "status": "ĐÃ ĐO",
            "apgr_cpt_accuracy_at_opt_tau": "không có trong nguồn",
            "provenance": "; ".join([
                source_value(INPUTS["router_metrics"], "local_auc,cpu_p50_ms,cpu_p95_ms"),
                source_value(INPUTS["router_bounds"], "lower_bound,upper_bound"),
                source_value(INPUTS["heldout_bounds_comparison"], "val_coverage,val_n"),
            ]),
        })

    phobert_scores = "; ".join(
        f"{tier}={auc_by_tier.loc[tier, 'auc']:.6f} (n={int(auc_by_tier.loc[tier, 'n_valid'])})"
        for tier in ("local", "flash", "pro")
    )
    for variant in ("pytorch_fp32_cpu_batch1", "pytorch_int8_dynamic_cpu_batch1"):
        x = latency_by_variant[variant]
        rows.append({
            "router": "R4_PhoBERT",
            "auc": phobert_scores,
            "accuracy_lower": "không có trong nguồn",
            "accuracy_upper": "không có trong nguồn",
            "coverage": "không có trong nguồn",
            "denominator": "AUC valid n: local 480, flash 261, pro 23; latency n=100",
            "router_latency_p50_ms": x["p50_ms"],
            "router_latency_p95_ms": x["p95_ms"],
            "latency_hardware": f"Kaggle CPU; {latency['hardware']['cpu_count']} CPUs, {latency['hardware']['torch_threads']} torch threads; {latency['hardware']['processor']}; {variant}",
            "cost": None,
            "status": "ĐÃ ĐO",
            "apgr_cpt_accuracy_at_opt_tau": "không có trong nguồn",
            "provenance": f"{INPUTS['phobert_val_auc']}:auc,n_valid; {INPUTS['phobert_latency']}:results[{variant}].p50_ms,p95_ms,n",
        })
    for name in ("R5", "R6", "R7"):
        rows.append({
            "router": name, "auc": "không có trong nguồn", "accuracy_lower": "không có trong nguồn",
            "accuracy_upper": "không có trong nguồn", "coverage": "không có trong nguồn",
            "denominator": "không có trong nguồn", "router_latency_p50_ms": "không có trong nguồn",
            "router_latency_p95_ms": "không có trong nguồn", "latency_hardware": "không có trong nguồn",
            "cost": None, "status": "CHƯA CHẠY", "apgr_cpt_accuracy_at_opt_tau": "không có trong nguồn",
            "provenance": "không có trong nguồn",
        })
    OUT.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT / "summary.csv", index=False)
    manifest = {
        "task_id": "AP12009", "split": "val only; no test metrics used",
        "inputs": {key: {"path": rel, "sha256": sha256(p[key])} for key, rel in INPUTS.items()},
        "outputs": {"summary.csv": sha256(OUT / "summary.csv")},
        "rows": len(frame), "notes": [
            "Cost is null because no verified cost source is available.",
            "R4 has AUC by tier and two separately measured Kaggle CPU latency variants; bounds/coverage absent.",
            "R1/R2/R3 bounds are source values; APGR/CPT/optimal-threshold accuracy are not computed.",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(frame.to_string(index=False))
    print(f"wrote {OUT / 'summary.csv'} rows={len(frame)}")


if __name__ == "__main__":
    main()
