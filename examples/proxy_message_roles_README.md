# Proxy message roles — offline contract (AP401)

`POST /v1/chat/completions` supports exactly the message roles `system`, `user`,
and `assistant`. Values are case-sensitive, must be strings and are not trimmed
or normalized. Missing roles, empty strings, unknown roles, non-string values,
and roles such as `developer`, `tool` or `function` return HTTP **422** before
pipeline dispatch. Tool/function conversations and their metadata remain
unsupported; this change does not add tool calls or forward system context.

Every message is validated, including messages after an older valid user turn.
An invalid role must never cause that older question to be answered again.
For a valid `system/user/assistant/user` conversation the last user message
remains authoritative: its stripped content alone is passed to the pipeline.
A blank last user message returns HTTP **400**, even if an older one is nonblank.
Valid trailing system/assistant messages do not change user selection.

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_proxy_app.py tests/test_proxy_last_user.py tests/test_proxy_message_contract.py tests/test_proxy_message_roles.py
```

These tests use in-process `TestClient` and pipeline spies; role tests also block
external network transports. No server or live SDK/model request is needed.
This is an **offline format-compatibility check of the week 6 POST item**, not
acceptance of full OpenAI API compatibility or evidence of live inference.
