# Hội thoại nhiều lượt qua SDK — hoàn toàn offline

Từ thư mục gốc repo, dùng dependencies có sẵn (OpenAI SDK, httpx, FastAPI):

```bash
.venv/bin/python -m examples.proxy_multiturn_sdk_offline
.venv/bin/python -m pytest tests/test_proxy_multiturn_sdk_offline.py
```

Không chạy uvicorn, không mở port, không cần `.env` hoặc API key. Ví dụ dùng
`create_app(pipeline=PipelineSpy())`, `AsyncOpenAI` với credential giả tường minh,
`httpx.ASGITransport`, `trust_env=False` và retry bằng 0. Pipeline giả có ngân sách
hai lượt, không tạo client model, router thật, cache hay database.

SDK gửi system → user cũ → assistant → user mới → assistant cuối.
Proxy **chỉ truyền nội dung user cuối sau strip** cho `pipeline.answer`; system,
assistant và các lượt user trước không được truyền. Đây không phải conversational
memory: câu hỏi phụ thuộc lịch sử như “còn kết quả đó thì sao?” sẽ mất ngữ cảnh.
Ví dụ không tự ghép lịch sử và không thay đổi contract proxy.

`compare_transports(messages, model="auto", mode="full")` chạy cùng messages qua
SDK và HTTP trực tiếp trong cùng ASGI app, bỏ duy nhất `id`/`created` khi so sánh.
SDK nhận mode qua `extra_body`. Test bao phủ `full`/`hint` và `auto`/`local`/`flash`/
`pro`, kiểm answer, model, usage, x_router cùng lời gọi pipeline chính xác.
Hai lịch sử khác nhau nhưng cùng user cuối sau strip phải cho cùng kết quả.
Request không có user hợp lệ nhận 400 trước pipeline (SDK ném `BadRequestError`).

Output có nhãn SYNTHETIC, không phải lời giải hay benchmark. Token 11/7 là fixture,
không phải usage nhà cung cấp; cost và latency chưa đo là null. Test chặn socket,
transport mạng và thay môi trường bằng mapping rỗng; không đọc key thật.
Không nghiệm thu curl/server thật, chất lượng toán hoặc hành vi model live.
