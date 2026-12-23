# Proxy request options: limited OpenAI-shaped contract (offline)

`POST /v1/chat/completions` accepts only these **top-level** JSON fields:

| Field | Current behavior |
| --- | --- |
| `messages` | Required list of messages with string `role` and `content`; only the last user question is used, not conversation history. |
| `model` | `auto` (default), `local`, `flash`, or `pro`. |
| `mode` | `full` (default) or `hint`; proxy extension, passed with SDK `extra_body`. |
| `temperature`, `max_tokens` | Omitted or `null` only; non-null values return HTTP 400. Generation settings remain server-configured. |
| `stream` | Omitted or JSON `false` only; `true` returns HTTP 400. Non-booleans return HTTP 422. |

Any other top-level field is rejected with HTTP **422**, even when its value is
`null`, empty, or would be a default in OpenAI. This includes `n` (even `1`),
`top_p`, `tools`, `response_format`, and typos such as `temprature`. FastAPI's
validation response identifies each field in `detail[].loc`, e.g.
`["body", "n"]`, with `type: "extra_forbidden"`. Validation happens before
lazy pipeline/store initialization, routing, client creation, or cache access.
This change does not tighten the nested message schema.

Valid JSON example:

```json
{"model":"auto","messages":[{"role":"user","content":"Synthetic question 21"}],"mode":"full","stream":false,"temperature":null,"max_tokens":null}
```

With an already configured OpenAI SDK client, the corresponding call is
`client.chat.completions.create(model="auto", messages=messages, stream=False,
extra_body={"mode": "full"})`. Do not add `n=1` or structured-output/tool
options. SDK HTTP 422 errors are `openai.UnprocessableEntityError`, not a
successful single-choice completion. The error envelope remains FastAPI's
`detail` list, not the full OpenAI error envelope.

Reproduce the **offline** checks (no running server or model API needed):

```bash
.venv/bin/python -m pytest tests/test_proxy_unknown_options.py tests/test_proxy_generation_options.py tests/test_proxy_openai_compat.py tests/test_proxy_multiturn_sdk_offline.py
```

The new tests block sockets and HTTP network transports; SDK calls use
`httpx.ASGITransport` with synthetic input and an offline placeholder key.
They check both raw TestClient JSON and SDK serialization, rejection without
pipeline/router/client/store/cache effects, and recovery through a seeded cache.
These checks cover only week06 request-contract preparation (lines 32, 36),
not full OpenAI API compatibility, live inference, benchmark quality, deployed
latency, or full proxy acceptance. Model usage/cost and deployment behavior are
unverified (`unknown`) by this offline test.
