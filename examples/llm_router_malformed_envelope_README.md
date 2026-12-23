# AP499 — malformed outer envelope (offline)

The difficulty parser accepts one JSON rating, optional prose, and one valid
Markdown code fence. Balanced prose braces such as `\frac{a}{b}` remain valid.
An unmatched opening brace in the prose cannot hide a malformed wrapper around
an otherwise valid rating. Fence prefix and suffix are checked independently,
so `{broken ```json ... ``` }` is not interpreted as a valid rating.

Run the synthetic regression (fake client; network/default client forbidden):

```bash
.venv/bin/python -m pytest tests/test_llm_router_malformed_envelope.py tests/test_llm_router.py tests/test_llm_router_prompt_snapshot.py tests/test_llm_router_nested_error_contract.py
```

Malformed responses produce unknown difficulty and fallback Pro (tier 2), even
at threshold zero. They increment `parse_error`, not `client_error`, and retain
known usage, cost, and latency. Prompt, examples, and difficulty mapping are
unchanged. This is a parser regression, not a live-model or dataset evaluation.
