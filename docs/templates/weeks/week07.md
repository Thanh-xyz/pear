# Tuần 7 (04/01 – 10/01): Phân tích lỗi, Ablation, Viết báo cáo

> **Trạng thái:** IN_PROGRESS (offline prep + diagnostic notebooks DONE — 13/12/2026). Đã triển khai & kiểm thử offline [eval/error_analysis.py](../../../eval/error_analysis.py) (22 tests), [eval/ablation.py](../../../eval/ablation.py) (26 tests), cập nhật [methods.md](../notes/methods.md), dựng bản nháp 8 chương [report/draft.md](../../../report/draft.md), và chạy Clean Run All 0 lỗi 2 notebook [03_error_analysis.ipynb](../../../notebooks/03_error_analysis.ipynb) + [04_ablation.ipynb](../../../notebooks/04_ablation.ipynb) trên chẩn đoán `train532` (`0 val/test`, 6 PNG đã kiểm trực quan; **409/409 targeted pytest PASS** trên 18 suites). Xem [Report Chunks 70–72+NB03/04+HeldoutCLI](../../2026-12-13/reports/181610-118668-label-chunks70-72-notebooks03-04-train532-and-heldout-eval-cli.md). Các checkbox bên dưới vẫn giữ nguyên `[ ]` vì chưa có kết quả đánh giá tập `test`, review tay 30/20 câu thực tế và bản báo cáo đã điền số liệu held-out. Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** hiểu **vì sao** router đúng/sai; viết xong bản nháp báo cáo hoàn chỉnh.

**Code / tài liệu:** `notebooks/03_error_analysis.ipynb`, `notebooks/04_ablation.ipynb`, `report/` (LaTeX/Overleaf hoặc Word theo yêu cầu môn).

---

## Ngày 1 (T2 04/01): Phân tích lỗi router

- [x] Ma trận nhầm lẫn (tầng dự đoán × nhãn thật) trên test. _(27/12: AP10801 xuất, AP12013 review độc lập PASS 5/5 — R1_tree 465/465 quan sát (hàng 299 local + 165 flash + 1 pro), under 141 / over 52 khớp số ID và không trùng, 8/8 hash đầu vào và 4/4 hash output khớp, công thức under/over và xử lý nhãn 3 đúng code, nhãn khớp test-once (sha `281dc9ec…`); `data/processed/audits/2026-12-26/heldout/test-analysis/`. Chỉ xác nhận tính toàn vẹn/phép tính, không chứng nhận chất lượng model; mô tả 30 under + 20 over đã đọc tay ở dòng 18–19.)_
- [ ] Hai loại lỗi, **chi phí khác nhau**:
  - **Under-route** (câu khó gửi xuống tầng rẻ): làm **mất chất lượng**
  - **Over-route** (câu dễ gửi lên Pro): làm **mất tiền**
  → Tính tỉ lệ từng loại theo nguồn.
- [x] Xem tay 30 câu under-route: có điểm chung không (câu ngắn nhưng khó? đánh đố? cần tính toán nhiều bước?). _(Ghi chú 27/12: AP11201 đọc 30 câu under-route của R1_tree trên test (mẫu tất định theo sha256 id, 30/141): nhiều lỗi tính/đổi đơn vị, bỏ sót điều kiện hoặc ánh xạ đáp án; một số câu ngắn vẫn đòi hỏi chú ý điều kiện, bài văn bản có thể cần nhiều bước; gold `math-number_theory-463` chưa xác minh chắc; rà soát bằng worker, chưa phải kiểm định của người, mẫu nhỏ không suy rộng, không dùng để tinh chỉnh router; artifact `data/processed/autopilot/20261222-sol2/artifacts/AP11201/verdict.jsonl`.)_
- [x] Xem tay 20 câu over-route. _(Ghi chú 27/12: AP11202 đọc 20 câu over-route của R1_tree trên test (mẫu tất định theo sha256 id, 20/52): 14/20 là bài số học/toán cơ bản có dữ kiện dài hoặc nhiều bước nhưng giải trực tiếp, local đa số đáp đúng; rà soát bằng worker, chưa phải kiểm định của người, mẫu nhỏ không suy rộng; artifact `data/processed/autopilot/20261222-sol2/artifacts/AP11202/verdict.jsonl`.)_
- [x] Phân tích các câu "non-monotonic" (local đúng, Pro sai): vì sao? _(Ghi chú 27/12: AP12001 trên val cho 0/261 (local đúng–flash sai), 0/23 (local đúng–pro sai) — **do thiết kế cascade** (flash chỉ được gọi khi local sai), không phải bằng chứng "không có lỗi"; chưa tick. AP12006 làm lại trên train 724 nhãn đủ ba tầng.)_ _(27/12 AP12006 gate PASS: trên 724 nhãn train chẩn đoán đủ ba tầng — local đúng–flash sai 7/724 (0,97%), local đúng–pro sai 4/724 (0,55%), flash đúng–pro sai 3/724 (0,41%); nguồn chủ yếu vigsm8k; nguyên nhân chỉ là giả thuyết từ rà tay vài ID (khác biệt diễn giải điều kiện, lỗi nhiều bước ở tầng cao, sai số tính), không suy rộng; nhãn một lần gọi/tầng nên có ngẫu nhiên model. Báo cáo `docs/2026-12-27/reports/AP12006.md`, số liệu `report/results/nonmonotonic-train-20261227/`.)_

