# Nhiệm vụ hiện hành

**BẮT BUỘC cập nhật sau mỗi kết quả mới**: status, số liệu/phạm vi, bằng chứng, phần còn dở và checklist tuần liên quan. Không tạo bản next-steps theo ngày.

**Báo cáo kết quả mới nhất:** [134215-339462-math-gold-review](../2026-11-30/reports/134215-339462-math-gold-review.md).

## Đợt tổ chức vừa hoàn tất

| Task ID | Việc | Trạng thái | Tiêu chí hoàn tất |
|---|---|---|---|
| DOCS-01 | Gom plan/progress/weekly/notes về templates, giữ lịch sử | DONE | Dated folder chỉ còn README/report; đủ 8 tuần; có bảng di chuyển |
| DOCS-02 | Ghi quy ước cho phiên sau và tất cả 8 subagent | DONE | AGENTS/WORKFLOW/8 role/task/result đã đồng bộ và validator PASS |
| DOCS-03 | Kiểm cấu trúc/link/hash/Git và bàn giao | DONE | 61 test pass; 8 role static PASS; link/hash/lịch sử/Git đạt |

## Ưu tiên project tiếp theo

| Task ID | Tuần | Việc | Trạng thái | Điều kiện hoàn tất/bằng chứng cần có |
|---|---|---|---|---|
| DATA-01 | 01 | Dịch trực tiếp MATH theo batch có ID/hash | DONE | 900/900 (880 mới),225 mỗi level; EN/VI/hash, self-review, QA30 và notebook04 đạt; chưa review độc lập |
| DATA-02 | 01 | QA mở rộng đề/gold VN và bản dịch | PARTIAL | Đợt120 mới +8 thay thế đã rà/sửa;21 findings/19 ID trong mẫu120,2 findings/2 ID thay thế; chưa review độc lập, không chứng nhận toàn nguồn |
| DATA-03 | 01 | Xử lý nhóm46/46cm có bằng chứng | PARTIAL | Rà2 ID1772/4567 xong, tiếp tục quarantine; chỉ mở lại khi có bằng chứng chấm đơn vị mới, không lặp cùng kiểm tra |
| DATA-04 | 01 | Build bốn nguồn theo quota | DONE | `134215-339462-math-gold-review`:2.996 câu/MATH900,verify+Notebook06 RunAll0 lỗi;chỉ28 metadata review đổi;semantic_quality not_certified |
| DATA-05 | 01 | Rà gold nguồn MATH theo batch có hash | PARTIAL | Batch28 DONE:28 gold khớp,0 sửa gold/content,3 NOTE/3 ID;còn872/900 not_reviewed. Tiếp tục batch mới từ đúng version/hash,loại28 đã rà;giải trước gold,review độc lập còn thiếu |
| MODEL-01 | 01 | Chuẩn bị local và smoke inference đúng ba tầng | TODO | Chờ sau ưu tiên data; kiểm local rồi smoke ba tầng trên đúng version/hash. Chưa inference; số đo thực, không lấy token Codex |
| PILOT-01 | 01 | Cùng 30 ID cho ba tầng trên version đã QA | TODO | Log gắn dataset/version/hash, phân biệt lỗi/thiếu với sai; kiểm no_pred và 20 câu sai |
| RESEARCH-01 | 01 | Notes RouteLLM/FrugalGPT | TODO | Nguồn sơ cấp, metric/giới hạn; file notes dùng chung trong templates/notes |
| LABEL-01 | 02 | Metrics/make_labels/EDA/baseline | TODO | Có response hợp lệ đủ phạm vi; thiếu tầng giữ unknown, không suy nhãn 3 hoặc Pro đúng |

## Cách đóng một kết quả

Coordinator ghi kết quả và artifact/report vào [progress](progress.md), cập nhật dòng task và [tuần liên quan](weeks/) ngay. Subagent trả `templates_delta` với task_id/tuần/trước-sau/bằng chứng, parent kiểm và cập nhật; reviewer không tự ghi file chung. Tích DONE theo tiêu chí, không theo ngày đã qua hoặc code đã có.

**Ưu tiên người dùng hiện hành: tiếp tục data trước model.** DATA-05 batch28 đã đóng phần review/build/notebook;task **PARTIAL28/900**,còn872 gold MATH chưa rà. [Plan/checklist](math-gold-review.md) · [report](../2026-11-30/reports/134215-339462-math-gold-review.md).

1. DATA-05 batch tiếp: lấy từ `134215-339462-math-gold-review`,seed mới ghi rõ;chỉ source-gold `not_reviewed`,loại28 ID đã rà. Giữ phủ level/topic/split,một nhóm mỗi mẫu,lưu suy luận/hash trước mở gold. Không chọn theo gold/độ dễ hoặc xem mẫu đã dịch như gold đã đúng. Nếu tự rà hoàn tất872 còn lại,review độc lập vẫn chưa đạt.
2. Ba note mới ở [queue DATA-05](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/followup-review-queue.jsonl):2 lời giải EN sai từ/ký hiệu và1 dấu câu VI. Giữ source/bundle cũ;chỉ sửa bản dẫn xuất khi có quyết định ID/hash/before-after riêng. Không tính các note là gold sai.
3. DATA-02 tiếp tục QA/review độc lập và [queue đợt trước](../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/followup-review-queue.jsonl). DATA-03 chỉ mở nhóm46/46cm khi có evidence mới;không lặp kiểm đã xong.

DATA-01/04 DONE;DATA-02/03/05 PARTIAL;tuần1 PARTIAL. MODEL-01/PILOT/LABEL chưa chạy. 347 testPASS,Notebook06 clean RunAll/visualQA PASS;**kiểm bàn giao DATA-05 PASS** ([bằng chứng](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json)). Không stage/commit/push/merge. Các checkpoint gồm FAIL/phục hồi giữ [snapshot](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/templates-checkpoints-before-consolidation.json);QA120+8+2 trước đây đã đóng,không rerun.


Checkpoint GIT-01/DATA-05 batch02:người dùng yêu cầu tạoPR vào main rồi tiếp tục batch mới. GIT-01 IN_PROGRESS;hash bàn giao28/900 vàcredential-pattern scan117file PASS,347test là lượt đã xác minh trước đó,chưa chạy lại. Chuẩn bị commit/push/PR phần hiện có trên docs/data-pipeline-plan;không merge. Batch02 sẽ chạy trên nhánh local riêng từ872câu chưa rà.

GIT-01 checkpoint staged-diff FAIL:report lịch sử095108 có1 dòng trống thừa ởEOF,mới lộ khi đưa file untracked vào index. Chỉ bỏ newline thừa,giữ nguyên wording/số liệu/kết luận;kiểm staged-diff tiếp,không rerun test do chỉ whitespace.

GIT-01 checkpoint:staged-diff PASS sau sửa1 newlineEOF;111file thay đổi thuộc pipeline/notebook/docs hiện có. Hash code/test vàkết quả347test giữ nguyên;chuẩn bị commit/push vàmởPR vào main theo yêu cầu người dùng,không merge.
