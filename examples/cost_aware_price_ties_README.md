# AP538 — actual-price tie breaking

`CostAwareThresholdRouter` first restricts candidates to exact maximum utility
`P(correct) - lambda * normalized_cost`. Among those candidates it chooses the
minimum actual modeled tier cost, then the lowest tier index. No tolerance is
used: a slightly greater utility must beat a cheaper tier. Tier costs need not
increase in local/flash/pro order; equal and all-zero prices are supported.

Offline regression checks (synthetic scores only, no API or real labels):

```bash
.venv/bin/python -m pytest tests/test_cost_aware_price_ties.py tests/test_threshold_router.py -q
git diff --check
```

`tests/test_threshold_router.py` is the existing contract suite. The stale
`tests/test_threshold.py` command names a nonexistent file; do not create an
alias or weaken assertions to conceal that coordinator command error.