## Ngày 2 (T3 05/01): Ablation

- [x] **Kích thước dữ liệu train:** train router với 10/25/50/100% train set → AUC/APGR. Tức là cần bao nhiêu nhãn là đủ? _(Xong 26/12/2026 trên 475 val (loại 18), 5 seed × 4 mức train lồng nhau theo nhóm; AP9405 PASS + review PASS, 7 test; `val-train-size/`: AUC local 0,5524 → 0,5928 → 0,6216 → 0,6347 ở 10/25/50/100% (CI 95% mức 100%: 0,5840–0,6832), chưa phẳng nên chưa kết luận đủ nhãn; **APGR = null** (thiếu endpoint all-strong))_
- [x] **Feature:** embedding chỉ dùng một mình / + feature thủ công / + nguồn dữ liệu. _(Xong 26/12/2026 trên 475 val (loại 18), bootstrap ghép cặp 5.000 lượt theo nhóm; AP9406 PASS + review WARN (12/12 hash khớp; chênh 0,00005 AUC ở cấu hình nguồn do float32/float64 trong StandardScaler, đã xác định nguyên nhân); `val-feature-ablation/`: AUC local BGE-M3 0,5651 / +22 thủ công 0,5685 / +nguồn 0,5714; hai delta (+0,0034, +0,0063) có CI 95% chứa 0 → không có bằng chứng đặc trưng thêm giúp)_
  - 22/12 `AP030` (review `AP030-R1` PASS): helper `eval/feature_ablation.py` so embedding / +thủ công / +nguồn, cùng split/head/seed; chưa tick: chưa có kết quả ablation thật.
- [ ] **Số tầng:** router 2 tầng (Flash/Pro) so với 3 tầng (local/Flash/Pro). Tầng local đóng góp bao nhiêu phần tiết kiệm? _(Ghi chú 26/12/2026, CHƯA tick: `AP9701` PASS + review PASS, trên 475 val (loại 18, 0 test), 5 router, đối chứng local→Flash: số lượt cloud tránh được R1_rule 58 (12,21%), R1_tree 295 (62,11%), R2_binary 251 (52,84%), R2_multiclass 256 (53,89%), R3_embed 261 (54,95%); cả 5 khoảng Δ accuracy ghép cặp chứa 0; **chi phí và tỷ lệ tiết kiệm tiền = null** (chưa có giá/cost trong panel) nên chưa trả lời được 'tiết kiệm bao nhiêu')_
- [x] **Tổng quát hóa giữa các nguồn:** train trên 3 nguồn, test trên nguồn còn lại (leave-one-source-out). Router có bị "học thuộc nguồn" không? _(Xong 26/12/2026 trên 475 val; AP9407 PASS + review PASS, 10 test; `val-loso/`: Δ AUC (LOSO − fit toàn bộ train) math_vi −0,0432, vigsm8k −0,0168, vimathqa +0,0260, vnhsge −0,1667; cả 4 CI 95% chứa 0 → chưa có bằng chứng router học thuộc nguồn, nhưng vnhsge giảm nhiều nhất và mẫu nhỏ)_
- [ ] (Nếu có thời gian) Độ nhạy với giá: nếu giá Pro giảm 50% thì τ tối ưu thay đổi thế nào?

## Ngày 3–5 (T4–T6 06–08/01): Viết báo cáo

