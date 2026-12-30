# Smoke proxy thật bằng curl và SDK openai (30/12/2026)

Phạm vi: `uvicorn --factory proxy.app:create_app` trên 127.0.0.1:8765, model ép `local` (Ollama `qwen2.5:3b`), openai 2.54.0, fastapi 0.162.5.

| Kiểm | Kết quả |
|---|---|
| GET /health | 200 (`pipeline_configured=false` trước request đầu) |
| POST /v1/chat/completions bằng curl (12 x 8) | HTTP 200, "Đáp án: 96", có `x_router` |
| Cùng endpoint bằng SDK (17 + 25) | trả `content` và `x_router`, latency 7456 ms, đáp án 42 |
| GET /stats | 2 request, 100% local, cost 0, p50 9723 ms, p95 11763 ms |

Giới hạn: chỉ 2 request, chỉ tầng local ép tay; chưa kiểm `auto`/router, flash/pro, mode hint hay cache. Không phải benchmark. Ví dụ trong README dùng cổng 8000.
