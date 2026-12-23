# Tuần 4 (14/12 – 20/12): Router nâng cao (R4–R7)

> **Trạng thái:** IN_PROGRESS (trọn bộ mã nguồn offline R4–R7 DONE — `phobert.py`, `llm_router.py`, `cascade.py`, `threshold.py`) — đã triển khai và kiểm thử offline toàn bộ 4 router Tuần 4 (`src/routers/phobert.py`, `src/routers/llm_router.py` với 6/6 few-shot `train` và 0 rò rỉ held-out, `src/routers/cascade.py`, `src/routers/threshold.py`), đóng đủ 5 findings từ `qa_reviewer` độc lập (`338/338` targeted pytest PASS, 13/12/2026) và đã có benchmark chẩn đoán R6/R7 trên `train438` OOF; chưa có checkpoint PhoBERT Kaggle thật, chưa chạy R5 live và chưa chấm bảng tổng hợp R1–R7 chính thức trên `val` (chờ phủ nhãn `val`). [Report R4/R5+RunChains](../../2026-12-13/reports/160719-346238-label-chunks61-63-and-week4-5-run-chains-r4-r5-offline-prep.md) · [Report R6/R7](../../2026-12-13/reports/135650-895960-pr13-r6-r7-diagnostic-train438-and-chunk54-block.md). Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** hoàn thiện bảng so sánh tất cả router trên val; chọn ra 1–2 router tốt nhất đưa vào proxy.

**Code cần viết:**
```
notebooks/02_phobert_kaggle.ipynb   # R4 (chạy trên Kaggle)
src/routers/phobert.py              # load model đã train, predict trên CPU
src/routers/llm_router.py           # R5
src/routers/cascade.py              # R6
src/routers/threshold.py            # R7: chọn τ theo ngân sách
```

---

## Ngày 1–2 (T2–T3 14–15/12): R4 PhoBERT trên Kaggle

- [ ] Notebook Kaggle (bật GPU T4, Internet ON):
  - Model: `vinai/phobert-base-v2`. Đầu vào cần **tách từ** (PhoBERT yêu cầu word-segmented, dùng `py_vncorenlp` hoặc `underthesea.word_tokenize`). Max length 256.
  - Head: multi-label 3 output (P(local đúng), P(flash đúng), P(pro đúng)), loss BCE, `pos_weight` theo tỉ lệ lớp.
  - Train 3–5 epoch, lr 2e-5, batch 16, early stopping theo AUC trên val.
  - So sánh thêm: `xlm-roberta-base` (không cần tách từ) hoặc `bge-m3` fine-tune.
- [ ] Xuất model + tokenizer, tải về `models/phobert_router/`.
- [ ] `src/routers/phobert.py`: inference trên **CPU**, đo latency/câu. PhoBERT-base trên CPU khoảng 30–80ms; nếu quá chậm thì dùng ONNX hoặc quantize int8.
- [ ] Đánh giá bằng simulator, so với R2/R3.

## Ngày 3 (T4 16/12): R5 LLM-as-router

- [ ] Prompt cho Flash-Lite (hoặc Flash, thinking tắt): đưa đề bài vào, yêu cầu trả về JSON `{"difficulty": 1-5, "reason": "..."}`, kèm 6 ví dụ few-shot lấy từ train (2 dễ, 2 vừa, 2 khó).
  - 22/12 `AP026` (review `AP026-R1` PASS): parser JSON difficulty chặt hơn (từ chối key trùng/NaN, fallback Pro, telemetry); chưa tick: chưa có prompt+few-shot chạy thật.