Dàn ý (tận dụng `docs/templates/notes/*`):

1. **Mở đầu:** bối cảnh gia sư AI, chi phí/latency, mục tiêu, đóng góp (3–4 gạch đầu dòng)
2. **Cơ sở lý thuyết & liên quan:** LLM routing (RouteLLM, Hybrid LLM), cascade (FrugalGPT), CoT / self-consistency / prompt chaining, PhoBERT
3. **Dữ liệu:** 4 nguồn, quy trình dịch MATH, quy trình tạo nhãn, thống kê (bảng + hình từ EDA)
4. **Kiến trúc hệ thống:** sơ đồ proxy, các tầng, log
5. **Phương pháp:** R1–R7, C0–C3, cache
6. **Thực nghiệm:** thiết lập (model, giá, phần cứng), metric, kết quả val, **kết quả test** (bảng chính + Pareto), RQ1–RQ3
7. **Phân tích:** lỗi, ablation, chain, cache, trade-off latency của cascade
8. **Kết luận & hướng phát triển:** tích hợp vào hệ thống chung, router online learning từ feedback, hỗ trợ ảnh/hình học
- **Phụ lục:** prompt đầy đủ, hyperparameter, ví dụ trace

- [ ] Ngày 3: chương 1–4
- [ ] Ngày 4: chương 5–6
- [ ] Ngày 5: chương 7–8, tóm tắt, phụ lục

## Ngày 6–7 (T7–CN 09–10/01): Rà soát

- [ ] Kiểm tra mọi số liệu trong báo cáo khớp với file kết quả (`report/results/*.csv`), không chép tay.
- [x] Tất cả hình có caption, trục có đơn vị, font đọc được. _(27/12: AP12010 kiểm 5 hình (1 đạt, 4 thiếu nhúng) → AP12011 nhúng đủ 4 hình vào `report/draft.md` mục 6.3–6.4 (Hình 6.1–6.4) kèm caption từ manifest và câu tham chiếu; coordinator đã mở xem trực tiếp cả 4 PNG: trục có đơn vị (% trên 475/465 câu, câu test, Router), chữ đọc được, chú thích nêu rõ cận không phải khoảng tin cậy; hình có trong `report/figures/`. Hình 4.1 đạt theo AP12010. Giới hạn: chưa kiểm khi xuất PDF.)_
- [ ] Trích dẫn đầy đủ.
- [ ] Nhờ một bạn đọc thử chương 1 và chương 6.
- [ ] docs/templates/progress.md.

---

## Bàn giao cuối tuần 7

| Bàn giao | Tiêu chí |
|---|---|
| Notebook phân tích lỗi + ablation | ≥ 4 phân tích có hình/bảng |
| Bản nháp báo cáo | Đủ 8 chương |

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.

## Ghi chú tiến độ autopilot (22/12/2026, worker xingchiapi `gpt-6.1-sol`)

> Toàn bộ là kết quả **offline/synthetic**, không gọi API thật và chưa có nhãn val/test mới. Chưa tick ô nào cần chạy thật. Chi tiết mỗi task: `data/processed/autopilot/20261222-sol2/artifacts/<AP>/` và `tasks/<AP>/result.json`.

| Task | Nội dung | Trạng thái | Ghi chú |
|---|---|---|---|
| AP022 | Replay val-lock trong phân tích tuần 7 trên test | done, review PASS | chỉ offline |
| AP030 | Helper ablation feature cùng embedding/head | done, review PASS | ô Feature vẫn mở: chưa có kết quả thật |
| AP034 | Packet review lỗi router (hash bất biến) | done, review PASS | chưa xem tay 30/20 câu |
| AP042 | Ví dụ ablation số tầng/độ nhạy giá | **blocked** (cổng phạm vi); worker báo 34 test pass | chưa review độc lập |
| AP035 | Notebook ablation feature | **blocked** (cổng phạm vi: bạn sửa `.opencode/`); worker báo Run All sạch | chưa review độc lập |

