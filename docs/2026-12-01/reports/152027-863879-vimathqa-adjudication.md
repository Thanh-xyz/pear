# 152027-863879-vimathqa-adjudication

- Ngày Việt Nam: **01/12/2026**, múi giờ `Asia/Ho_Chi_Minh`; run-id tạo bằng `src.reporting.new_report_run`.
- Task/tuần: DATA-02-IR, DATA-02-ADJUDICATE-18, DATA-02-RECONCILE / tuần 01.
- **Phạm vi adjudication 18 ID đã hoàn tất; DATA-02 và DATA-COMPLETION vẫn PARTIAL.**
- Theo dõi chung: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [plan DATA](../../templates/plans/data-completion.md).

## Phạm vi và kết quả thực chạy

Đã đối chiếu task board: DATA-02/03 còn PARTIAL. DATA-05 hoàn tất self-review 900/900; DATA-05-FOLLOWUP còn hai ca MATH1026/627 ngoài release và chưa có bằng chứng mới. Thực hiện ưu tiên đầu tiên trong next-steps: adjudicate 7 reference discrepancies và 6 câu unresolved của continuation ViMathQA 440→900; không lặp coverage VN đã đạt.

Input gồm **19 finding records / 18 unique IDs**, được đối chiếu ID/revision/question hash/content hash/span với release V1 `153245-747204-data-task-completion` và packet đã pin. Phân bố theo split release: **13 train / 5 val / 0 test**. Hai findings của ID5378 dùng chung một quyết định.

| Kết quả | Số lượng và phạm vi |
|---|---|
| Quyết định mới | **11 fix / 7 quarantine**, chưa áp dụng vào registry/release |
| Gold changes đề xuất | **6**: 4377 B→A, 5038 A→B, 5130 C→B, 1438 A→B, 4577 D→C, 939 D→B |
| 7 reference discrepancies | 6 sửa gold; 1 quarantine do hai lựa chọn cùng đúng |
| 6 câu từng unresolved | 1 phục hồi dấu nhân từ các phép tính hiện rõ trong lời giải nguồn; 5 quarantine |
| Ca số chẵn nhỏ nhất6064 | Chuyển caveat sang quarantine: đề không loại số0; không tự thêm điều kiện dương |
| Native preview | 18/18 PASS; combined với81 proposals cũ thành **99 ID**, không trùng |
| Bộ đề xuất cộng dồn | **63 fix / 25 quarantine / 11 review**, tổng14 gold changes đề xuất |

Các bản sửa giữ raw, split, group và provenance. Những câu thiếu hình/kích thước, thiếu đáp án đúng hoặc có nhiều đáp án đúng tiếp tục quarantine trong preview; không dựng đề từ đáp án và không tự thay distractor. Ordinary fix không tự giải phóng normalization quarantine.

## Kiểm kê continuation trước

Đã đọc **770 review rows**, ghép **166 correction-trace records** vào một view riêng. Ledger gốc không đổi. Bốn ca khác dấu phân cách hàng nghìn được coi là tương đương định dạng; `35%` và `3 fewer` được giữ ý nghĩa đơn vị/chiều.

View v2 còn **72 candidate IDs: 68 ViGSM8K / 4 ViMathQA** cần adjudication. Đây không phải72 source errors. Trong queue có58 effective mismatch rows và33 question-issue rows, hai nhóm có giao nhau. Phạm vi inventory cụ thể là các file `reviews.jsonl` từ run100014 đến140425, sau bộ81 trước và trước continuation ViMathQA 440→900 vừa adjudicate. Không suy số candidates này thành toàn bộ lỗi của pool.

## Artifact và cách kiểm lại

- [Input19 findings](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/input-findings.jsonl), [adjudications18](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/adjudications.jsonl), [decisions18](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/proposed-decisions.jsonl), [exact checks](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/exact-checks.json).
- [Summary](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/adjudication-summary.json), [combined99 decisions](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/combined-proposed-decisions-99.jsonl), [combined99 trace](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/combined-patch-trace-99.jsonl).
- [Inventory v2](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/continuation-inventory-summary-v2.json), [queue72](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/pending-continuation-candidates-v2.jsonl), [correction overlay trace](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/continuation-correction-overlay-trace-v2.jsonl).
- [Notebook10](../../../notebooks/10_vimathqa_adjudication.ipynb), [execution record](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/notebook-execution.json), [figure đã xem](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/adjudication-and-pending.png).
- [Execution source](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/adjudicate.py), [inventory source](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/inventory-continuations.py), [read-only verifier chung CLI/notebook](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/verify-preview.py), [session và baseline](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/session.json).

