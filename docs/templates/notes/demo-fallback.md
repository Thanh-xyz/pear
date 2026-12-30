# Demo 3–5 phút và phương án dự phòng — AP9003 / W8

## Phạm vi và điều kiện sử dụng

Kịch bản mục tiêu **4 phút 30 giây**, chưa phải bằng chứng đã chạy UI/live.
Chỉ dùng câu hỏi công khai trong `demo/app.py`, không mở nhãn/đáp án val/test,
không chạy benchmark hay thu nhãn. Các mốc thời gian dưới đây là phân bổ dự kiến,
không phải latency đo được. Video, ảnh và rehearsal còn `[PENDING_*]`.

Tài liệu được chuẩn bị offline bằng cách đọc mã. **Không chạy các lệnh bật
server, curl hoặc gửi câu hỏi trong nhiệm vụ AP9003.** Người trình bày chỉ chạy
phần live sau khi có hợp đồng cho phép inference (provider/model, phạm vi câu hỏi,
trần lượt/token/chi phí). Tab so sánh gửi hai yêu cầu song song, có thể vượt quota.

## 1. Checklist trước giờ demo

- [ ] Đứng tại gốc repo, dùng `.venv` đã chuẩn bị; không cài gói/tải model vào phút chót.
  Gradio là dependency tùy chọn, README chưa chứng nhận clean-clone UI.
- [ ] Xác nhận quyền gọi model, quota và cấu hình đã được người phụ trách chuẩn bị;
  không mở `.env`, in key hay chiếu terminal chứa credential.
- [ ] Kiểm tra offline các hợp đồng cụ thể dưới đây; đây là fixture/mock,
  không phải kiểm chất lượng model, không cần mạng hay nhãn heldout:

```bash
.venv/bin/python -m pytest -q tests/test_demo_app.py::test_vietnamese_demo_questions_and_cache_replay tests/test_demo_app.py::test_ask_default_request_and_first_choice_with_router_metadata tests/test_demo_app.py::test_compare_requests_both_models_in_parallel_for_the_same_hint tests/test_demo_app.py::test_stats_and_health_get_without_payload tests/test_proxy_app.py::test_default_health_and_empty_stats
git diff --check docs/templates/notes/demo-fallback.md
```

- [ ] Sau khi được phép diễn tập live, mở hai terminal riêng. Terminal A bật proxy:

```bash
.venv/bin/python -m uvicorn proxy.app:create_app --factory --host 127.0.0.1 --port 8000
```

- [ ] Terminal B kiểm HTTP loopback, **không gửi câu hỏi tới model**:

```bash
curl --fail http://127.0.0.1:8000/health
curl --fail http://127.0.0.1:8000/stats
```

  `/health` chỉ xác nhận app sống; không chứng minh key, quota, router hay model
  chạy được. `/stats` ban đầu có thể rỗng, chi phí/tỷ lệ chưa biết không phải bằng 0.

- [ ] Terminal B mở giao diện, rồi mở **URL local do Gradio in ra** trong trình duyệt
  (không giả định cổng cố định):

```bash
.venv/bin/python -m demo.app
```

- [ ] Kiểm ba tab, font tiếng Việt và ký hiệu `÷`, `×`, `√`, `²`; đóng tab chứa
  dữ liệu nhạy cảm. Lưu trạng thái diễn tập ở `[PENDING_REHEARSAL_RECORD]`.
- [ ] Chép video `[PENDING_VIDEO_PATH]` và ảnh `[PENDING_SCREENSHOT_DIR]` xuống máy
  trình bày; thử mở/phát bằng ứng dụng có sẵn khi ngắt mạng, kiểm tiếng và độ rõ.
  Không phụ thuộc link cloud. Người phụ trách: `[PENDING_DEMO_OWNER]`.

## 2. Kịch bản theo cảnh (tổng dự kiến 4:30)