### Bổ sung đợt 2 (22/12/2026, ghi lúc chạy)

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP050 | Ví dụ train-size ablation có manifest thành viên từng mức | done, review PASS |
| AP051 | Packet offline cho các cặp non-monotonic có mẫu số và hash | done, review PASS |
| AP053 | Ví dụ LOSO offline có manifest chống rò nhóm giữa nguồn | **blocked** (cổng/worker); worker PASS, chưa có phân xử độc lập |
| AP059 | Notebook review lỗi router với bộ lọc và kiểm hash offline | **blocked** (cổng/worker); worker WARN, chưa có phân xử độc lập |
| AP060 | So sánh benchmark bằng bootstrap ghép cặp theo nhóm | done, review WARN |
| AP072 | Phân rã mức nghiêm trọng under-route theo nhãn và nguồn | đang running |

> Offline/synthetic, chưa tick ô cần chạy thật. Task `blocked` chờ phân xử độc lập `AP091`–`AP093`; `AP092` kết luận `AP039` BLOCKED (sửa `proxy/pipeline.py` ngoài write_scope queue), `AP040`/`AP042` WARN.

**Phân xử độc lập 22/12 (`AP091`–`AP093`):** `AP035` WARN — Run All sạch nhưng **4 câu synthetic trùng nội dung giữa train/eval dù `group_id` khác nhau** (cần sửa fixture); `AP042` WARN (34 pass); `AP053` WARN (34 pass); `AP059` **BLOCKED** — 66 pass/1 fail, notebook repo thiếu output PNG và thiếu `report.md` bắt buộc.

<!-- AUTOPILOT-STATUS:BEGIN -->
### Bảng trạng thái hợp nhất autopilot (cập nhật lúc ghi; thay thế các trạng thái cũ ở trên)

