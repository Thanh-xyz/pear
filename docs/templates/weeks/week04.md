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

- [ ] Notebook Kaggle (bật GPU T4, Internet ON): _(Ghi chú 27/12: đã chạy thật Version 5, val AUC trung bình 0,6518, local 0,7053/flash 0,6577/pro 0,5923 — pro chỉ 23 mẫu hợp lệ; chưa tick vì thiếu so sánh model thứ hai; chi tiết `docs/templates/progress.md`.)_
  - Model: `vinai/phobert-base-v2`. Đầu vào cần **tách từ** (PhoBERT yêu cầu word-segmented, dùng `py_vncorenlp` hoặc `underthesea.word_tokenize`). Max length 256.
  - Head: multi-label 3 output (P(local đúng), P(flash đúng), P(pro đúng)), loss BCE, `pos_weight` theo tỉ lệ lớp.
  - Train 3–5 epoch, lr 2e-5, batch 16, early stopping theo AUC trên val.
  - So sánh thêm: `xlm-roberta-base` (không cần tách từ) hoặc `bge-m3` fine-tune.
- [ ] Xuất model + tokenizer, tải về `models/phobert_router/`. _(27/12: mới có 1/5 fold — `phobert_router_fold0.pt` (sha `8cf4a1a4…`) + tokenizer/config ở `models/phobert-base-v2-hf/`, thư mục nạp được `models/phobert_router_dir/` (manifest + backbone cấu hình rỗng, trọng số từ state_dict); 4 checkpoint còn lại và so sánh model thứ hai chưa tải → chưa tick.)_
- [x] `src/routers/phobert.py`: inference trên **CPU**, đo latency/câu. PhoBERT-base trên CPU khoảng 30–80ms; nếu quá chậm thì dùng ONNX hoặc quantize int8. _(27/12/2026: đo qua `PhoBERTRouter.benchmark_latency_ms` (src/routers/phobert.py), CPU máy local 16 lõi dùng 2 luồng, 100 câu val, batch 1, `word_segment=False` như lúc huấn luyện, checkpoint fold0: **fp32 p50 118,3 / p95 212,9 ms (quá chậm so với mốc 30–80 ms)**; **int8 `pytorch_int8` p50 37,1 / p95 86,3 ms (đạt)**. Kaggle CPU 4 lõi có tokenizer toàn val: fp32 p50 125,6, int8 75,3 ms; AUC local int8 0,687 so với fp32 0,709. Quyết định dùng backend int8. `report/results/phobert-latency-router-20261227/latency_router_cpu.json`, `report/results/phobert-int8-val-20261227/`. Giới hạn: một checkpoint, một lần đo, 100 câu.)_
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
- [x] Hiệu chỉnh xác suất (calibration: Platt / isotonic) trên val. Vẽ reliability diagram. _(Xong 26/12/2026, trên 475 val có nhãn cascade (loại 18 ID chưa gán), cross-fit 5 fold theo nhóm; AP9404 PASS + review độc lập PASS, 11 test; artifact `data/processed/audits/2026-12-26/val-local-calibration/`: raw Brier 0,23781 / ECE 0,05929 / AUC 0,63463; Platt 0,23565 / 0,04032 / 0,63233; isotonic 0,23238 / 0,06965 / 0,62557. Platt giảm ECE; isotonic giảm Brier nhưng tăng ECE; AUC không đổi đáng kể. Chưa chọn calibrator cho policy; không đánh giá test)_
- [ ] **Bảng tổng hợp trên val** (R1–R7): AUC, APGR, CPT50, CPT80, acc và cost ở τ tối ưu, latency router. _(Ghi chú 27/12: AP12009 gate PASS/review WARN — `report/results/router-summary-val-20261227/summary.csv`: R1–R3 n=475 (AUC R1_tree 0,638; R2 binary 0,627; R2 multiclass 0,620; R3 embed 0,635; cận accuracy + độ phủ + latency router), R4 PhoBERT AUC theo tầng + latency Kaggle, R5–R7 CHƯA CHẠY; thiếu APGR/CPT50/CPT80/accuracy tại τ tối ưu/cost → chưa tick.)_
- [ ] Chọn **router chính** (dự kiến R3 hoặc R4, kèm cascade C) cho proxy.

## Ngày 6–7 (T7–CN 19–20/12): Củng cố

