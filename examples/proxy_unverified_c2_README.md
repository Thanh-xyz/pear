# AP142 — Verify acceptance at the proxy boundary

Offline reproduction:

```sh
.venv/bin/python -m pytest tests/test_proxy_unverified_c2.py
```

For Pro full-answer configurations C2/C2-mix, finishing the chain does not
authorize publishing its trial solution: `verify_passed` must be exactly true.
A false verdict after all retries becomes `verify_failed`; a missing/invalid
verdict becomes `verify_unknown`. Existing transport/step errors take precedence.
The answer is a safe explanatory message, and the failed request is never cached.
Only an accepted answer can warm the cache; C0/C1 retain their no-Verify contract.

The boundary annotates a real existing trace, without adding a billable step or
changing the public response schema. All actual calls, retries and unknown usage
remain in accounting. Full-mode diagnostic traces still contain internal model
text by the existing contract; they are not verified answers. Hint HTTP traces
remain metadata-only, including when Verify does not pass (hint uses C3-mix).
No live model, socket, key or collection job is used by these tests.
