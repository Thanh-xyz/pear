# AP630 — independent cross-tier rendered-output regression

Run offline:

```sh
.venv/bin/python -m pytest tests/test_cascade_cross_tier_output_regression.py tests/test_cascade_cross_tier_dependence_notebook.py -q
```

The new test declares its own response schedule and two-vote dispatch oracle;
it does not use the inspected summary, helper, or fixture as expected output.
It parses actual saved and fresh-kernel pandas HTML cells using the standard
library, including q04's two regimes and exactly 12 dispatched calls. Potential
response tapes count only toward marginal correctness, never observed usage.

Both regimes have potential Flash correctness 4/8, but conditional correctness
is 4/4 versus 0/4. Final correctness is 6/8 versus 4/8; observed local/Flash/Pro
calls are [24,12,0] versus [24,12,6] (36/42 total). Synthetic costs are
0.144/0.744 USD and cumulative serial latencies are 48/72 seconds. Unobserved
Pro accuracy is `unknown (0/0)`, not measured zero. This illustrates the
downstream quality/latency trade-off, not a real-model benchmark or billing.

Artists are captured at the actual PNG export boundary: heights, annotations,
regime ticks, axis units, legends and zero baseline are checked against the
independent oracle. Saved PNG pixels are not treated as recoverable artists.
Negative controls mutate copies of both saved and fresh HTML: conditional
denominator 8, unknown replaced by zero, and a fabricated undispatched Pro call.
All must be rejected by the same HTML validator.

Execution clears saved outputs, starts a fresh guarded kernel under pytest's
temporary directory, and modifies only an in-memory notebook copy. Network and
default model client access are denied. The source notebook remains byte-equal;
no helper, notebook, production cascade, templates, or labels are modified.

Scope: offline self-consistency and latency evidence for week04:39,44 only.
Real validation / 200-sample work at :40–41 remains unverified and separate.
