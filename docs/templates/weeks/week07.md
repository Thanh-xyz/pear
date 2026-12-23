# Tuần 7 (04/01 – 10/01): Phân tích lỗi, Ablation, Viết báo cáo

> **Trạng thái:** IN_PROGRESS (offline prep + diagnostic notebooks DONE — 13/12/2026). Đã triển khai & kiểm thử offline [eval/error_analysis.py](../../../eval/error_analysis.py) (22 tests), [eval/ablation.py](../../../eval/ablation.py) (26 tests), cập nhật [methods.md](../notes/methods.md), dựng bản nháp 8 chương [report/draft.md](../../../report/draft.md), và chạy Clean Run All 0 lỗi 2 notebook [03_error_analysis.ipynb](../../../notebooks/03_error_analysis.ipynb) + [04_ablation.ipynb](../../../notebooks/04_ablation.ipynb) trên chẩn đoán `train532` (`0 val/test`, 6 PNG đã kiểm trực quan; **409/409 targeted pytest PASS** trên 18 suites). Xem [Report Chunks 70–72+NB03/04+HeldoutCLI](../../2026-12-13/reports/181610-118668-label-chunks70-72-notebooks03-04-train532-and-heldout-eval-cli.md). Các checkbox bên dưới vẫn giữ nguyên `[ ]` vì chưa có kết quả đánh giá tập `test`, review tay 30/20 câu thực tế và bản báo cáo đã điền số liệu held-out. Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** hiểu **vì sao** router đúng/sai; viết xong bản nháp báo cáo hoàn chỉnh.

**Code / tài liệu:** `notebooks/03_error_analysis.ipynb`, `notebooks/04_ablation.ipynb`, `report/` (LaTeX/Overleaf hoặc Word theo yêu cầu môn).

---

## Ngày 1 (T2 04/01): Phân tích lỗi router

- [ ] Ma trận nhầm lẫn (tầng dự đoán × nhãn thật) trên test.
- [ ] Hai loại lỗi, **chi phí khác nhau**:
  - **Under-route** (câu khó gửi xuống tầng rẻ): làm **mất chất lượng**
  - **Over-route** (câu dễ gửi lên Pro): làm **mất tiền**
  → Tính tỉ lệ từng loại theo nguồn.
- [ ] Xem tay 30 câu under-route: có điểm chung không (câu ngắn nhưng khó? đánh đố? cần tính toán nhiều bước?).
- [ ] Xem tay 20 câu over-route.
- [ ] Phân tích các câu "non-monotonic" (local đúng, Pro sai): vì sao?

## Ngày 2 (T3 05/01): Ablation

- [ ] **Kích thước dữ liệu train:** train router với 10/25/50/100% train set → AUC/APGR. Tức là cần bao nhiêu nhãn là đủ?
- [ ] **Feature:** embedding chỉ dùng một mình / + feature thủ công / + nguồn dữ liệu.
  - 22/12 `AP030` (review `AP030-R1` PASS): helper `eval/feature_ablation.py` so embedding / +thủ công / +nguồn, cùng split/head/seed; chưa tick: chưa có kết quả ablation thật.
- [ ] **Số tầng:** router 2 tầng (Flash/Pro) so với 3 tầng (local/Flash/Pro). Tầng local đóng góp bao nhiêu phần tiết kiệm?
- [ ] **Tổng quát hóa giữa các nguồn:** train trên 3 nguồn, test trên nguồn còn lại (leave-one-source-out). Router có bị "học thuộc nguồn" không?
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
- [ ] Tất cả hình có caption, trục có đơn vị, font đọc được.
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
<!-- AUTOPILOT-STATUS:END -->