- [x] Ánh xạ difficulty sang tầng (1–2 → local, 3 → Flash, 4–5 → Pro). Hoặc dùng difficulty làm score để quét ngưỡng. _(đóng offline 23/12/2026, review AP5001 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5001/`; không chứng nhận chạy thật/chất lượng model)_
- [ ] Chạy trên val (~500 lượt gọi, rẻ). Ghi lại **chi phí và latency của chính router**. Đây là điểm yếu cần phân tích: router tốn thêm 1 lượt gọi API.
- [ ] Thử thêm: cho chính model local tự chấm độ khó (0đ nhưng chậm).

## Ngày 4 (T5 17/12): R6 Cascade

- [ ] Cách A (self-consistency): local sinh k = 3 lời giải (temperature 0.7). Nếu ≥ 2/3 đáp án trùng nhau thì chấp nhận, ngược lại chuyển lên Flash. Ở Flash làm tương tự để quyết định có chuyển lên Pro không.
  - 22/12 `AP016` (review `AP024` PASS): hợp đồng k/min_votes + xác thực tham số + fallback pro, test offline; chưa tick: chưa chạy trên val/mẫu 200.
  ⚠ Cần gọi thêm model: local miễn phí nhưng chậm gấp k lần. Chạy trên **val** và tập **mẫu 200 câu** nếu thời gian không cho phép.
- [ ] Cách B (verify): model rẻ tự kiểm tra lời giải ("Lời giải trên có đúng không? Trả lời CÓ/KHÔNG"), rồi chuyển lên tầng trên nếu KHÔNG.
- [ ] Cách C (lai): router dự đoán (R3/R4) đưa thẳng câu khó lên Pro, câu còn lại mới đi cascade. Tránh lãng phí local cho câu chắc chắn khó.
- [ ] Ghi latency cộng dồn: cascade thường rẻ nhưng **latency cao** với câu bị chuyển nhiều tầng. Đây là trade-off cần nêu trong báo cáo.

## Ngày 5 (T6 18/12): R7 Ngưỡng & chọn router

- [x] Hàm chọn τ theo ràng buộc: (a) "tối đa accuracy với ngân sách ≤ X$/1000 câu"; (b) "chi phí nhỏ nhất với acc ≥ 95% B2". _(đóng offline 23/12/2026, review AP5001 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5001/`; không chứng nhận chạy thật/chất lượng model)_
- [ ] Hiệu chỉnh xác suất (calibration: Platt / isotonic) trên val. Vẽ reliability diagram.
- [ ] **Bảng tổng hợp trên val** (R1–R7): AUC, APGR, CPT50, CPT80, acc và cost ở τ tối ưu, latency router.
- [ ] Chọn **router chính** (dự kiến R3 hoặc R4, kèm cascade C) cho proxy.

## Ngày 6–7 (T7–CN 19–20/12): Củng cố

- [ ] Cập nhật Pareto v2 với tất cả router.
- [ ] Ghi chú phương pháp R4–R7 vào `docs/templates/notes/methods.md`.
- [ ] Chọn **tập câu khó** cho tuần 5: các câu trong val + test có nhãn 2 hoặc 3 (dự kiến 200–300 câu).
- [ ] docs/templates/progress.md.

---

## Bàn giao cuối tuần 4

| Bàn giao | Tiêu chí |
|---|---|
| PhoBERT router | AUC trên val, latency CPU |
| R5, R6, R7 | Có trong bảng tổng hợp |
| Bảng router đầy đủ trên val | 7 router + baseline |
| Router chính được chọn | Ghi lý do trong docs/templates/progress.md |

## Nếu bị trễ

Bỏ R5 (giữ R6 vì là RQ2). PhoBERT có thể thay bằng fine-tune nhanh `bge-m3` + head; nếu vẫn trễ thì để thành "hướng phát triển".

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.

## Ghi chú tiến độ autopilot (22/12/2026, worker xingchiapi `gpt-6.1-sol`)

> Toàn bộ là kết quả **offline/synthetic**, không gọi API thật và chưa có nhãn val/test mới. Chưa tick ô nào cần chạy thật. Chi tiết mỗi task: `data/processed/autopilot/20261222-sol2/artifacts/<AP>/` và `tasks/<AP>/result.json`.

| Task | Nội dung | Trạng thái | Ghi chú |
|---|---|---|---|
| AP016 | Self-consistency cascade: hợp đồng k/min_votes, xác thực tham số | done, review `AP024` PASS | ô Cách A vẫn mở: chưa chạy val/mẫu 200 |
| AP026 | Parser JSON difficulty của R5 | done, review PASS | ô Prompt Flash-Lite vẫn mở |
| AP033 | Notebook offline R4/judge/self-consistency | done (kiểm output thủ công chưa xong) | chưa tick |
| AP044 | Latency chưa biết giữ null trong cascade | done, review WARN | chỉ offline, chưa đo mạng/model |
| AP037 | Loader checkpoint PhoBERT Kaggle cho CPU | **blocked** (cổng phạm vi: bạn sửa `.opencode/` lúc chạy); kết quả worker WARN | 78 pass/6 skip vì thiếu torch; chưa xác minh state_dict thật, chưa đánh giá R4 |
| AP047 | Adapter hybrid direct-Pro | **blocked** (`cascade.py` đổi đồng thời, hash lệch) | chưa nghiệm thu |

