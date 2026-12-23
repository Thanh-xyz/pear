# Last-user contract (offline)

`POST /v1/chat/completions` selects the **last message whose role is `user`**,
then trims its string content. Later assistant/system messages are ignored.
No user message, or an empty/whitespace-only last user message, returns HTTP
400 before pipeline/model-client initialization or request telemetry. It never
falls back to an older non-empty user question.

Example rejected payload (HTTP 400, no pipeline call):

```json
{"messages":[{"role":"user","content":"Old question"},{"role":"user","content":"   "}]}
```

Example accepted payload (the fake pipeline receives `Final question`):

```json
{"messages":[{"role":"user","content":"Old question"},{"role":"user","content":"  Final question  "},{"role":"assistant","content":"Trailing message"},{"role":"system","content":"Trailing instruction"}]}
```

Run the ASGI/fake-pipeline examples without a server, API key or model call:

```bash
.venv/bin/python -m pytest tests/test_proxy_last_user_contract.py -q
```

Response schema, stream rejection, and hint trace filtering are unchanged.
This verifies the local HTTP selection contract, not SDK/live integration.
