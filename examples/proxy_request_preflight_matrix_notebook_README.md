# AP705 — offline request preflight matrix

**Current execution status: BLOCKED.** The attempted clean-kernel Run All failed on
`ModuleNotFoundError: No module named 'openai'` before executing the matrix. Counts below
describe the implemented fixture/expected contract, **not verified observations**. No successful
saved outputs exist yet; the output regression intentionally requires them and must not be
reported passing. A coordinator must provide a kernel with the SDK installed, then rerun both
commands below and inspect the tables. No dependencies or production files were changed.

Run [the notebook](../notebooks/proxy_request_preflight_matrix_offline.ipynb) from a clean kernel:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/proxy_request_preflight_matrix_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_proxy_request_preflight_matrix_notebook.py tests/test_proxy_unknown_options.py tests/test_proxy_generation_options.py tests/test_proxy_stream_contract.py -q
```

This supplies **offline evidence only** for the open [week 6](../docs/templates/weeks/week06.md#ngày-2-t3-2912-fastapi)
POST /v1/chat/completions and SDK examples/check boxes, plus the day 6–7 reproduction guidance.
It does not replace curl/live verification or close the entire API milestone.

## What runs

16 option cases × 4 models (`auto/local/flash/pro`) × 2 modes (`full/hint`) × 2 transports
= **256 primary requests**: 176 rejected, 80 accepted. Each rejection is replayed on a fresh lazy app,
adding 176 requests, **432 requests total**. No server or socket is opened. Socket and normal HTTP
transport methods are denied during execution. Both paths use the real FastAPI app via
`httpx.ASGITransport`; accepted controls run the real `ProxyPipeline`, real math-safe `SemanticCache`
with fake encoder, and real in-memory SQLite `RequestStore`. Router/backend/client factory are fakes.
Pro uses the existing `C0` configuration, not a claim about production Pro chains.

The notebook contains this runnable SDK pattern (the full `send` function also preserves error bodies):

```python
async with httpx.AsyncClient(
    transport=httpx.ASGITransport(app=app), trust_env=False,
) as http:
    async with openai.AsyncOpenAI(
        api_key="offline-placeholder", organization="offline", project="offline",
        base_url="http://offline.invalid/v1", http_client=http, max_retries=0,
    ) as sdk:
        result = await sdk.chat.completions.create(
            model="auto", messages=[{"role": "user", "content": "Synthetic question 705"}],
            extra_body={"mode": "hint", "temperature": None, "max_tokens": None},
        )
```

`app` must be the injected fake-backend app built in the notebook, **not** the default live pipeline.
The placeholder is not a credential. The hostname never resolves: ASGI handles all traffic in-process.
SDK `extra_body` deliberately preserves misspellings and explicit null values for this matrix;
named SDK generation options are also covered by existing generation/unknown-options tests.

## Limited compatibility, not the entire OpenAI API

- Unknown keys (`n`, `top_p`, `tools`, `response_format`, typos and arbitrary keys) fail with **422**,
  including null unknown keys. Error locations are `body.<field>`, type `extra_forbidden`.
- Non-null `temperature`/`max_tokens` fail with **400**; the server uses its own generation settings.
  Omitted/null values are accepted; no claim that user generation settings are applied.
- `stream=true` fails **400**; stream omitted/false is supported. `stream=null` fails **422** with
  `body.stream` / `bool_type`. Handler 400 errors have a detail string, not a schema error location.
- Only this chat-completion subset is shown; no tools, streaming, images, embeddings, batch,
  or full conversation-state compatibility is implied. The app takes the latest user question.

Full JSON ledger records request, response, HTTP status, error location, pipeline/router/factory/backend,
encoder/cache get/cache put/store call counts and complete stats before/after. Rejected requests have
zero calls and unchanged stats, including lazy constructor counts. Accepted cases each insert one row,
call backend/factory/cache-put once, and route/cache-get only for auto. Synthetic backend cost is
**unknown/null**, not measured zero; no production latency or cost conclusion is drawn.

The 32-row grouped table covers 256 requests; the 16-row detailed table explicitly filters to
HTTP/auto/full. Units are calls and SQLite rows; these are tables, not charts (0 figures).
Regression re-executes from a clean kernel, reconciles tables with the full ledger, checks saved output,
and verifies fixture/source SHA-256, seed 705, SDK version and `not_reviewed` provenance.
Synthetic fixtures are not a reviewed dataset and do not establish live correctness.
