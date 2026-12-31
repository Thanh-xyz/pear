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

- [x] `proxy/pipeline.py`: hàm `answer(question, mode="full"|"hint", force_tier=None)`: _(30/12: router PhoBERT thật + cache + hint chạy thật; Pro dùng C2-mix; còn lỗi 502 ở một câu local; `docs/2026-12-30/reports/proxy-router-smoke.md`)_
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
- [x] Test bằng `curl` và bằng SDK `openai` (chỉ đổi base_url), ghi ví dụ vào README. _(30/12: chạy thật tầng local qua curl và SDK, ví dụ ở README; `docs/2026-12-30/reports/proxy-curl-sdk-smoke.md`; chưa kiểm auto/flash/pro)_
  - 22/12 `AP021` (WARN): app factory offline + README curl/SDK, 21 pass/8 skip do thiếu `openai`; chưa tick: chưa kiểm bằng SDK thật.

## Ngày 3 (T4 30/12): Demo Gradio

- [x] Ô nhập câu hỏi, chọn mode (full/hint), chọn "auto" hoặc ép tầng. _(30/12: chạy thật trên Chrome, `docs/2026-12-30/reports/gradio-demo-smoke.md`)_
- [x] Hiển thị: câu trả lời, **badge tầng được chọn**, cost, latency, trace chain (accordion). _(30/12: chạy thật trên Chrome, `docs/2026-12-30/reports/gradio-demo-smoke.md`)_
- [x] Tab "So sánh": cùng câu hỏi chạy auto và luôn Pro song song, để thấy chênh lệch cost/latency. _(30/12: chạy thật trên Chrome, `docs/2026-12-30/reports/gradio-demo-smoke.md`)_
- [x] Tab "Thống kê": lấy dữ liệu từ `/stats`. _(30/12: chạy thật trên Chrome, `docs/2026-12-30/reports/gradio-demo-smoke.md`)_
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
- [x] README: cài đặt, chạy proxy, chạy demo, tái tạo kết quả. _(31/12: AP15001b, gate PASS/review WARN, test inventory 38/38; lệnh chưa chạy lại từ clone sạch)_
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
| AP297 | Đo precision cache khi tỷ lệ paraphrase triển khai khác bộ kiểm | done, review PASS (AP297-R1) |
| AP309 | Notebook tách latency thành công khỏi thời gian chờ timeout | blocked, chưa có phân xử độc lập (worker PASS) |
| AP314 | Đối soát lợi ích cache sau khi tính overhead encoder và lookup | done, review PASS (AP314-R1) |
| AP317 | Đối soát cache stampede khi nhiều request trùng cùng miss | done, review PASS (AP317-R1) |
| AP329 | Minh họa CI suy biến khi benchmark chỉ có một nhóm độc lập | done, review PASS (AP329-R1) |
| AP330 | Đối soát p95 proxy khi gộp các batch kích thước lệch | done, review PASS (AP330-R1) |
| AP340 | Đối chứng CI ghép nhóm khi một nhóm chiếm phần lớn số dòng | done, review PASS (AP340-R1) |
| AP342 | Chặn tùy chọn OpenAI ngoài hợp đồng thay vì âm thầm bỏ qua | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP352 | Regression không cache phản hồi trực tiếp có lỗi nhưng còn text | done, review PASS (AP352-R1) |
| AP357 | Từ chối trường message OpenAI chưa hỗ trợ trước khi proxy dispatch | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP363 | Notebook đối soát capacity cache bằng reuse distance và lịch FIFO–LRU | done, review PASS (AP363-R1) |
| AP373 | Fault injection rollback SQLite khi ghi telemetry proxy thất bại | done, review PASS (AP373-R1) |
| AP376 | Chặn verdict cascade không phải bool tại pipeline trước khi chấp nhận lời giải | done, review PASS (AP376-R1) |
| AP381 | Giữ HTTP hint hoạt động khi metadata chứa số nguyên vượt miền float | done, review PASS (AP381-R1) |
| AP382 | Công bố mẫu số latency hợp lệ trong thống kê proxy | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP395 | Notebook bootstrap khi nhiều ID nhưng nhóm độc lập tập trung | done, review PASS (AP395-R1) |
| AP401 | Xác thực vai trò message HTTP trước khi tìm lượt user cuối | blocked, chưa có phân xử độc lập (worker PASS) |
| AP408 | Notebook đối soát cache stampede bằng lịch cold-miss có kiểm soát | blocked, chưa có phân xử độc lập (worker WARN) |
| AP415 | Notebook đối soát p50 p95 gộp từ dữ liệu request | blocked, chưa có phân xử độc lập (worker PASS) |
| AP431 | Giữ telemetry x_router hợp lệ JSON tại biên completion HTTP | done, review PASS (AP431-R1) |
| AP437 | Chuẩn hóa lỗi giải mã JSON HTTP tại client demo mà không lộ nội dung response | done, review PASS (AP437-R1) |
| AP452 | Preflight telemetry do router trả về trước khi proxy gọi tầng giải | blocked, chưa có phân xử độc lập (worker PASS) |
| AP454 | Xác thực tier mode và cached tại envelope client demo | blocked, chưa có phân xử độc lập (worker PASS) |
| AP460 | Chuẩn hóa token usage của client demo trước khi hiển thị | done, review PASS (AP460-R1) |
| AP464 | Không công bố lượt hint rỗng hoặc phi văn bản như thành công tại proxy | blocked, chưa có phân xử độc lập (worker PASS) |
| AP468 | Không hiển thị message sai vai trò như đáp án assistant trong demo | blocked, chưa có phân xử độc lập (worker PASS) |
| AP479 | Preflight kiểu mode và force_tier trước cache của ProxyPipeline | done, review PASS (AP479-R1) |
| AP480 | Giữ nested response error qua adapter proxy khi usage chưa biết | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP487 | Không ép truthiness trường cached tại envelope HTTP của proxy | done, review PASS (AP487-R1) |
| AP490 | Notebook ma trận lỗi HTTP proxy và ranh giới bảo mật nội dung | done, review PASS (AP490-R1) |
| AP502 | Xác thực timeout và transport của client demo trước mọi request | done, review PASS (AP502-R1) |
| AP507 | Đối soát lợi ích cache khi câu hỏi có chi phí giải rất khác nhau | done, review WARN (AP507-R1) |
| AP512 | Preflight kiểu mode và model đầu vào client demo trước transport | done, review PASS (AP512-R1) |
| AP521 | Preflight cấu hình constructor proxy trước tải router và tạo cache | done, review PASS (AP521-R1) |
| AP535 | Đối soát số lỗi gốc và số lượt bị ảnh hưởng khi cache phát lại đáp án sai | done, review PASS (AP535-R1) |
| AP545 | Preflight trường văn bản telemetry SQLite trước INSERT | done, review PASS (AP545-R1) |
| AP550 | Preflight base_url của client demo mà không tạo request | blocked, chưa có phân xử độc lập (worker PASS) |
| AP556 | Chặn cột DataFrame trùng trước khi bootstrap cache và benchmark | blocked, chưa có phân xử độc lập (worker PASS) |
| AP558 | Notebook giải thích CI cache khi nhiều replicate không có mẫu số | done, review WARN (AP558-R1) |
| AP566 | Notebook ma trận cache theo full/hint và ép tầng | done, review PASS (AP566-R1) |
| AP584 | Regression bảng ledger cache thay cho marker tiết kiệm hard-code | done, review PASS (AP584-R1) |
| AP596 | Regression bảng HTTP fault matrix khớp JSON detail thực hiển thị | done, review PASS (AP596-R1) |
| AP605 | Regression HTML precision cache dưới dịch chuyển prevalence | done, review PASS (AP605-R1) |
| AP610 | Regression bảng cache theo thứ tự đến khóa lineage và đối chứng không cache | blocked, chưa có phân xử độc lập (worker PASS) |
| AP624 | Regression bảng p50 p95 proxy từ request gộp thay vì trung bình batch | done, review PASS (AP624-R1) |
| AP637 | Regression output capacity cache từ từng sự kiện FIFO và LRU | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP642 | Regression output cache stampede từ barrier tới bảng request và cost | blocked, chưa có phân xử độc lập (worker PASS) |
| AP650 | Regression output CI benchmark khi số ID tăng nhưng vẫn chỉ ba nhóm | blocked, chưa có phân xử độc lập (worker PASS) |
| AP653 | Regression bảng cache namespace từ request tới HTML hiển thị | done, review PASS (AP653-R1) |
| AP656 | Regression bảng CI cache khi bootstrap thiếu mẫu số thực hiển thị | blocked, chưa có phân xử độc lập (worker PASS) |
| AP669 | Regression HTML bounds thiếu outcome khóa mẫu số scope và dấu delta | done, review PASS (AP669-R1) |
| AP685 | Regression HTML benchmark timeout giữ riêng latency censored và completion | blocked, chưa có phân xử độc lập (worker PASS) |
| AP689 | Notebook hội thoại nhiều lượt qua SDK OpenAI và proxy in-process | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP690 | Notebook đối soát trạng thái cold và warm cache giữa cấu hình benchmark | blocked, chưa có phân xử độc lập (worker PASS) |
| AP693 | Notebook rehearsal mười câu demo đối soát cache và dữ liệu công khai | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP697 | Notebook truy nguyên telemetry proxy qua các lần đóng mở SQLite | done, review PASS (AP697-R1) |
| AP705 | Notebook preflight OpenAI proxy chứng minh request bị bác trước mọi side effect | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP711 | Notebook đối soát rollback telemetry SQLite và lần ghi phục hồi | done, review WARN (AP711-R1) |
| AP713 | Notebook đối soát request proxy hoàn tất đảo thứ tự với stats | blocked, chưa có phân xử độc lập (worker WARN) |
| AP716 | Notebook diễn tập quyền sở hữu tài nguyên giữa hai app proxy | done, review PASS (AP716-R1) |
<!-- AUTOPILOT-STATUS:END -->