| Thời gian | Thao tác | Lời dẫn / giới hạn cần nói |
|---|---|---|
| 0:00–0:30 | Cho thấy proxy đã bật, health OK; mở tab **Gia sư Toán**. | “Luồng giao diện → proxy → tầng giải; đây là minh họa tương tác, không phải benchmark.” Không mất thời gian cài đặt trên sân khấu. |
| 0:30–1:10 | Chọn mẫu **01 · Dễ**, `auto`, `full`, bấm **Hỏi gia sư**. | Đọc câu hỏi: “Tính giá trị của 48 ÷ 6 + 3 × 5.” Chỉ badge tầng và telemetry thực có; không hứa auto sẽ chọn Local. |
| 1:10–1:55 | Chọn mẫu **03 · Vừa**, `auto`, `hint`, bấm **Hỏi gia sư**. | “Giải phương trình √(2x + 3) = x trên tập số thực.” Nêu khác biệt: hint gợi hướng, full là lời giải. Mở **Các bước xử lý** để giới thiệu metadata; không coi trace là toàn bộ suy luận nội bộ. Nếu hint lộ lời giải, ghi nhận lỗi, không tuyên bố đã bảo đảm sư phạm. |
| 1:55–2:45 | Chọn mẫu **07 · Khó**, `auto`, `full`, bấm **Hỏi gia sư**. | “Tìm tất cả các số nguyên dương n sao cho n² + 2n + 12 chia hết cho n + 3.” Giới thiệu đầu ra và trace công khai nếu có; độ khó là nhãn câu demo, không phải gold routing. Không kết luận đúng/sai nếu chưa review. |
| 2:45–3:45 | Sang **So sánh (Auto vs Pro)**, chọn lại mẫu 03, chọn `full`, bấm **So sánh song song** một lần. | Hai cột Auto/Pro dùng cùng câu và chế độ. Chênh lệch là **Pro − Auto**, có thể âm/unknown. Nếu Auto cache hit, nói rõ đã gồm lợi ích cache, không phải so inference ngang điều kiện. |
| 3:45–4:15 | Sang **Thống kê**, bấm **Làm mới thống kê**. | Chỉ số tổng request, tỷ lệ tầng, cost, p50/p95, cache hit phụ thuộc lịch sử phiên; tiết kiệm luôn Pro là ước tính nếu có baseline. Thiếu dữ liệu thì giữ unknown, không đọc thành 0. |
| 4:15–4:30 | Kết luận hoặc chuyển slide. | “Đây là demo chức năng; chất lượng/chi phí tổng thể còn `[PENDING_EVALUATION_RESULT]`.” Không suy chất lượng toàn tập từ ba câu. |

**Lưu ý kiến trúc:** app mặc định dùng `ConstantRouter(2)` (Pro), không tự nạp
router học máy. Không hứa ba câu sẽ vào ba tầng, không hứa Auto rẻ hơn Pro.
Muốn thay router phải inject pipeline/artifact đã kiểm; không có cờ CLI chọn R1–R7.
SQLite mặc định ở bộ nhớ: restart proxy làm mất lịch sử và thay đổi thống kê.
Không restart giữa cảnh để “làm đẹp” số liệu.

Nếu dư thời gian, có thể chọn mẫu 10 (lặp mẫu 01), giữ `auto` và `full` để chỉ
cache hit **nếu thực sự xuất hiện**. Không đổi mode rồi kỳ vọng dùng lại cùng cache.
Đây là cảnh tùy chọn, không cần để đạt 3–5 phút.

## 3. Khi mất mạng, API lỗi hoặc UI không sẵn sàng

Quy tắc sân khấu: nếu có lỗi hoặc chờ quá **15 giây theo kế hoạch trình bày**,
ngừng bấm gửi lại, nói “Dịch vụ chưa sẵn sàng; chuyển bản ghi minh họa”. Đây là
ngưỡng chuyển cảnh thủ công, **không phải timeout cấu hình** (client mặc định 120 s).
Request đang chạy có thể vẫn hoàn tất/phát sinh chi phí; đổi tab không hủy request.
Không retry liên tục, không sửa key/cài dependency trước khán giả.

### A. Ưu tiên video quay sẵn, phát local

- Video `[PENDING_VIDEO_PATH]`, thời lượng mục tiêu 3–5 phút, ghi ngày/commit,
  cấu hình router/model, live hay synthetic tại `[PENDING_CAPTURE_METADATA]`.
