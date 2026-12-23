# Proxy message contract (offline)

`POST /v1/chat/completions` supports only a subset of OpenAI messages:
each message contains `role` and string `content`, with no other fields.
The proxy does **not** support tool calling. Fields such as `tool_calls`,
`function_call`, `tool_call_id`, `name`, or custom fields are rejected, even
when their value is `null` or an empty list. They are never silently dropped.

For example, `{"messages":[{"role":"user","content":"2 + 2?"}]}` is
within the supported message contract. Adding `"tool_calls": []` to that
message yields HTTP 422 with location `["body", "messages", 0, "tool_calls"]`.
Validation covers every message, including historical and trailing turns,
before lazy pipeline/store/client initialization or `answer` invocation.

For valid messages the last user turn remains authoritative: only its trimmed
content is forwarded, not the full conversation. A missing or blank final user
turn still produces HTTP 400. This change does not add role restrictions or
alter `full`/`hint` mode and `auto`/`local`/`flash`/`pro` routing behavior.

Run the HTTP and OpenAI SDK checks without starting a server:

```bash
.venv/bin/python -m pytest tests/test_proxy_message_contract.py tests/test_proxy_app.py tests/test_proxy_unknown_options.py tests/test_proxy_openai_compat.py tests/test_proxy_multiturn_sdk_offline.py
```

The new tests use TestClient/ASGITransport, synthetic responses and a dummy SDK
key; socket connections and real HTTP transports are blocked. Existing SDK
examples with only role/content remain supported. This establishes only the
offline HTTP contract and in-process SDK evidence for week06 items 32/36;
it does not verify curl against a running server or any live provider.
