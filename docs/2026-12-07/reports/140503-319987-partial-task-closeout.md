# Đóng đầu ra local và đối soát các task PARTIAL

- Run `140503-319987-partial-task-closeout`, ngày07/12/2026, Asia/Ho_Chi_Minh; tạo bằng `src.reporting.new_report_run`.
- Phạm vi: LABEL-01 train70 export và đối soát tám task; chỉ local. Không mở router mới, không gọi project API hoặc thay tiêu chí fullcoverage.
- Kết luận: **đã khép đầu ra70 nhãn train hiện có**; dự án tổng thể chưa hoàn tất. [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Week02](../../templates/weeks/week02.md).

## Vì sao vẫn còn PARTIAL

Trước đợt này bảng task trộn việc kỹ thuật đã xong, lỗi lịch sử không thể đảo ngược và milestone đang thiếu đầu vào. Vì vậy PARTIAL không chỉ rõ công việc nào còn thực hiện được. Phiên trước đã ưu tiên router mới trong khi file nhãn của70câu đủ evidence chưa được xuất; đợt này xử lý đầu ra đó trước.

| Task | Quyết định theo bằng chứng | Phần chưa thể hoàn tất |
|---|---|---|
| ADMISSION-FIX | DONE implementation/QA offline | Live proof theo task PROVIDER-ATTESTATION riêng |
| QUOTA-PROOF | Local reference DONE; provider evidence BLOCKED | Framing/native input và current daily remaining/reset/pool/concurrent usage |
| FULL-RESPONSE-RUN train40 | FAIL_CLOSED; collection/review xong | Lỗi204/cap203HTTP giữ nguyên, không rerun để xóa lỗi |
| LABEL-01 | Xuất70train DONE; tổng thể PARTIAL | 2.925 IDs chưa có đủ triple responses |
| EDA-01-ROUTING | Train70/qualitative21 DONE; tổng thể PARTIAL | Fullcoverage labels và số ví dụ nhãn2/3 chưa đủ |
| DATA follow-up | BLOCKED_INPUT_EVIDENCE | Thiếu8ID mục tiêu và tài liệu scope/hash của review; source ambiguity chưa có evidence mới |
| BASELINE-01 | BLOCKED_HELDOUT_RESPONSES | Chưa có reviewed outputs cho493val/494test |
| NEXT32 | BLOCKED_BEFORE_DISPATCH | Vẫn theo gate/caps trước;2metadataHTTP đã dùng phải reconcile |

Không đổi PARTIAL thành DONE cho milestone chưa đạt. Thay trạng thái chỉ làm rõ scope/dependency đã xác minh; chưa thu thêm dữ liệu. [Dispositions kèm evidence/hash](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/task-dispositions.json).

## Công việc thực chạy

Dùng `scripts.make_labels` hiện có với pinned dataset, contract, scope70 và response-sources manifest/9review ledgers. Bật `--apply-source-reviews`, ghi output và summary mới không overwrite. Socket/requests bị chặn trong export/parity. Không dùng `--allow-incomplete`, không thay key/model/caps/gold hoặc dataset.

Đã xuất [labels-train70.jsonl](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/labels-train70.jsonl), SHA256 `bde0d7c9690e131a36644a7b086863243201b29e64230ec5ef0c91cf5387fda0`. **70rows/69groups/210targets/0unknown**, nhãn0/1/2/3 là35/34/1/0; nguồn MATH/ViGSM/ViMath/VNHSGE18/18/17/17; splittrain70. ID/gold giữ chuỗi, lineage và attribution giữ trong file. Dùng response observations đã pin để tính lại cả70nhãn và đối chiếu210targets; tất cả khớp. CLI xuất rồi notebook tái xuất vào thư mục tạm, so byte và summary đều khớp.

Giữ riêng **21 inherited findings/17IDs**, không có quyết định semantic mới hoặc review human/blind/independent. Đây là development export từ assistant review có sẵn; chưa phải full canonical labels2995. Coverage vẫn70/2995; còn1938train/493val/494test, tổng2925. [Export verification](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/export-verification.json) · [Summary/findings](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/labels-summary.json) · [CLI receipt](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/cli-execution.json).

## Kiểm chứng và giới hạn

[Notebook42](../../../notebooks/42_train70_label_export.ipynb) clean Run All **4code/0errors/4tables/1,889s**, CLI roundtrip dưới network deny, kernel shutdown đạt. Coordinator đã xem đầy đủ render bốn bảng/10preview `not_reviewed`/status matrix tám dòng; không clipping. [Notebook receipt](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/notebook-execution.json) · [Visual review](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/visual-review.json).

Helper kiểm ban đầu dùng `is True` trên NumPy boolean từ pandas pivot nên assert sai; sửa helper sang strict typecheck + bool conversion, output CLI không đổi. [Trace ban đầu](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/export-check-initial.json) giữ riêng. Đây là kiểm chéo của coordinator, không phải QA subagent/human độc lập.

**3265 protected files không đổi**, bao gồm dữ liệu và notebook cũ. **105 tested source pins không drift**; dùng lại fullsuite1.287PASS/14,01s của đợt R1-tree, không chạy lại runtime tests vì không sửa code/config/tests. [Protected check](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/protected-check.json). Kiểm documentation/link/diff/hash/readback cuối nằm trong [verification](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/verification.json).

## Tracking và Git

Đã cập nhật README/progress/next-steps, weeks01–03, plans metrics-labels/admission-fix/quota-proof, docs index/day index. Thêm Notebook42; output dữ liệu đặt trong ignored run folder. Giữ mọi thay đổi trước phiên; không sửa report lịch sử. Branch main và origin/main ở5010090; chỉ local, không stage/commit/push/merge. Project API/generation mới0; không đọc nội dung heldout để phân tích hoặc tune. Việc tiếp theo và điều kiện unblock đặt trong next-steps dùng chung.

Kiểm documentation/navigation cuối: **17PASS/0,22s**. Không lặp fullsuite hoặc kernel sau prose.
