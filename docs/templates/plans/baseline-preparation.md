# BASELINE-01-PREP — chuẩn bị baseline offline

- Task/tuần/writer: BASELINE-01-PREP / 02 / coordinator; không delegate.
- Run `092427-062762-baseline-offline-preparation`, 2026-12-03, Asia/Ho_Chi_Minh; **DONE — offline**.
- Kế thừa quyết định **chỉ offline, chưa gọi API trả phí**. Không chạy model local hoặc Gemini, không tạo benchmark/labels thực, không fit hoặc tính benchmark trên val/test thật.
- [Report](../../2026-12-03/reports/092427-062762-baseline-offline-preparation.md) · [Progress](../progress.md) · [Next steps](../next-steps.md).

## Phạm vi và hợp đồng

Shared pandas evaluator đi qua `build_labels` để kiểm dataset/version/content/model/config hash và regrade; thiếu response giữ unknown và block so sánh full scope. CLI đọc saved logs, summary chỉ ghi khi có output tường minh và từ chối overwrite. Không sửa shared grader/label definitions hoặc code đã nghiệm thu nếu không cần.

B0/B1/B2 luôn local/flash/pro. B3 binary local→pro có routing ngẫu nhiên seed+ID ổn định và nested theo p; tách realized share/metrics khỏi kỳ vọng tuyến tính, không trộn APGR hai curve. Missing telemetry giữ null và báo coverage.

B* theo label tier-order để đối chiếu nhãn hiện hành; thêm oracle min observed USD riêng khi đủ cost của các tầng trả lời đúng. Không tự giả định tier-order là min USD. Câu cả ba sai vẫn gọi local theo fallback đã định trước, không bỏ dòng hoặc ghi chi phí0. Oracle không phải router triển khai được; latency chỉ selected-model replay, không đo overhead mới.

Dữ liệu minh họa synthetic, có seed/hash, không đưa fake responses vào namespace thật. Thử readiness bằng30trainIDs đã pin trên V2, không generation/label export. Notebook là giao diện chính, Run All sạch có socket guard runtime probe; đọc hình và output.

| Bước | Công việc | Điều kiện | Trạng thái |
|---|---|---|---|
| 1 | Đọc bàn giao/Git, pin scope/input | Giữ hash tệp cũ; offline decision | DONE |
| 2 | Shared baseline/CLI/fixtures/tests | Tính tay, missing, oracle, random, identity | DONE |
| 3 | Notebook + synthetic demo + real readiness | Run All sạch/visual QA; real metrics null | DONE |
| 4 | Full tests/report/templates/hash/link/diff | 207 protected hashes/1057 links/0broken/diff/read-back PASS | DONE |

## Kết quả cuối

537tests PASS/5,71s,33test mới; Notebook16 external clean kernel7code/0errors/7tables/1syntheticPNG/2,488s, socket guard/visualQA PASS. Giữ hash207/207 tệp cũ, links1057/0broken, diffPASS. V2/labels/model logs không đổi; real30train assigned0/unknown30/results0. Oracle/random conventions và mọi metric minh họa thuộc synthetic; chưa modelbenchmark. Tuần02 vẫnPARTIAL.