> Offline/synthetic. Task `done` = qua cổng; review độc lập ghi trong ngoặc. Chưa tick ô cần chạy thật.

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP007 | Review cổng diagnostic và chống leakage của bundle PhoBERT | done, gate PASS (worker WARN, không cần review) |
| AP008 | Review đường nạp BGE-M3 vào evaluator R3 | done, gate PASS (worker WARN, không cần review) |
| AP009 | Audit claim và placeholder trong báo cáo và slide | done, gate PASS (worker WARN, không cần review) |
| AP015 | Audit tính độc lập nhóm và nguồn trong ablation tuần 7 | done, gate PASS (worker WARN, không cần review) |
| AP022 | Bắt buộc replay val-lock trong phân tích tuần 7 trên test | done, review PASS (AP022-R2) |
| AP030 | Bổ sung ablation feature có kiểm soát cùng embedding và head | done, review PASS (AP030-R1) |
| AP034 | Xuất packet review lỗi router có ID và hash bất biến | done, review PASS (AP034-R1) |
| AP035 | Notebook ablation feature cùng embedding và classifier head | WARN (AP091: 4 câu synthetic trùng train/eval → sửa ở AP095) |
| AP042 | Ví dụ offline ablation số tầng và độ nhạy giá có test tham chiếu | WARN (AP092) |
| AP050 | Ví dụ train-size ablation có manifest thành viên từng mức | done, review PASS (AP050-R1) |
| AP051 | Packet offline cho các cặp non-monotonic có mẫu số và hash | done, review PASS (AP051-R1) |
| AP053 | Ví dụ LOSO offline có manifest chống rò nhóm giữa nguồn | WARN (AP093) |
| AP059 | Notebook review lỗi router với bộ lọc và kiểm hash offline | BLOCKED (AP093) → sửa ở AP094 |
| AP060 | So sánh benchmark bằng bootstrap ghép cặp theo nhóm | done, review WARN (AP060-R1) |
| AP072 | Phân rã mức nghiêm trọng under-route theo nhãn và nguồn | done, review PASS (AP072-R1) |
| AP094 | Hoàn tất AP059: lưu output PNG và report.md cho notebook review lỗi router | done, review PASS (AP094-R1) |
| AP095 | Sửa fixture synthetic notebook ablation: không trùng nội dung giữa train và eval | done, review PASS (AP095-R1) |
| AP099 | Notebook train-size ablation có bằng chứng thành viên fit | done, review PASS (AP099-R1) |
| AP100 | Tổng hợp độ phủ review lỗi router từ packet đã khóa | done, review PASS (AP100-R1) |
| AP107 | So sánh feature ablation bằng delta ghép nhóm | done, review PASS (AP107-R1) |
| AP111 | Notebook LOSO hiển thị nhóm bị purge ở từng nguồn | done, review PASS (AP111-R1) |
| AP114 | Learning curve synthetic với classifier thực sự được fit | done, review WARN (AP114-R1) |
| AP122 | Khóa lựa chọn giá trên val rồi replay ablation bằng synthetic holdout | done, review PASS (AP122-R1) |
| AP126 | Notebook ablation số tầng và giá với khoảng trống dữ liệu rõ ràng | blocked, chưa có phân xử độc lập (worker WARN) |
| AP129 | Notebook review non-monotonic với mẫu số và kiểm packet bất biến | done, review WARN (AP129-R2) |
| AP135 | Kiểm biến hình chống học từ eval trong feature ablation | done, review PASS (AP135-R1) |
| AP136 | Notebook phân biệt lỗi routing với thiệt hại correctness quan sát | done, review WARN (AP136-R1) |
| AP137 | LOSO synthetic với classifier được fit thật ở từng nguồn | blocked, chưa có phân xử độc lập (worker PASS) |
| AP145 | Notebook delta ghép nhóm cho feature ablation | blocked, chưa có phân xử độc lập (worker PASS) |
| AP151 | Notebook learning curve với classifier được fit thật | blocked, chưa có phân xử độc lập (worker WARN) |
| AP154 | Chặn trùng nội dung train–eval trước khi fit feature ablation | done, review PASS (AP154-R1) |
| AP165 | Negative control cho feature nguồn dữ liệu bằng hoán vị synthetic | done, review PASS (AP165-R1) |
| AP167 | Chặn trùng nội dung ở API ablation tổng quát trước khi fit | blocked, chưa có phân xử độc lập (worker WARN) |
| AP171 | Regression nội dung hình lỗi router và ablation khi thiếu metric | done, review PASS (AP171-R1) |
| AP172 | Ví dụ hủy kích hoạt local trong cascade và đối soát số lời gọi | done, review PASS (AP172-R1) |
| AP176 | Tùy chọn lấy mẫu review lỗi router phân tầng theo nguồn | done, review PASS (AP176-R1) |
| AP191 | Đo độ ổn định mẫu review lỗi router theo seed | done, review PASS (AP191-R1) |
| AP195 | Phân tích độ nhạy lỗi router khi tỷ trọng nguồn thay đổi | done, review PASS (AP195-R2) |
| AP198 | Chặn ID trùng trong đầu vào ablation tổng quát trước khi fit | done, review PASS (AP198-R1) |
| AP205 | Đối chứng độ nhạy learning curve với nhiễu nhãn train synthetic | blocked, chưa có phân xử độc lập (worker PASS) |
| AP210 | Đối chiếu kết luận ablation khi nhóm bài có kích thước lệch | done, review PASS (AP210-R1) |
| AP214 | Kiểm thiên lệch quan sát khi phân tích non-monotonic từ log cascade | done, review PASS (AP214-R1) |
| AP216 | Tách biến thiên seed huấn luyện khỏi hiệu ứng feature ablation | done, review PASS (AP216-R1) |
| AP222 | Minh họa sai lệch khi suy phân bố lỗi từ packet review cân bằng | blocked, chưa có phân xử độc lập (worker WARN) |
| AP227 | Đo độ nhạy learning curve theo seed chọn nhóm train | done, review PASS (AP227-R1) |
| AP232 | Đối chứng tác động của purge nhóm liên nguồn trong LOSO | done, review PASS (AP232-R1) |
| AP238 | Stress test feature nguồn khi nguồn đánh giá chưa xuất hiện trong train | done, review PASS (AP238-R1) |
| AP240 | Đối chiếu bất đồng correctness giữa router bằng từng ID | done, review PASS (AP240-R1) |
| AP249 | Đối soát citation marker và bibliography của báo cáo offline | done, review PASS (AP249-R2) |
| AP252 | Notebook rà bất đồng correctness giữa hai router | blocked, chưa có phân xử độc lập (worker WARN) |
| AP259 | Notebook tách biến thiên seed fit khỏi hiệu ứng feature ablation | blocked, chưa có phân xử độc lập (worker PASS) |
| AP266 | Notebook kiểm feature nguồn chưa từng xuất hiện khi fit | blocked, chưa có phân xử độc lập (worker PASS) |
| AP271 | Notebook learning curve theo seed chọn nhóm với seed classifier cố định | done, review PASS (AP271-R1) |
| AP274 | Notebook độ nhạy tỷ lệ lỗi routing khi đổi tỷ trọng nguồn | blocked, chưa có phân xử độc lập (worker WARN) |
| AP277 | Notebook nhân chứng leakage nhóm liên nguồn trong LOSO | blocked, chưa có phân xử độc lập (worker WARN) |
| AP285 | Notebook phân biệt trọng số dòng và trọng số nhóm trong ablation | blocked, chưa có phân xử độc lập (worker WARN) |
| AP289 | Notebook learning curve dưới nhiễu nhãn train khóa trước | blocked, chưa có phân xử độc lập (worker PASS) |
| AP290 | Notebook negative control nguồn với classifier đóng băng | blocked, chưa có phân xử độc lập (worker WARN) |
| AP298 | Đối chứng thiên lệch chọn biến thể thắng trong feature ablation | done, review PASS (AP298-R1) |
| AP299 | Phân biệt AUC gộp và AUC trong từng nguồn bằng nhân chứng synthetic | done, review PASS (AP299-R1) |
| AP303 | Notebook phân biệt biến thể thắng trên selection với cải thiện xác nhận | blocked, chưa có phân xử độc lập (worker WARN) |
| AP304 | Notebook phân rã AUC trong nguồn và giữa nguồn bằng số cặp | done, review WARN (AP304-R1) |
| AP310 | Notebook kiểm đóng góp tầng local trong cascade hai và ba tầng | blocked, chưa có phân xử độc lập (worker PASS) |
| AP311 | Notebook phân biệt packet review cân bằng với phân bố lỗi toàn tập | blocked, chưa có phân xử độc lập (worker WARN) |
| AP315 | Đối chứng kết luận feature ablation khi prevalence nhãn thay đổi | done, review PASS (AP315-R1) |
| AP320 | Đối soát ma trận lỗi khi nhãn 3 khác nhãn thiếu | done, review PASS (AP320-R1) |
| AP324 | Đối chứng lệch thứ tự chiều embedding trong feature ablation | done, review PASS (AP324-R1) |
| AP328 | Đối chứng regularization khi tăng số chiều feature ablation | done, review PASS (AP328-R1) |
| AP334 | Phân tích độ nhạy lỗi routing khi nhãn review còn bất đồng | done, review WARN (AP334-R1) |
| AP337 | Từ chối khóa JSON trùng trong packet review lỗi router | blocked, chưa có phân xử độc lập (worker PASS) |
| AP349 | Đối chứng learning curve khi các mức train không lồng nhau về thành viên nhóm | blocked, chưa có phân xử độc lập (worker WARN) |
| AP353 | Kiểm ablation feature bất biến khi hoán vị dòng và thứ tự mapping | done, review PASS (AP353-R1) |
| AP358 | Hợp nhất bản review lỗi router độc lập mà không ghi đè ý kiến | blocked, chưa có phân xử độc lập (worker PASS) |
| AP364 | Notebook đối chứng tăng chiều feature với regularization quy đổi | done, review PASS (AP364-R1) |
| AP369 | Đối soát citation tác giả-năm của bản nháp bằng registry offline | blocked, chưa có phân xử độc lập (worker PASS) |
| AP371 | Chặn embedding mất tính hữu hạn khi đổi sang float64 trong ablation | done, review PASS (AP371-R1) |
| AP378 | Giữ thành viên learning curve bất biến khi hoán vị dòng train | done, review WARN (AP378-R1) |
| AP383 | Tách nguồn bị thiếu khỏi nguồn có tên literal missing trong phân tích lỗi | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP390 | Notebook tách thay đổi prevalence khỏi hiệu ứng feature ablation | done, review PASS (AP390-R1) |
| AP391 | Notebook hiển thị biên lỗi routing khi review nhãn chưa thống nhất | done, review WARN (AP391-R1) |
| AP396 | Notebook độ ổn định packet review lỗi theo seed và nguồn | blocked, chưa có phân xử độc lập (worker WARN) |
| AP398 | Chặn alias cột target thành feature trong ablation có cấu hình | done, review PASS (AP398-R1) |
| AP405 | Notebook đối chiếu learning curve lồng nhau và thay thành viên nhóm | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP409 | Notebook truy nguyên hợp đồng tọa độ embedding trong feature ablation | blocked, chưa có phân xử độc lập (worker WARN) |
| AP410 | Notebook tách nhãn 3 khỏi nhãn thiếu trong ma trận lỗi router | blocked, chưa có phân xử độc lập (worker WARN) |
| AP414 | Notebook truy nguyên thiên lệch non-monotonic do quan sát cascade | blocked, chưa có phân xử độc lập (worker WARN) |
| AP419 | Đối chứng LOSO khi nguồn giữ lại chỉ có một lớp mục tiêu | done, review PASS (AP419-R1) |
| AP423 | Chặn cột DataFrame trùng tên ở API ablation tổng quát trước fit | done, review PASS (AP423-R1) |
| AP427 | Notebook LOSO hiển thị AUC không xác định khi nguồn chỉ có một lớp | done, review PASS (AP427-R1) |
| AP443 | Notebook đối chứng permutation importance khi feature dư thừa tương quan | done, review PASS (AP443-R1) |
| AP447 | Preflight tên và factory của feature ablation trước mọi lần fit | done, review PASS (AP447-R1) |
| AP451 | Notebook LOSO phân biệt macro AUC với AUC gộp khi thang điểm giữa fold lệch | blocked, chưa có phân xử độc lập (worker WARN) |
| AP458 | Notebook phân biệt lỗi routing tổng thể với lỗi có điều kiện theo nhãn | done, review PASS (AP458-R1) |
| AP469 | Notebook phân biệt đóng góp riêng và tương tác giữa hai nhóm feature | done, review PASS (AP469-R1) |
| AP472 | Chặn tập rỗng tại API ablation trước khi tạo hoặc fit router | blocked, chưa có phân xử độc lập (worker PASS) |
| AP474 | Notebook đối soát nhiều bản review lỗi router mà không coi số bản là số người | blocked, chưa có phân xử độc lập (worker WARN) |
| AP482 | Preflight evaluator của feature ablation trước mọi lần fit | done, review PASS (AP482-R1) |
| AP488 | Preflight seed tái lập của feature ablation trước mọi fit | done, review PASS (AP488-R1) |
| AP489 | Notebook truy nguyên ID khi hoán vị dòng trong feature ablation | done, review WARN (AP489-R1) |
| AP493 | Preflight container embedding của feature ablation trước truy cập dữ liệu | done, review PASS (AP493-R1) |
| AP496 | Preflight seed của train-size ablation trước mọi thao tác lấy mẫu | blocked, chưa có phân xử độc lập (worker PASS) |
| AP501 | Preflight callback của ablation tổng quát trước khi tạo hoặc fit router | blocked, chưa có phân xử độc lập (worker None) |
| AP505 | Đối chứng learning curve khi ngân sách nhãn đếm theo dòng hoặc nhóm bài | done, review PASS (AP505-R2) |
| AP510 | Đối chứng khoảng tin cậy đồng thời khi báo nhiều delta feature ablation | done, review PASS (AP510-R1) |
| AP514 | Preflight kiểu DataFrame tại API feature ablation trước truy cập thuộc tính | done, review PASS (AP514-R1) |
| AP518 | Đối chứng AUC learning curve khi các mức train được chấm trên tập eval khác nhau | done, review PASS (AP518-R1) |
| AP523 | Đối chứng lỗi router khi pool nhiều seed bị nhầm thành nhiều câu độc lập | done, review PASS (AP523-R1) |
| AP524 | Preflight seed của sampler review lỗi trước khi duyệt dữ liệu | done, review WARN (AP524-R1) |
| AP527 | Từ chối lịch tỷ lệ train rỗng trước khi chạy learning-curve ablation | done, review PASS (AP527-R1) |
| AP536 | Đối chứng learning curve khi nhiều tỷ lệ train làm tròn về cùng tập nhóm | done, review PASS (AP536-R1) |
| AP542 | Learning curve truy nguyên nguồn vắng mặt ở từng mức train | done, review PASS (AP542-R1) |
| AP548 | Preflight DataFrame tại ba API ablation tổng quát | blocked, chưa có phân xử độc lập (worker PASS) |
| AP555 | Xác thực đầy đủ lịch hệ số giá trước chạy price-sensitivity ablation | blocked, chưa có phân xử độc lập (worker None) |
| AP565 | Notebook bản đồ nguồn vắng mặt trên learning curve | blocked, chưa có phân xử độc lập (worker WARN) |
| AP575 | Regression notebook AUC learning curve theo membership panel | blocked, chưa có phân xử độc lập (worker WARN) |
| AP580 | Regression notebook learning curve plateau theo thành viên train thực | blocked, chưa có phân xử độc lập (worker PASS) |
| AP582 | Regression output learning curve theo ngân sách nhãn dòng và nhóm | done, review WARN (AP582-R1) |
| AP583 | Regression notebook lỗi router khi gộp nhiều seed trên cùng câu | done, review PASS (AP583-R1) |
| AP585 | Regression ngữ nghĩa bảng CI đồng thời của notebook feature ablation | done, review PASS (AP585-R1) |
| AP593 | Regression bảng ablation trọng số dòng và nhóm thực hiển thị | done, review PASS (AP593-R1) |
| AP594 | Regression bảng interaction feature từ bốn ô factorial thực hiển thị | done, review PASS (AP594-R1) |
| AP606 | Regression output feature ablation khóa đối chứng regularization | done, review WARN (AP606-R1) |
| AP611 | Regression bảng review lỗi giữ riêng prevalence và tỷ lệ packet được hiển thị | blocked, chưa có phân xử độc lập (worker PASS) |
| AP612 | Regression bảng LOSO giữ đúng thang điểm fold và mẫu số cặp AUC hiển thị | blocked, chưa có phân xử độc lập (worker PASS) |
| AP616 | Regression bảng feature nguồn chưa thấy khóa vocabulary và đối chứng known-sourc | done, review WARN (AP616-R1) |
| AP622 | Regression bảng feature ablation giữ đúng ID qua mọi hoán vị | done, review PASS (AP622-R1) |
| AP623 | Regression heatmap nhãn routing bất đồng không biến marginal bounds thành CI | done, review PASS (AP623-R1) |
| AP629 | Regression bảng đóng góp tầng local đối soát lời gọi và delta hai nhánh | done, review PASS (AP629-R1) |
| AP631 | Regression ma trận lỗi router hiển thị nhãn 3 tách khỏi nhãn thiếu | done, review WARN (AP631-R1) |
| AP632 | Regression bảng feature ablation khi đổi hệ tọa độ embedding một phía | done, review PASS (AP632-R1) |
| AP638 | Regression output feature ablation tách seed fit khỏi thành viên dữ liệu | done, review PASS (AP638-R1) |
| AP643 | Regression bảng nhiễu nhãn train theo can thiệp và membership được hiển thị | blocked, chưa có phân xử độc lập (worker PASS) |
| AP644 | Regression bảng AUC phân nguồn từ credit cặp tới stacked bar thực | blocked, chưa có phân xử độc lập (worker PASS) |
| AP649 | Regression bảng và hình winner optimism giữ riêng selection và confirmation | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP652 | Regression bảng coverage nguồn thực hiển thị trên learning curve | blocked, chưa có phân xử độc lập (worker PASS) |
| AP663 | Regression HTML packet lỗi đối soát coverage nguồn và overlap seed | done, review WARN (AP663-R1) |
| AP670 | Regression HTML non-monotonic đối soát mask quan sát với oracle đầy đủ | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP674 | Regression HTML permutation importance đối soát nhóm feature dư thừa và SD | done, review PASS (AP674-R1) |
| AP678 | Regression HTML source-mix router giữ riêng tỷ lệ gộp và tái trọng số | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP679 | Regression HTML can thiệp feature nguồn đối soát donor và delta đúng | done, review PASS (AP679-R1) |
| AP687 | Regression Styled HTML LOSO một lớp giữ riêng undefined AUC và coverage | done, review PASS (AP687-R1) |
| AP694 | Notebook hợp nhất artifact phân tích tuần 7 trên bundle synthetic | blocked, chưa có phân xử độc lập (worker WARN) |
| AP701 | Notebook ma trận preflight leakage trước mọi lần fit ablation | done, review PASS (AP701-R1) |
| AP7034 | Đóng ô tuần 7 dòng 53: hoàn thiện trích dẫn và bibliography trực tiếp trong báo  | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP707 | Notebook kiểm nội dung đề và trace giữ nguyên dạng chữ trong báo cáo HTML offlin | blocked, chưa có phân xử độc lập (worker PASS) |
| AP712 | Notebook chặn DataFrame mơ hồ trước callback fit ablation | done, review PASS (AP712-R1) |
| AP717 | Notebook learning curve giữ thành viên nhóm khi đảo thứ tự train | done, review PASS (AP717-R1) |
<!-- AUTOPILOT-STATUS:END -->