- Quay đủ ba câu, full/hint, hai cột so sánh và thống kê theo thứ tự trên.
  Chỉ quay câu demo công khai; che credential, đường dẫn nhạy cảm và dữ liệu riêng.
- Nói rõ “bản ghi trước”, không giả kết quả video là request vừa chạy. Nếu bản ghi
  dùng transport giả phải gắn nhãn **SYNTHETIC / minh họa UI**, không phải model thật.
- Chưa có bằng chứng file video tồn tại/phát offline: `[PENDING_VIDEO_VERIFIED]`.

### B. Transport giả: có điểm inject, không có công tắc offline CLI

`demo/app.py` hỗ trợ `ProxyDemoClient(transport=...)`; callable nhận
`(method, path, payload)` và có thể được gọi đồng thời. `build_demo(client=...)`
nhận client đã inject; các unit test trong `tests/test_demo_app.py` minh họa mock
cho hỏi đáp, so sánh, health và stats mà không gọi HTTP.

**Không có `--mock`, `--offline` hoặc fallback tự động trong lệnh mở demo.**
Chạy `.venv/bin/python -m demo.app` vẫn tạo HTTP client thật. Không có launcher
UI synthetic sẵn được xác minh trong phạm vi đọc này; không bịa lệnh để chạy nó.
Nếu cần dự phòng tương tác, người phụ trách phải chuẩn bị riêng launcher inject
đã review, không sửa `demo/app.py` tại sân khấu: `[PENDING_STUB_LAUNCHER]`.

Điều kiện trước khi dùng launcher đó: chỉ trả fixture công khai gắn nhãn synthetic;
không fallback sang HTTP; hỗ trợ cả POST chat lẫn GET stats/health; phân biệt
full/hint; an toàn khi Auto/Pro gọi song song; cost/latency/token không đo giữ
null/unknown. Chưa đáp ứng thì dùng video/ảnh, **không xem mock test là UI offline**.

### C. Ảnh chụp màn hình khi video/UI đều không dùng được

Chuẩn bị bộ ảnh local `[PENDING_SCREENSHOT_DIR]` gồm: câu dễ/full và badge;
câu vừa/hint; câu khó/full; hai cột Auto/Pro; tab thống kê. Gắn thời điểm,
nguồn live/synthetic và cấu hình trong `[PENDING_CAPTURE_METADATA]`.
Mở lần lượt bằng trình xem ảnh có sẵn, thuyết minh cùng cảnh ở mục 2; không
ngụy tạo số liệu hoặc đọc con số fixture thành kết quả thực nghiệm.
Trạng thái kiểm offline của bộ ảnh: `[PENDING_SCREENSHOTS_VERIFIED]`.

Nếu cả video và ảnh chưa chuẩn bị, chỉ trình bày sơ đồ/luồng chức năng và nói rõ
**chưa có demo khả dụng**; không đánh dấu hoàn tất ô video/phương án dự phòng W8.

## 4. Căn cứ kiểm lệnh và bàn giao

- `README.md`, mục “Chạy proxy” / “Chạy demo Gradio”: hai entrypoint uvicorn/demo
  và curl health/stats ở trên; không đưa lệnh cài package vào checklist sát giờ.
- `proxy/app.py`: `create_app`, `app = create_app()`, GET `/health`, GET `/stats`,
  POST `/v1/chat/completions`; health/stats không gọi `get_pipeline()`.
- `demo/app.py`: `DEMO_QUESTIONS` (01/03/07/10), `ProxyDemoClient`,
  `compare_auto_vs_pro`, `build_demo` và nhánh `__main__` gọi `.launch()`.
- Lệnh pytest chỉ chọn năm hàm có thật trong `tests/test_demo_app.py` và
  `tests/test_proxy_app.py`; curl chỉ dành cho diễn tập có server, chưa chạy AP9003.
- Tiêu chí W8: tài liệu kịch bản không thay video, ảnh, rehearsal hay đánh giá thật.
  Coordinator cập nhật tracking sau khi kiểm bằng chứng, không tick hoàn thành media
  khi các trường `[PENDING_*]` chưa được điền bằng artifact đã xác minh.
