# Trung tâm kế hoạch và tiến độ

**BẮT BUỘC: cập nhật ngay khi có kết quả mới**, kể cả kết quả một phần, FAIL hoặc BLOCKED. Không đợi cuối tuần/cuối phiên. Coordinator kiểm bằng chứng và cập nhật các view liên quan; subagent trả `templates_delta`, không ghi đè bảng chung.

| Mở nhanh | Nội dung |
|---|---|
| [Tiến độ](progress.md) | Kết quả đã xác minh, số liệu, trạng thái tám tuần và bằng chứng |
| [Nhiệm vụ tiếp theo](next-steps.md) | Ưu tiên, task ID, điều kiện hoàn tất và phần còn dở |
| [Kế hoạch tổng thể](project.md) | Mục tiêu và lộ trình tám tuần |
| [Kế hoạch theo tuần](weeks/) | Tám checklist cố định week01–week08 |
| [Pipeline dữ liệu](data-pipeline.md) | Luồng dữ liệu và các cổng QA |
| [Notes chung](notes/) | Nguồn/provenance và tài liệu dùng chung |
| [Lịch sử theo dõi cũ](history/) | Snapshot cũ, không phải trạng thái hiện hành |
| [Báo cáo đã chạy](../README.md) | Các đợt thực thi trong thư mục ngày |

## Quy tắc checkpoint

Sau mỗi kết quả: ghi sự kiện/bằng chứng → cập nhật `progress.md` và `next-steps.md` → cập nhật checklist tuần liên quan nếu trạng thái thay đổi → liên kết report/artifact. Chỉ tích hoàn thành khi tiêu chí đạt. Luôn tách dữ liệu đã xác minh khỏi mục tiêu/ước tính.

**Báo cáo kết quả mới nhất:** [134215-339462-math-gold-review](../2026-11-30/reports/134215-339462-math-gold-review.md).

**Dữ liệu hiện hành:** `134215-339462-math-gold-review`,2.996 câu/MATH900;registry163,quarantine838,group leakage0. [Notebook06 gold MATH](../../notebooks/06_math_source_gold_review.ipynb) cleanRunAll0 lỗi/visualQA PASS. Notebook05/04 giữ snapshot QA/dịch đợt trước.

**DATA-05:** batch28 DONE,task toàn pool PARTIAL28/900;còn872 gold chưa rà. 28 gold khớp lời giải lưu trước đối chiếu,0 sửa gold/content,3 NOTE/3 ID. Cùng trợ lý self-review,reviewer độc lập/human0;semantic_quality not_certified. Selected122 assistant_reviewed/2.874 not_reviewed.

**Kiểm chứng:**347 testPASS/2,73giây,Notebook06 RunAll8,059giây;161/162 baseline giữ hash,chỉ append registry. **Kiểm bàn giao cuối PASS** ([hash/link/Git](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json)).

**Ưu tiên hiện hành:** tiếp tục DATA-05 batch mới vàQA/review độc lập trước MODEL-01/Ollama;[plan DATA-05](math-gold-review.md),[nhiệm vụ](next-steps.md). DATA-01/04 DONE,DATA-02/03/05 vàtuần1 PARTIAL. Không inference/API/Ollama/nhãn routing ở đợt này.
