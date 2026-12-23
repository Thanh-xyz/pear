# Offline router comparison assembler (synthetic only)

`eval.router_comparison.assemble_router_comparison` consumes simulator summaries,
not predictions or raw logs. It never fits, calls models, selects a router or
chooses an official threshold. Existing missing files were new deliverables, not
required input dependencies.

```python
from eval.simulate import simulate_router
from eval.router_comparison import assemble_router_comparison
from src.routers.base import ConstantRouter

rows = []
for i in range(3):
    row = dict(id=str(i), question="synthetic", source="synthetic", split="val")
    for tier in ("local", "flash", "pro"):
        row.update({f"correct_{tier}": True, f"cost_usd_{tier}": .1,
                    f"latency_s_{tier}": 1.})
    rows.append(row)
summaries = {alias: simulate_router(ConstantRouter(i), rows, [.2, .8],
                                    measure_overhead=False)[0]
             for i, alias in enumerate(["R1", "R2", "R3"])}
comparison = assemble_router_comparison(summaries, expected_routers=["R1", "R2", "R3"])
print(comparison["table"])
print(comparison["coverage"])
```

Aliases are caller declarations, not inferred from router class names. Declare
the entire intended router roster (e.g. R1–R7) in `expected_routers`; a missing
router is recorded in `missing_routers` and every absent union-grid point is
`present=False` in `coverage`. There is no silent intersection of configurations.
Duplicate alias/threshold keys, nonfinite thresholds, mismatched split, scope
size, ordered ID digest, incompatible declared metric semantics and invalid
numeric telemetry raise `ValueError`. Thresholds follow the simulator's [0,1]
contract. Hashes are validated declarations, not proof of underlying file content.

The table preserves simulator strict vs observed metrics, logged cost vs billed
cost, model latency vs router overhead vs replay-plus-router latency. Counts and
fractions report telemetry coverage independently of configuration coverage.
Null remains unknown, never zero; missing counts give null coverage. Unknown
metric fields have per-row reasons. AUC/APGR/CPT are not inferred, with reasons
in `unavailable_metrics`. Pandas represents some nulls as NaN internally; use
`table.to_json(orient="records")` for JSON null rather than dumping raw records.
This utility cannot certify provenance or deployment latency. This synthetic
example is not a validation run, official operating point or Pareto selection.