### Bổ sung đợt 2 (22/12/2026, ghi lúc chạy)

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP045 | Notebook synthetic cho calibration và chọn ngưỡng có ràng buộc | done, review PASS |
| AP048 | Ràng buộc self-verify cascade với đề gốc và lời giải không rỗng | **blocked** (cổng/worker); worker PASS, chưa có phân xử độc lập |
| AP054 | Validator provenance cho sáu few-shot của router difficulty | done, review PASS |
| AP058 | Cộng chi phí router LLM theo từng request vào proxy | done, review PASS |
| AP064 | Ghép bảng router có kiểm cùng phạm vi đánh giá | đang running |
| AP065 | Ví dụ parity PhoBERT vào simulator bằng logits giả | done, review PASS |
| AP067 | Chẩn đoán phiếu và chuyển tầng của self-consistency | đang running |
| AP071 | Ví dụ so sánh backend PhoBERT CPU có nhãn synthetic rõ ràng | chờ chạy |

> Offline/synthetic, chưa tick ô cần chạy thật. Task `blocked` chờ phân xử độc lập `AP091`–`AP093`; `AP092` kết luận `AP039` BLOCKED (sửa `proxy/pipeline.py` ngoài write_scope queue), `AP040`/`AP042` WARN.

**Phân xử độc lập 22/12 (`AP091`):** `AP037` WARN — 78 pass/6 skip vì thiếu torch, chưa xác minh state_dict thật; chưa xác định ai sửa `.opencode/opencode.json`/`scripts/setup_opencode_keys.py`. `AP048` WARN (108 pass, `AP093`); telemetry `tests/test_cascade_telemetry.py` do `AP048` sửa. `AP047` vẫn chưa có phân xử.

<!-- AUTOPILOT-STATUS:BEGIN -->
### Bảng trạng thái hợp nhất autopilot (cập nhật lúc ghi; thay thế các trạng thái cũ ở trên)

