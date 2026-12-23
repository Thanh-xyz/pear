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
- [x] `proxy/store.py`: bảng SQLite `requests(ts, question_hash, tier, cached, tokens_in, tokens_out, cost, latency_ms, router_ms)`.

## Ngày 2 (T3 29/12): FastAPI

- [x] `POST /v1/chat/completions`: tương thích định dạng OpenAI (lấy message user cuối cùng). `model` có thể là `"auto"` (router quyết) hoặc `"local"/"flash"/"pro"` (ép tầng). Trả thêm trường `x_router` (tier, cost, latency). _(đóng offline 23/12/2026, review AP5003 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5003/`; không chứng nhận chạy thật/chất lượng model)_
  → Hệ thống chung của nhóm chỉ cần đổi `base_url` là dùng được.
- [x] `GET /stats`: tổng request, % theo tầng, tổng chi phí, p50/p95, hit rate cache, **tiết kiệm so với luôn Pro** (ước tính). _(đóng offline 23/12/2026, review AP5003 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5003/`; không chứng nhận chạy thật/chất lượng model)_
- [x] `GET /health`. _(đóng offline 23/12/2026, review AP5003 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5003/`; không chứng nhận chạy thật/chất lượng model)_
- [ ] Test bằng `curl` và bằng SDK `openai` (chỉ đổi base_url), ghi ví dụ vào README.
  - 22/12 `AP021` (WARN): app factory offline + README curl/SDK, 21 pass/8 skip do thiếu `openai`; chưa tick: chưa kiểm bằng SDK thật.

## Ngày 3 (T4 30/12): Demo Gradio

- [ ] Ô nhập câu hỏi, chọn mode (full/hint), chọn "auto" hoặc ép tầng.
- [ ] Hiển thị: câu trả lời, **badge tầng được chọn**, cost, latency, trace chain (accordion).
- [ ] Tab "So sánh": cùng câu hỏi chạy auto và luôn Pro song song, để thấy chênh lệch cost/latency.
- [ ] Tab "Thống kê": lấy dữ liệu từ `/stats`.
- [x] Chuẩn bị 10 câu demo (3 dễ, 4 vừa, 3 khó, trong đó 1 câu lặp lại để demo cache). _(đóng offline 23/12/2026, review AP5003 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5003/`; không chứng nhận chạy thật/chất lượng model)_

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
- [x] (Tuỳ chọn) `Dockerfile` cho proxy. _(đóng offline 23/12/2026, review AP5003 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5003/`; không chứng nhận chạy thật/chất lượng model)_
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

## Ghi chú tiến độ autopilot (22/12/2026, worker xingchiapi `gpt-6.1-sol`)

> Toàn bộ là kết quả **offline/synthetic**, không gọi API thật và chưa có nhãn val/test mới. Chưa tick ô nào cần chạy thật. Chi tiết mỗi task: `data/processed/autopilot/20261222-sol2/artifacts/<AP>/` và `tasks/<AP>/result.json`.

| Task | Nội dung | Trạng thái | Ghi chú |
|---|---|---|---|
| AP029 | Test wiring ba tab Gradio (fake Gradio, không mở server) | done, review PASS | ô UI vẫn mở: chưa mở UI thật |
| AP032 | Telemetry SQLite/stats hợp lệ | done, review PASS | đã tick `proxy/store.py` |
| AP043 | Ẩn lời giải nội bộ khỏi trace HTTP ở hint | done, review PASS | chỉ offline |
| AP046 | Chặn telemetry không hữu hạn ở benchmark | done (đang review) | chưa kết luận |
| AP021 | App factory offline + README curl/SDK | done, review WARN | 8 skip do thiếu `openai`; ô SDK vẫn mở |
| AP041 | Ví dụ demo proxy+cache+chain in-process | **blocked**; worker hết ngân sách trước khi chạy lại test (4 fail do `asyncio.Runner` trên Python 3.10, đã sửa chưa kiểm) | **chưa đủ bằng chứng** |
| AP036 | Notebook hậu xử lý benchmark synthetic | **blocked** (cổng phạm vi); worker báo Run All sạch | chưa review độc lập |

### Bổ sung đợt 2 (22/12/2026, ghi lúc chạy)

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP049 | Từ chối streaming chưa hỗ trợ tại OpenAI-compatible proxy | done, review PASS |
| AP056 | Giới hạn trace hint tại client demo bằng allowlist | **blocked** (cổng/worker); worker PASS, chưa có phân xử độc lập |
| AP058 | Cộng chi phí router LLM theo từng request vào proxy | done, review PASS |
| AP060 | So sánh benchmark bằng bootstrap ghép cặp theo nhóm | done, review WARN |
| AP062 | Không trả lời lại câu cũ khi user message cuối rỗng | **blocked** (cổng/worker); worker PASS, chưa có phân xử độc lập |
| AP070 | Đối chiếu log mô phỏng và thực thi bằng fixture offline | đang running |

> Offline/synthetic, chưa tick ô cần chạy thật. Task `blocked` chờ phân xử độc lập `AP091`–`AP093`; `AP092` kết luận `AP039` BLOCKED (sửa `proxy/pipeline.py` ngoài write_scope queue), `AP040`/`AP042` WARN.

**Phân xử độc lập 22/12 (`AP091`/`AP093`):** `AP036` WARN (5 pass; hash notebook trong bằng chứng đã cũ), `AP056` WARN (105 pass), `AP041` chưa có phân xử.

<!-- AUTOPILOT-STATUS:BEGIN -->
### Bảng trạng thái hợp nhất autopilot (cập nhật lúc ghi; thay thế các trạng thái cũ ở trên)

> Offline/synthetic. Task `done` = qua cổng; review độc lập ghi trong ngoặc. Chưa tick ô cần chạy thật.

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP013 | Audit cô lập cache giữa mode và ép tầng của proxy | done, gate PASS (worker WARN, không cần review) |
| AP014 | Audit phân biệt cấu hình và resume của benchmark end-to-end | done, gate PASS (worker WARN, không cần review) |
| AP021 | Thêm ví dụ proxy và SDK OpenAI chạy hoàn toàn in-process | done, review WARN (AP021-R1) |
| AP029 | Kiểm wiring ba tab Gradio không mở server | done, review PASS (AP029-R1) |
| AP032 | Bảo vệ SQLite telemetry và stats trước số đo không hợp lệ | done, review PASS (AP032-R1) |
| AP036 | Notebook hậu xử lý benchmark bằng log synthetic | WARN (AP091) |
| AP041 | Ví dụ demo tích hợp proxy, cache và chain hoàn toàn in-process | blocked, chưa có phân xử độc lập (worker WARN) |
| AP043 | Ẩn lời giải nội bộ khỏi trace HTTP ở chế độ hint | done, review PASS (AP043-R1) |
| AP046 | Chặn telemetry không hữu hạn ở bước tổng hợp benchmark | done, review PASS (AP046-R1) |
| AP049 | Từ chối streaming chưa hỗ trợ tại OpenAI-compatible proxy | done, review PASS (AP049-R1) |
| AP056 | Giới hạn trace hint tại client demo bằng allowlist | WARN (AP093) |
| AP058 | Cộng chi phí router LLM theo từng request vào proxy | done, review PASS (AP058-R1) |
| AP060 | So sánh benchmark bằng bootstrap ghép cặp theo nhóm | done, review WARN (AP060-R1) |
| AP062 | Không trả lời lại câu cũ khi user message cuối rỗng | blocked, chưa có phân xử độc lập (worker PASS) |
| AP070 | Đối chiếu log mô phỏng và thực thi bằng fixture offline | done, review PASS (AP070-R1) |
| AP098 | Ví dụ ma trận cô lập cache theo mode và ép tầng | done, review PASS (AP098-R1) |
| AP105 | Đối soát thống kê proxy qua HTTP bằng SQLite giả lập | blocked, chưa có phân xử độc lập (worker PASS) |
| AP112 | Ví dụ hợp đồng lỗi HTTP của proxy bằng fault injection | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP118 | Replay đủ mười câu demo và kiểm hit cache ở câu lặp | done, review PASS (AP118-R1) |
| AP124 | Regression thống kê proxy sau khi đóng và mở lại SQLite | done, review PASS (AP124-R1) |
| AP134 | Làm nghiêm telemetry hiển thị và phép trừ Auto–Pro của demo | done, review WARN (AP134-R1) |
| AP140 | Ví dụ benchmark cache cold và warm cô lập giữa cấu hình | blocked, chưa có phân xử độc lập (worker PASS) |
| AP142 | Không cache lời giải C2 bị Verify bác bỏ | done, review PASS (AP142-R1) |
| AP150 | Regression vòng đời và cô lập hai instance proxy | done, review PASS (AP150-R1) |
| AP160 | Chuẩn hóa token usage tại biên response HTTP của proxy | blocked, chưa có phân xử độc lập (worker WARN) |
| AP168 | Làm nghiêm envelope phản hồi ở client demo trước khi hiển thị | done, review PASS (AP168-R2) |
| AP178 | Làm nghiêm dữ liệu thống kê trước khi render tab demo | done, review PASS (AP178-R1) |
| AP181 | Notebook đối soát mô phỏng và thực thi với missingness có chủ đích | done, review PASS (AP181-R1) |
| AP190 | Replay độ nhạy thứ tự request của cache trong pipeline | done, review PASS (AP190-R1) |
| AP194 | Đối soát thống kê proxy khi nhiều request hoàn tất lệch thứ tự | done, review WARN (AP194-R1) |
| AP204 | Từ chối rõ tham số sinh chưa hỗ trợ ở proxy thay vì bỏ qua | blocked, chưa có phân xử độc lập (worker WARN) |
| AP215 | Đo tác động tần suất lặp lên lợi ích và thiệt hại cache bằng replay | done, review PASS (AP215-R1) |
| AP221 | Tách latency thành công khỏi timeout trong báo cáo benchmark offline | blocked, chưa có phân xử độc lập (worker PASS) |
| AP231 | Cảnh báo so sánh Auto–Pro khi Auto dùng cache trong demo | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP239 | Kiểm đồng bộ nội dung demo full và hint qua SDK OpenAI in-process | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP241 | Ước lượng bất định cache theo nhóm câu hỏi gốc | done, review PASS (AP241-R1) |
| AP243 | Regression import sạch cho proxy và demo không cần backend nặng | done, review WARN (AP243-R1) |
| AP279 | Notebook ảnh hưởng thứ tự request tới cache và kết quả pipeline | blocked, chưa có phân xử độc lập (worker WARN) |
<!-- AUTOPILOT-STATUS:END -->
