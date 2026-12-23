# AP624 — independent AP415 output regression

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_proxy_pooled_percentiles_output_regression.py -q
```

The tests clear outputs in memory and execute AP415 in a fresh kernel. Socket
connections, datagrams and DNS are denied; every SQLite connection must be under
an active `AP415-pooled-` temporary directory. Database files must be gone after
execution. Neither the source notebook nor the real collection ledger is written.

The independent frozen request specification is duplicated in the test, not
imported from the example. Actual `log_request` latency inputs are captured and
checked against it. A sorted-list linear interpolation oracle computes expected
values from those fixed requests, never from `results`, `comparisons` or pooled
output. The test parses both saved and freshly displayed HTML, including all nine
coverage rows and six percentile rows. Complete is 13/13 total/observed, missing
16/13 and all-missing 7/0. All-missing percentiles must display `null`, not zero.

At `plt.show`, the actual artists are captured: eight bars per axis, positions,
widths, heights, tick locations/labels, limits, titles, units and legend. Pooled
p50/p95 are 30/1400 synthetic ms. Both batch estimators must be labeled invalid;
there is no numeric all-missing subplot. Numeric HTML tolerates six-decimal
rounding (absolute 5.1e-7); artists use absolute 1e-9, relative zero.

Mutation controls replace pooled p95 bars with either batch estimator in both
panels, alter visible coverage and replace visible null with zero. The same
validators must reject each mutation, without changing notebook JSON variables.

This closes only the offline synthetic pooled-output regression for week06:34.
It is **not a wall-clock benchmark**, live API test, proxy-server integration test,
cost/hit-rate/savings acceptance, or evidence for week06:52. Usage and live costs
remain unknown. Coordinator review and shared-template updates are separate.