- [ ] Cập nhật Pareto v2 với tất cả router.
- [x] Ghi chú phương pháp R4–R7 vào `docs/templates/notes/methods.md`. _(27/12: AP12002 viết nháp, chuyển vào `docs/templates/notes/methods.md` mục "R4–R7"; review WARN: R5–R7 chưa có kết quả thực, chỉ mô tả cơ chế/giới hạn.)_
- [ ] Chọn **tập câu khó** cho tuần 5: các câu trong val + test có nhãn 2 hoặc 3 (dự kiến 200–300 câu). _(Ghi chú 27/12: AP12003 — trên **val** chỉ có **23** câu nhãn 2/3 (nhãn 2: 13, nhãn 3: 10; vigsm8k 15, vimathqa 5, math_vi 2, vnhsge 1), `report/results/hard-set-val-20261227/`; thiếu xa so với 200–300 dự kiến; chưa tick. Đề xuất: mở rộng định nghĩa khó = val có nhãn ≥1 (local sai, ~260 câu) cho chain rẻ, giữ 23 câu nhãn 2/3 là tập con "khó nhất"; test để dành tuần 6.)_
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
| AP286 | Notebook ablation số lượng few-shot với ledger prompt đã khóa | blocked, chưa có phân xử độc lập (worker PASS) |
| AP287 | Notebook đối chứng phiếu sai tương quan khi độ đúng biên bằng nhau | blocked, chưa có phân xử độc lập (worker PASS) |
| AP291 | Notebook đối soát hybrid direct-Pro và cascade thuần theo ledger | blocked, chưa có phân xử độc lập (worker PASS) |
| AP292 | Notebook phân biệt temperature, ngưỡng và fallback PhoBERT | done, review WARN (AP292-R1) |
| AP294 | Kiểm độ nhạy reliability diagram theo số bin mà không đổi dự đoán | done, review PASS (AP294-R1) |
| AP295 | Đối chứng dừng sớm self-consistency khi quyết định đã chắc chắn | done, review PASS (AP295-R1) |
| AP299 | Phân biệt AUC gộp và AUC trong từng nguồn bằng nhân chứng synthetic | done, review PASS (AP299-R1) |
| AP300 | Notebook phân biệt sai lệch calibration thật với hiệu ứng chia bin | done, review WARN (AP300-R1) |
| AP301 | Notebook kiểm chứng dừng sớm cascade bằng prefix quan sát được | blocked, chưa có phân xử độc lập (worker WARN) |
| AP312 | Đối chứng lỗi liên tầng khi marginal accuracy của từng tầng không đổi | done, review PASS (AP312-R1) |
| AP316 | Đối chứng isotonic tạo hòa điểm và làm đổi AUC dù ánh xạ đơn điệu | done, review PASS (AP316-R1) |
| AP319 | Kiểm nghiệm tối ưu ngưỡng có phụ thuộc độ phủ lưới quét | done, review PASS (AP319-R1) |
| AP322 | Đối chứng thiên lệch độ dài lời giải khi so ngân sách self-consistency | done, review PASS (AP322-R1) |
| AP326 | Đối chứng điểm hòa vốn của LLM-router sau overhead và fallback | done, review PASS (AP326-R1) |
| AP327 | Kiểm precision self-verify khi tỷ lệ lời giải sai triển khai thay đổi | done, review PASS (AP327-R1) |
| AP332 | Chặn prompt cascade không hợp lệ trước mọi lượt sinh | done, review PASS (AP332-R1) |
| AP336 | Cô lập tải lười PhoBERT khi nhiều request đầu tiên chạy đồng thời | blocked, chưa có phân xử độc lập (worker PASS) |
| AP338 | Notebook đối chiếu ngân sách số lượt với ngân sách token self-consistency | blocked, chưa có phân xử độc lập (worker PASS) |
| AP343 | Đối chứng self-consistency khi phiếu không trích được đáp án bị loại có chọn lọc | blocked, chưa có phân xử độc lập (worker PASS) |
| AP348 | Đối chứng optimism khi báo calibration trên chính các nhóm dùng để fit | blocked, chưa có phân xử độc lập (worker PASS) |
| AP351 | Từ chối tensor checkpoint PhoBERT không hữu hạn trước inference | done, review PASS (AP351-R1) |
| AP356 | Chặn attention mask ONNX PhoBERT ngoài miền nhị phân trước inference | done, review PASS (AP356-R1) |
| AP360 | Chặn token ID âm trước khi gọi ONNX PhoBERT | blocked, chưa có phân xử độc lập (worker PASS) |
| AP361 | Notebook phân biệt calibration in-sample, OOF và confirmation | blocked, chưa có phân xử độc lập (worker WARN) |
| AP366 | Khóa snapshot few-shot và xác thực prompt LLM-router trước dispatch | blocked, chưa có phân xử độc lập (worker PASS) |
| AP368 | Tôn trọng dtype khai báo của input ONNX PhoBERT | blocked, chưa có phân xử độc lập (worker WARN) |
| AP372 | Xác thực container metadata của generator cascade tại biên | done, review PASS (AP372-R1) |
| AP374 | Notebook truy nguyên phiếu thiếu không ngẫu nhiên trong self-consistency | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP375 | Notebook precision self-verify dưới dịch chuyển tỷ lệ lời giải sai | done, review PASS (AP375-R1) |
| AP377 | Chuẩn hóa telemetry router judge với số nguyên vượt miền float mà không làm mất  | blocked, chưa có phân xử độc lập (worker WARN) |
| AP379 | Notebook chỉ ra thiên lệch overhead router khi chi phí thiếu tập trung ở fallbac | done, review WARN (AP379-R1) |
| AP380 | Chặn logits PhoBERT mất tính hữu hạn khi đổi sang float64 | done, review PASS (AP380-R1) |
| AP384 | Notebook truy nguyên cascade khi độ đúng biên bằng nhau nhưng lỗi liên tầng khác | blocked, chưa có phân xử độc lập (worker PASS) |
| AP387 | Notebook truy nguyên hòa điểm isotonic và thay đổi AUC | done, review PASS (AP387-R1) |
| AP388 | Notebook nhân chứng lưới ngưỡng bỏ sót chính sách khả thi | blocked, chưa có phân xử độc lập (worker WARN) |
| AP394 | Notebook điểm hòa vốn LLM-router có overhead và fallback | done, review WARN (AP394-R1) |
| AP397 | Từ chối tên input ONNX PhoBERT trùng hoặc không hợp lệ trước inference | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP403 | Chặn tensor tokenizer ONNX vượt max_length trước inference PhoBERT | done, review PASS (AP403-R1) |
| AP407 | Xác thực đầu ra segmenter PhoBERT trước khi đưa vào tokenizer | blocked, chưa có phân xử độc lập (worker PASS) |
| AP412 | Notebook kiểm padding PhoBERT bằng tokenizer và session ONNX giả | blocked, chưa có phân xử độc lập (worker PASS) |
| AP413 | Bảo toàn chi phí chưa biết từ metadata usage của cascade | blocked, chưa có phân xử độc lập (worker PASS) |
| AP416 | Notebook negative control chống dùng nhãn evaluation khi calibration | blocked, chưa có phân xử độc lập (worker PASS) |
| AP417 | Xác thực tensor tokenizer PyTorch PhoBERT trước khi gọi model | done, review PASS (AP417-R1) |
| AP418 | Giữ verdict self-verify chưa biết khi verifier trả nội dung phi văn bản | blocked, chưa có phân xử độc lập (worker None) |
| AP421 | Kiểm checkpoint PhoBERT sau khi nạp và chuyển dtype của tham số | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP424 | Chuẩn hóa lỗi số vượt miền biểu diễn ở bộ chọn ngưỡng offline | done, review PASS (AP424-R1) |
| AP429 | Chuẩn hóa temperature PhoBERT tại biên chuyển sang float64 | done, review PASS (AP429-R1) |
| AP433 | Từ chối temperature âm của self-consistency trước mọi lượt sinh | blocked, chưa có phân xử độc lập (worker PASS) |
| AP434 | Chặn metadata ONNX PhoBERT không khai báo input_ids trước tokenization | blocked, chưa có phân xử độc lập (worker WARN) |
| AP436 | Từ chối đầu ra ONNX PhoBERT nhiều tensor chưa có ánh xạ logits | blocked, chưa có phân xử độc lập (worker None) |
| AP438 | Notebook liệt kê đầy đủ ảnh hưởng thứ tự phiếu khi self-consistency hòa | done, review PASS (AP438-R1) |
| AP440 | Kiểm chiều tĩnh do ONNX khai báo trước inference PhoBERT | done, review PASS (AP440-R1) |
| AP445 | Không dùng nội dung response có metadata lỗi làm phiếu self-consistency | blocked, chưa có phân xử độc lập (worker PASS) |
| AP448 | Bảo toàn cờ usage chưa biết của LLM-router khi extra là Mapping | blocked, chưa có phân xử độc lập (worker PASS) |
| AP449 | Không chấp nhận lời giải self-verify từ lượt sinh hoặc kiểm tra có metadata lỗi | blocked, chưa có phân xử độc lập (worker None) |
| AP453 | Không công bố đáp án direct-Pro của hybrid khi metadata báo lỗi | blocked, chưa có phân xử độc lập (worker PASS) |
| AP459 | Không dùng difficulty từ response LLM-router có lỗi trong extra | done, review PASS (AP459-R1) |
| AP462 | Chuẩn hóa telemetry từng lượt cascade khi số nguyên vượt miền float | done, review PASS (AP462-R1) |
| AP465 | Xác thực cấu hình tách từ PhoBERT trước khi nạp backend | blocked, chưa có phân xử độc lập (worker PASS) |
| AP466 | Chuẩn hóa lỗi số vượt miền float tại hợp đồng Router dùng chung | blocked, chưa có phân xử độc lập (worker PASS) |
| AP471 | Xác thực logits PyTorch PhoBERT trước phép ép float32 | blocked, chưa có phân xử độc lập (worker WARN) |
| AP473 | Đồng bộ chẩn đoán self-consistency với phiếu lỗi và fallback Pro | blocked, chưa có phân xử độc lập (worker PASS) |
| AP476 | Notebook phân biệt ba xác suất correctness PhoBERT với softmax chọn tầng | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP477 | Preflight callable logits_fn PhoBERT trước tải backend hoặc tiền xử lý | done, review PASS (AP477-R1) |
| AP485 | Preflight client_factory của LLM-router thay vì biến lỗi cấu hình thành fallback | done, review PASS (AP485-R1) |
| AP486 | Xác thực generator của hai cascade trước khi thực thi | done, review PASS (AP486-R1) |
| AP492 | Preflight kiểu router_tier của LLM-router mà không ép truthiness | done, review PASS (AP492-R1) |
| AP497 | Preflight kiểu device PhoBERT trước so sánh và tải backend | blocked, chưa có phân xử độc lập (worker PASS) |
| AP498 | Chặn container phiếu sai tại helper majority_consensus | blocked, chưa có phân xử độc lập (worker PASS) |
| AP499 | Không cứu JSON difficulty nằm trong vỏ ngoặc nhọn hỏng | blocked, chưa có phân xử độc lập (worker PASS) |
| AP500 | Notebook PhoBERT phân biệt parity logits và parity quyết định routing | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP504 | Đối chứng độ bất định self-consistency khi nhiều phiếu cùng thuộc một câu | done, review PASS (AP504-R1) |
| AP508 | Đối chứng ranking AUC không xác định chính sách routing tại ngưỡng cố định | done, review WARN (AP508-R1) |
| AP513 | Chuẩn hóa marker error cấp cao của LLM-router không gọi truthiness tùy biến | done, review PASS (AP513-R1) |
| AP515 | Đối chứng calibration PhoBERT theo từng tầng thay vì gộp ba đầu ra | done, review PASS (AP515-R1) |
| AP516 | Đối chứng đồng thuận cascade giữa đáp án đúng phổ biến và nhiều đáp án sai phân  | done, review PASS (AP516-R1) |
| AP522 | Đối chứng chọn cấu hình self-consistency trên selection rồi xác nhận độc lập | done, review PASS (AP522-R1) |
| AP525 | Đối chứng sai số difficulty không đồng nghĩa sai quyết định routing | done, review PASS (AP525-R2) |
| AP526 | Đối chứng calibration từng tầng dưới quan sát local-first bị chọn lọc | done, review PASS (AP526-R1) |
| AP528 | Đối chứng thành phần mức khó của few-shot khi giữ nguyên số lượng ví dụ router | blocked, chưa có phân xử độc lập (worker PASS) |
| AP530 | Từ chối fold âm trong metadata checkpoint PhoBERT trước khi dựng encoder | blocked, chưa có phân xử độc lập (worker PASS) |
| AP531 | Từ chối provenance model_name rỗng trong checkpoint PhoBERT | blocked, chưa có phân xử độc lập (worker None) |
| AP532 | Đối chứng đồng thuận self-consistency do chuẩn hóa đáp án làm nhập nhầm phiếu | done, review PASS (AP532-R1) |
| AP533 | Đối chứng vai trò rationale few-shot khi giữ nguyên câu hỏi và difficulty | done, review PASS (AP533-R1) |
| AP538 | Ưu tiên đúng tầng rẻ khi utility của CostAwareRouter hòa | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP539 | Đối chứng ảnh hưởng pos_weight lên xác suất correctness PhoBERT | done, review WARN (AP539-R1) |
| AP540 | Negative control nhãn difficulty few-shot khi giữ nguyên histogram và đề | done, review PASS (AP540-R1) |
| AP543 | Không gọi truthiness của cờ usage trong telemetry LLM-router | done, review PASS (AP543-R1) |
| AP544 | Xác thực kiểu counter tại diagnostics self-consistency trước đối soát trace | done, review PASS (AP544-R1) |
| AP546 | Đối chứng AUC PhoBERT suy giảm do sigmoid bão hòa số học | done, review PASS (AP546-R1) |
| AP549 | Từ chối tensor phức trong checkpoint PhoBERT trước khi nạp trọng số | blocked, chưa có phân xử độc lập (worker WARN) |
| AP551 | Bảo toàn metadata Mapping falsey tại nhánh direct-Pro của hybrid | done, review PASS (AP551-R1) |
| AP553 | Không để self-verify chấp nhận đáp án hoặc verdict mang response error | blocked, chưa có phân xử độc lập (worker PASS) |
| AP557 | Kiểm kiểu final answer tại biên chẩn đoán self-consistency | done, review PASS (AP557-R1) |
| AP559 | Bảo toàn token nguyên cực lớn trong bảng chẩn đoán LLM-router | blocked, chưa có phân xử độc lập (worker PASS) |
| AP560 | Chặn cột trùng trước chuyển DataFrame thành bảng so sánh router | blocked, chưa có phân xử độc lập (worker PASS) |
| AP562 | Notebook giải thích score PhoBERT sau weighted BCE | done, review PASS (AP562-R1) |
| AP563 | Notebook negative control nhãn few-shot của LLM-router | done, review WARN (AP563-R1) |
| AP567 | Notebook phân biệt bất đồng difficulty với bất đồng tầng routing | blocked, chưa có phân xử độc lập (worker PASS) |
| AP568 | Notebook calibration từng tầng dưới mask quan sát cascade | blocked, chưa có phân xử độc lập (worker WARN) |
| AP569 | Notebook truy nguyên AUC PhoBERT khi sigmoid tạo hòa điểm số học | blocked, chưa có phân xử độc lập (worker PASS) |
| AP573 | Regression output notebook khóa selection và confirmation self-consistency | blocked, chưa có phân xử độc lập (worker WARN) |
| AP577 | Regression output notebook đồng thuận khi đáp án sai tập trung hoặc phân tán | blocked, chưa có phân xử độc lập (worker PASS) |
| AP578 | Regression notebook rationale few-shot bằng ledger bất biến của prompt | blocked, chưa có phân xử độc lập (worker PASS) |
| AP581 | Regression kernel sạch cho notebook đơn vị bootstrap self-consistency | blocked, chưa có phân xử độc lập (worker WARN) |
| AP586 | Regression bảng và hình notebook calibration riêng từng đầu PhoBERT | done, review PASS (AP586-R1) |
| AP587 | Regression bảng hiển thị AUC và chính sách ngưỡng trong notebook router | done, review WARN (AP587-R1) |
| AP590 | Regression bảng phiếu normalization collision thực được notebook hiển thị | done, review PASS (AP590-R2) |
| AP591 | Regression bảng và hình weighted BCE PhoBERT qua output kernel sạch | done, review WARN (AP591-R1) |
| AP599 | Regression bảng parity backend PhoBERT tách sai số số học và đổi tầng | blocked, chưa có phân xử độc lập (worker WARN) |
| AP600 | Regression bảng và hình ba score correctness PhoBERT độc lập | blocked, chưa có phân xử độc lập (worker WARN) |
| AP602 | Regression output PhoBERT temperature theo ngưỡng quy đổi thực hiển thị | done, review PASS (AP602-R1) |
| AP603 | Regression bảng paraphrase router giữ riêng mẫu số cặp và fallback | done, review PASS (AP603-R1) |
| AP607 | Regression bảng cắt token PhoBERT giữ đúng dữ kiện và tầng thực hiển thị | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP608 | Regression bảng thứ tự few-shot khớp thành viên và chuyển tầng được hiển thị | blocked, chưa có phân xử độc lập (worker PASS) |
| AP613 | Regression bảng PhoBERT cold-start và throughput từ output kernel sạch | done, review PASS (AP613-R1) |
| AP614 | Regression bảng repeatability judge giữ riêng đồng thuận hợp lệ và fallback | done, review PASS (AP614-R1) |
| AP618 | Regression bảng lưới threshold giữ nhân chứng policy và nghiệm không khả thi | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP619 | Regression bảng và hình PhoBERT sát ngưỡng từ các trial thực hiển thị | blocked, chưa có phân xử độc lập (worker WARN) |
| AP620 | Regression output self-verify giữ riêng prevalence sai và precision chấp nhận | done, review WARN (AP620-R1) |
| AP625 | Regression bảng phiếu hòa self-consistency theo đầy đủ thứ tự và trace | blocked, chưa có phân xử độc lập (worker WARN) |
| AP626 | Regression bảng padding PhoBERT từ feed thực tới delta theo ID được hiển thị | done, review PASS (AP626-R1) |
| AP628 | Regression bảng fallback JSON của LLM-router giữ riêng lỗi parse và thiếu overhe | done, review PASS (AP628-R1) |
| AP630 | Regression bảng cascade lỗi liên tầng giữ riêng marginal và conditional accuracy | done, review PASS (AP630-R1) |
| AP633 | Regression bảng calibration crossfit từ output kernel sạch | done, review PASS (AP633-R1) |
| AP634 | Regression output số lượng few-shot đối soát prompt và mẫu số telemetry | done, review WARN (AP634-R1) |
| AP641 | Regression output thành phần few-shot bằng prompt ledger và mẫu số cặp | blocked, chưa có phân xử độc lập (worker WARN) |
| AP645 | Regression output negative control nhãn few-shot đối soát histogram và prompt | blocked, chưa có phân xử độc lập (worker PASS) |
| AP654 | Regression bảng calibration dưới mask cascade thực hiển thị | blocked, chưa có phân xử độc lập (worker PASS) |
| AP655 | Regression bảng Styled HTML AUC PhoBERT khi sigmoid bão hòa | done, review PASS (AP655-R1) |
| AP657 | Regression HTML router phân biệt sai difficulty với đổi tầng | done, review PASS (AP657-R1) |
| AP658 | Regression HTML đối chiếu local và Flash judge giữ đúng fallback | done, review PASS (AP658-R1) |
| AP659 | Regression HTML phiếu thiếu self-consistency khóa mẫu số quan sát | done, review WARN (AP659-R1) |
| AP660 | Regression HTML ngân sách token self-consistency từ prefix thực | done, review PASS (AP660-R1) |
| AP665 | Regression HTML reliability bins giữ riêng bin rỗng và dự đoán bất biến | done, review PASS (AP665-R1) |
| AP666 | Regression HTML isotonic đối soát bốn cặp AUC và score hòa thực hiển thị | done, review PASS (AP666-R1) |
| AP667 | Regression HTML risk–coverage cascade tách chấp nhận và correctness quan sát | done, review PASS (AP667-R1) |
| AP671 | Regression HTML dừng sớm self-consistency đối soát chứng chỉ prefix và lời gọi t | done, review WARN (AP671-R1) |
| AP677 | Regression HTML self-consistency phân biệt cùng sai với cùng đáp án sai | done, review PASS (AP677-R1) |
| AP682 | Regression HTML few-shot overlap tách findings khỏi ID và provenance | blocked, chưa có phân xử độc lập (worker PASS) |
| AP686 | Regression HTML overhead router khi missing tập trung ở fallback | blocked, chưa có phân xử độc lập (worker WARN) |
| AP688 | Notebook truy nguyên tiền xử lý PhoBERT từ câu gốc đến batch inference giả | blocked, chưa có phân xử độc lập (worker WARN) |
| AP695 | Notebook phục hồi lazy loader PhoBERT bằng backend giả | blocked, chưa có phân xử độc lập (worker PASS) |
| AP699 | Notebook kiểm manifest PhoBERT bị từ chối trước khi nạp backend | done, review WARN (AP699-R1) |
| AP700 | Notebook đối soát sáu few-shot với byte snapshot train | done, review PASS (AP700-R1) |
| AP703 | Notebook đối soát chiều ONNX PhoBERT từ graph metadata tới batch bị từ chối | blocked, chưa có phân xử độc lập (worker PASS) |
| AP709 | Notebook truy nguyên tải PhoBERT đồng thời bằng lịch thread hữu hạn | done, review PASS (AP709-R1) |
| AP714 | Notebook đối soát dtype ONNX PhoBERT từ metadata đến feed thực | done, review PASS (AP714-R1) |
<!-- AUTOPILOT-STATUS:END -->