> Offline/synthetic. Task `done` = qua cổng; review độc lập ghi trong ngoặc. Chưa tick ô cần chạy thật.

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP010 | Audit hiệu chỉnh xác suất với nhãn cascade bị khuyết | done, gate PASS (worker WARN, không cần review) |
| AP016 | Sửa hợp đồng số phiếu của self-consistency cascade | blocked, chưa có phân xử độc lập (worker PASS) |
| AP026 | Làm nghiêm JSON difficulty của R5 trước khi quyết định tầng | done, review PASS (AP026-R1) |
| AP033 | Notebook offline quan sát R4, router judge và self-consistency | done, review WARN (AP033-R1) |
| AP037 | Nối định dạng checkpoint Kaggle PhoBERT với inference CPU | WARN (AP091: chưa xác minh state_dict thật, thiếu torch) |
| AP044 | Giữ latency chưa biết là null trong cascade thực thi | done, review WARN (AP044-R1) |
| AP045 | Notebook synthetic cho calibration và chọn ngưỡng có ràng buộc | done, review PASS (AP045-R2) |
| AP047 | Adapter hybrid đưa câu khó thẳng Pro với client giả | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP048 | Ràng buộc self-verify cascade với đề gốc và lời giải không rỗng | WARN (AP093) |
| AP054 | Validator provenance cho sáu few-shot của router difficulty | done, review PASS (AP054-R1) |
| AP058 | Cộng chi phí router LLM theo từng request vào proxy | done, review PASS (AP058-R1) |
| AP064 | Ghép bảng router có kiểm cùng phạm vi đánh giá | done, review PASS (AP064-R2) |
| AP065 | Ví dụ parity PhoBERT vào simulator bằng logits giả | done, review PASS (AP065-R1) |
| AP067 | Chẩn đoán phiếu và chuyển tầng của self-consistency | done, review PASS (AP067-R1) |
| AP071 | Ví dụ so sánh backend PhoBERT CPU có nhãn synthetic rõ ràng | done, review PASS (AP071-R1) |
| AP096 | Chẩn đoán LLM-router theo difficulty, fallback và nguồn | done, review PASS (AP096-R1) |
| AP101 | Ví dụ so overhead router local và flash bằng client giả | done, review PASS (AP101-R1) |
| AP102 | Ví dụ ngân sách self-consistency qua nhiều cấu hình phiếu | done, review PASS (AP102-R1) |
| AP106 | Ví dụ tiền xử lý PhoBERT bảo toàn công thức và thứ tự batch | done, review PASS (AP106-R1) |
| AP108 | Replay ngưỡng difficulty từ một lần chấm router giả | done, review PASS (AP108-R1) |
| AP115 | So sánh ghép cặp self-consistency và self-verify offline | done, review PASS (AP115-R1) |
| AP121 | Chặn tổng telemetry tràn số trong chẩn đoán self-consistency | done, review PASS (AP121-R1) |
| AP123 | Notebook đối chiếu router cùng scope và độ phủ telemetry | done, review WARN (AP123-R1) |
| AP127 | Đối chiếu đồng thuận cascade với correctness quan sát độc lập | done, review PASS (AP127-R1) |
| AP130 | Notebook chẩn đoán lỗi và độ phủ telemetry riêng của LLM-router | done, review WARN (AP130-R1) |
| AP131 | Regression PhoBERT bất biến thứ tự lô và phục hồi sau lỗi inference | done, review PASS (AP131-R1) |
| AP132 | Chặn tràn telemetry khi tổng hợp overhead của LLM-router | done, review PASS (AP132-R1) |
| AP138 | Notebook đối chiếu consensus với correctness độc lập | blocked, chưa có phân xử độc lập (worker PASS) |
| AP143 | Regression kế toán router LLM khi request xen kẽ | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP146 | Chặn tràn tổng telemetry của hybrid cascade | done, review PASS (AP146-R1) |
| AP147 | Ví dụ ghép cặp hybrid direct-Pro với cascade thuần | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP152 | Notebook đối chiếu backend PhoBERT với latency synthetic | done, review PASS (AP152-R1) |
| AP156 | Calibration chấp nhận nhãn nullable pandas mà không đổi missing thành sai | blocked, chưa có phân xử độc lập (worker PASS) |
| AP157 | Notebook truy vết phiếu và chi phí cộng dồn self-consistency | blocked, chưa có phân xử độc lập (worker PASS) |
| AP159 | Làm nghiêm cấu trúc manifest checkpoint PhoBERT trước khi nạp backend | blocked, chưa có phân xử độc lập (worker PASS) |
| AP161 | Chặn tràn telemetry ở kết quả cascade thực thi | done, review PASS (AP161-R1) |
| AP163 | Notebook replay ngưỡng LLM-router không chấm lại difficulty | done, review PASS (AP163-R1) |
| AP169 | Notebook độ tin cậy xác suất theo nguồn và coverage nhãn | done, review PASS (AP169-R1) |
| AP174 | Loại mơ hồ đơn vị chi phí trong đầu vào chọn ngưỡng có ràng buộc | done, review PASS (AP174-R2) |
| AP175 | Regression tải lười PhoBERT CPU khi khởi tạo backend thất bại | done, review PASS (AP175-R1) |
| AP180 | Regression tokenizer PhoBERT tại biên backend bằng module giả | done, review PASS (AP180-R1) |
| AP183 | Negative control chống học từ eval khi hiệu chỉnh xác suất | blocked, chưa có phân xử độc lập (worker PASS) |
| AP186 | Minh họa độ nhạy thứ tự phiếu khi self-consistency hòa | blocked, chưa có phân xử độc lập (worker PASS) |
| AP188 | Harness độ nhạy thứ tự few-shot của LLM-router | done, review PASS (AP188-R1) |
| AP192 | Đo tác động của lỗi JSON router lên chuyển tầng bằng replay ghép cặp | done, review PASS (AP192-R1) |
| AP199 | Xác thực giá trị tensor tokenizer trước khi ép kiểu ONNX PhoBERT | done, review PASS (AP199-R1) |
| AP201 | Ablation số lượng few-shot của LLM-router bằng client giả | blocked, chưa có phân xử độc lập (worker PASS) |
| AP202 | Stress test self-consistency với phiếu sai tương quan | blocked, chưa có phân xử độc lập (worker PASS) |
| AP206 | Đo độ nhạy quyết định PhoBERT với nhiễu logits sát ngưỡng | done, review PASS (AP206-R1) |
| AP207 | Chẩn đoán self-verify cascade theo lỗi chấp nhận và từ chối | done, review PASS (AP207-R1) |
| AP213 | Đối chiếu router judge local và Flash bằng replay chung phạm vi | done, review PASS (AP213-R1) |
| AP218 | Kiểm nhiễm few-shot sang tập đánh giá bằng nội dung và nhóm bài | done, review PASS (AP218-R1) |
| AP219 | Chẩn đoán mất dữ kiện PhoBERT tại biên cắt token bằng backend giả | done, review PASS (AP219-R1) |
| AP224 | Xuất tập Pareto liên-router với nhân chứng dominance và scope rõ ràng | done, review PASS (AP224-R1) |
| AP226 | Regression attention mask PhoBERT với padding mang token khác không | done, review PASS (AP226-R1) |
| AP229 | Tách cold-start và steady-state khi đo latency PhoBERT bằng đồng hồ giả | done, review PASS (AP229-R1) |
| AP233 | Replay độ ổn định tự chấm difficulty khi cùng prompt được lặp lại | done, review PASS (AP233-R1) |
| AP234 | Replay độ nhạy LLM-router với cách diễn đạt tương đương của câu hỏi | done, review PASS (AP234-R1) |
| AP235 | Chẩn đoán va chạm đáp án sau chuẩn hóa phiếu self-consistency | done, review PASS (AP235-R1) |
| AP240 | Đối chiếu bất đồng correctness giữa router bằng từng ID | done, review PASS (AP240-R1) |
| AP244 | Phân biệt throughput theo batch với latency mỗi câu của PhoBERT | done, review PASS (AP244-R1) |
| AP245 | Đường risk–coverage cho chính sách chấp nhận đồng thuận cascade | done, review WARN (AP245-R1) |
| AP247 | Notebook Pareto có nhân chứng dominance và điểm thiếu metric | done, review WARN (AP247-R1) |
| AP253 | Đối chứng temperature PhoBERT với ngưỡng quy đổi giải tích | done, review PASS (AP253-R1) |
| AP255 | Notebook risk–coverage cascade phân biệt đồng thuận với correctness | blocked, chưa có phân xử độc lập (worker WARN) |
| AP256 | Notebook self-verify với ma trận chấp nhận và từ chối sai | blocked, chưa có phân xử độc lập (worker PASS) |
| AP260 | Notebook rà nhiễm few-shot bằng nội dung và nhóm bài | blocked, chưa có phân xử độc lập (worker PASS) |
| AP261 | Notebook quan sát mất dữ kiện PhoBERT do cắt token | blocked, chưa có phân xử độc lập (worker PASS) |
| AP262 | Notebook độ ổn định router judge khi lặp cùng prompt | blocked, chưa có phân xử độc lập (worker PASS) |
| AP263 | Notebook rà va chạm chuẩn hóa phiếu self-consistency | blocked, chưa có phân xử độc lập (worker PASS) |
| AP267 | Notebook độ nhạy quyết định PhoBERT sát ngưỡng từ logits synthetic | done, review PASS (AP267-R1) |
| AP268 | Notebook so độ ổn định LLM-router giữa câu gốc và paraphrase | done, review WARN (AP268-R1) |
| AP272 | Notebook phân biệt cold-start, latency mỗi câu và throughput PhoBERT | done, review PASS (AP272-R1) |
| AP273 | Notebook đối chiếu local và Flash làm router trên cùng ID synthetic | done, review PASS (AP273-R1) |
| AP280 | Notebook đối chứng thứ tự sáu few-shot của router difficulty | blocked, chưa có phân xử độc lập (worker PASS) |
| AP281 | Notebook truy nguyên fallback do định dạng JSON của router | blocked, chưa có phân xử độc lập (worker PASS) |
<!-- AUTOPILOT-STATUS:END -->
