# Tuần 6 (28/12 – 03/01): Proxy + Demo + Benchmark end-to-end trên test

> **Trạng thái:** IN_PROGRESS (trọn bộ khung offline prep DONE — `PROXY-01` + `DEMO-01` + `BENCHMARK-LIVE-01`) — đã triển khai và kiểm thử offline toàn bộ 5 module mã nguồn Tuần 6 (`proxy/store.py`, `proxy/pipeline.py`, `proxy/app.py`, `demo/app.py` với 10 câu mẫu, `eval/benchmark_live.py` với bootstrap CI 95% & 3 đồ thị `Agg`), đóng đủ 10 findings từ 2 lượt `qa_reviewer` độc lập (**214/214 targeted pytest PASS**, 13/12/2026); chưa cài `gradio` để chạy UI live, chưa chạy HTTP live bằng `curl`/SDK `openai`, chưa quay video demo và chưa chạy benchmark one-shot trên tập `test`. [Report Demo+Bench+Chunks 58–60](../../2026-12-13/reports/153524-962601-label-chunks58-60-and-week6-demo-benchmark-offline-prep.md) · [Report Proxy+Chunks 55–57](../../2026-12-13/reports/145900-474721-label-chunks55-57-and-week6-proxy-offline-prep.md). Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** đóng gói thành hệ thống chạy thật, độc lập với UI; chạy **một lần duy nhất** trên test set để lấy số liệu cuối.

**Cài thêm:** `pip install fastapi uvicorn gradio`

**Code cần viết:**
```
proxy/app.py          # FastAPI
proxy/pipeline.py     # cache -> router -> tier/chain -> log
proxy/store.py        # SQLite log
demo/app.py           # Gradio UI
eval/benchmark_live.py
```

---

## Ngày 1 (T2 28/12): Pipeline

- [ ] `proxy/pipeline.py`: hàm `answer(question, mode="full"|"hint", force_tier=None)`:
  1. Cache lookup
  2. Router chính (load từ `models/`), chọn tầng (τ lấy từ config)
  3. Tầng 0/1: gọi trực tiếp. Tầng 2: chain C2-mix (+ Tutor nếu mode=hint)
  4. (Tuỳ chọn) cascade: nếu tầng 0/1 không vượt qua kiểm tra thì chuyển lên
  5. Trả về `{answer, tier, route_reason, cost_usd, latency_ms, trace}`
- [ ] `proxy/store.py`: bảng SQLite `requests(ts, question_hash, tier, cached, tokens_in, tokens_out, cost, latency_ms, router_ms)`.

## Ngày 2 (T3 29/12): FastAPI

- [ ] `POST /v1/chat/completions`: tương thích định dạng OpenAI (lấy message user cuối cùng). `model` có thể là `"auto"` (router quyết) hoặc `"local"/"flash"/"pro"` (ép tầng). Trả thêm trường `x_router` (tier, cost, latency).
  → Hệ thống chung của nhóm chỉ cần đổi `base_url` là dùng được.
- [ ] `GET /stats`: tổng request, % theo tầng, tổng chi phí, p50/p95, hit rate cache, **tiết kiệm so với luôn Pro** (ước tính).
- [ ] `GET /health`.
- [ ] Test bằng `curl` và bằng SDK `openai` (chỉ đổi base_url), ghi ví dụ vào README.

## Ngày 3 (T4 30/12): Demo Gradio

- [ ] Ô nhập câu hỏi, chọn mode (full/hint), chọn "auto" hoặc ép tầng.
- [ ] Hiển thị: câu trả lời, **badge tầng được chọn**, cost, latency, trace chain (accordion).
- [ ] Tab "So sánh": cùng câu hỏi chạy auto và luôn Pro song song, để thấy chênh lệch cost/latency.
- [ ] Tab "Thống kê": lấy dữ liệu từ `/stats`.
- [ ] Chuẩn bị 10 câu demo (3 dễ, 4 vừa, 3 khó, trong đó 1 câu lặp lại để demo cache).

## Ngày 4–5 (T5–T6 31/12–01/01): Benchmark end-to-end (TEST SET, chạy một lần)

- [ ] `eval/benchmark_live.py`: gửi toàn bộ test set qua proxy **thật** (không mô phỏng), với các cấu hình:
  - Luôn Pro (C1) · Luôn Flash · Router chính · Router chính + chain · Router chính + chain + cache
  - (Nếu quota đủ) Cascade
- [ ] Đo: acc, tổng cost, p50/p95 latency (wall-clock thật, có router + mạng), % theo tầng.
- [ ] Bootstrap CI 95% cho acc và cost.
- [ ] So số liệu **mô phỏng** (tuần 3–4, trên test) với số liệu **thật**. Nếu lệch thì giải thích (độ ngẫu nhiên của API, latency mạng...).
- [ ] Đồ thị cuối: `pareto_final.png`, `latency_final.png`, `tier_distribution.png`.

## Ngày 6–7 (T7–CN 02–03/01): Hoàn thiện

- [ ] Quay **video demo** 3–5 phút (OBS / SimpleScreenRecorder).
- [ ] README: cài đặt, chạy proxy, chạy demo, tái tạo kết quả.
- [ ] (Tuỳ chọn) `Dockerfile` cho proxy.
- [ ] docs/templates/progress.md: bảng kết quả cuối, so với chỉ tiêu ở PLAN.md mục 1.

---

## Bàn giao cuối tuần 6

| Bàn giao | Tiêu chí |
|---|---|
| Proxy FastAPI | `/v1/chat/completions`, `/stats`, `/health` hoạt động |
| Demo Gradio | 10 câu demo chạy mượt |
| Kết quả test set | Bảng + CI + 3 đồ thị cuối |
| Video demo | 3–5 phút |

## Nếu bị trễ

Bỏ Dockerfile và tab "So sánh". Benchmark live chỉ chạy 3 cấu hình: luôn Pro, router chính, router + chain.

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.
