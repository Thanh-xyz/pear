# LLMRouter aggregate numeric contract (AP132, offline)

`LLMRouter.telemetry_summary()` summarizes calls since reset without dispatching
or mutating observations. Routing, difficulty parsing and per-call validation are
unchanged. All emitted numeric values are finite, or the measurement is `null`.

- No calls: `n_calls=0`, cost totals and latency statistics are `null`.
- All costs unknown: both totals are `null`; `unknown_cost_calls=n_calls`.
- Partial unknown: total cost is `null`, known cost is the sum of **all** known
  costs (including measured zero), and the unknown count is retained.
- Fully observed zero: both totals are `0.0`, not unknown. Observed zero latency
  likewise stays `0.0`. Latency statistics exclude only unknown observations.
- Known costs use `math.fsum`. If that sum exceeds finite float range, summary
  raises `ValueError("known_router_cost_usd aggregate overflow")`, even if another
  call has unknown cost. No partial summary is returned, no observations are
  dropped, and overflow is never represented as zero. The error identifies the
  known-cost field; it is not a routing/client/parse error.
- Latency mean uses maximum scaling; p50/p95 use sorted linear interpolation
  `low + (high-low)*fraction`. With nonnegative finite per-call measurements,
  these statistics remain finite even when the unscaled latency sum overflows.
  Floating-point rounding can differ slightly from the previous NumPy mean.
- Error/call/difficulty counters retain their meanings. Summary success or failure
  leaves history intact; `reset_telemetry()` clears it normally.

Regression uses fake clients only, including repeated maximum finite floats,
unknowns and zero; Decimal references check latency results independently.
Shared metrics, proxy accounting and diagnostics contracts are not changed.
This completes only the offline runtime numeric contract, **not** measurement or
acceptance of router overhead on real validation data. Real cost/latency: unknown.