Lệnh thực chạy từ project root: `.venv/bin/python data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/adjudicate.py`, `.venv/bin/python data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/inventory-continuations.py`, `.venv/bin/python data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/verify-preview.py`. Script adjudicate ghi artifact theo run và từ chối ghi đè quyết định; verifier là entry point read-only để tái kiểm.

Notebook10 dùng cùng verifier với CLI. Clean Run All bằng `.venv/bin/python`: **11 cells / 6 code cells / 0 errors / 7,206 giây**; đã kiểm bảng/output và PNG, biểu đồ không chồng/cắt nhãn. Notebook seed metadata20261201; không sampling trong adjudication hữu hạn này.

Native V1 verify PASS; **72/72 protected hashes và35/35 source/test hashes giữ nguyên** trong verifier. Ba thử nghiệm fail-closed — stale hash, wrong before-value, duplicate ID — đều bị từ chối đúng. Raw/split/group giữ nguyên trong preview. Coverage VN vẫn2.096/2.096; semantic quality `not_certified`.

## Kiểm chứng bàn giao

Đã sửa58 link tương đối cũ trong12 historical reports: chỉ đổi `../../data/` thành `../../../data/` sau khi xác minh từng target tồn tại. Nonlink content của các report này giống hệt trước; không sửa số liệu/kết luận lịch sử. [Trace sửa link](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/historical-link-repairs.json). Lượt pytest đầu:378 passed,1 failed do test link; [kết quả gốc](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/tests-full.json). Kiểm lại toàn bộ sau sửa link: **379 passed in 2.87s**. [Pytest cuối](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/tests-full-final.json).

## Lỗi, giới hạn và tác động

Collector ban đầu giả định mọi batch có findings.jsonl, gặp batch0 findings không có file. Đã kiểm trước khi sửa: chỉ có thư mục artifact rỗng, chưa đổi dữ liệu/tracking. Inventory v1 dùng numeric parser quá rộng cho `3 fewer` và `35%`; đã giữ artifact v1 và tạo view v2 với grammar numeric đầy đủ, không áp dụng vào source. [Incident trace](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/execution-incidents.jsonl).

Đây là **coordinator context-aware adjudication**, không phải human/independent review; chưa verify external upstream. API calls0; model/usage/cost chưa đo, giữ unknown/null. Không inference/pilot/labels. V1/registry/packet chưa đổi; chưa build V2, review replacements hoặc regroup/dedup/split mới. Notebook10 đạt phạm vi adjudication/inventory; phần nghiệm thu release cuối vẫn chờ dữ liệu chốt. DATA-03/05-FOLLOWUP không có bằng chứng mới;8 targeted MATH chưa có ID list. Gate code cũ chưa được nghiệm thu trong full rebuild mới.

## Templates và Git

Đã cập nhật progress, next-steps, dashboard, plan DATA-completion và week01 ngay sau từng kết quả adjudication, inventory v1→v2, Run All và test FAIL. Task board hiện giao queue72; các checkpoint cũ được gắn lịch sử, tuần02 không đổi. [Handoff checks](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/handoff-checks.json).

File phiên này gồm7 Markdown tracking/index, report mới, Notebook10, artifact theo run và12 historical reports chỉ sửa link. Giữ mọi thay đổi có sẵn trên nhánh `data/math-gold-batch02`; không stage/commit/push/merge. Source/tests/registry hiện có được bảo toàn.

**Kiểm bàn giao cuối PASS:** 379 tests trong2,87giây; toàn bộ link được kiểm không còn target thiếu; `git diff --check` đạt; 72/72 protected và35/35 source/test hashes giữ nguyên. Đã đọc lại progress/next-steps/dashboard/plan/week01 và các chỉ mục, số18/19/99/72 khớp artifact. Chỉ cập nhật prose sau lượt pytest xanh, không chạy lại tests hoặc notebook. Working tree vẫn dirty do cả thay đổi có sẵn và phiên này; không có thao tác Git ghi lịch sử.
