# Báo cáo: Dọn cấu trúc templates và xác định task tiếp theo

- Ngày địa phương/UTC/run-id: 2026-12-05 / UTC không ghi trong marker chạy / `140942-802874-templates-cleanup`
- Task ID/tuần và phạm vi thực chạy: DOCS-04 / chung; gom tài liệu templates, đồng bộ trạng thái và kiểm task tiếp. Không chạy inference/model.
- Trạng thái theo bằng chứng: PASS cho bố cục/liên kết/hash sau kiểm cuối; task model kế tiếp vẫn TODO.
- Theo dõi chung: [progress](../../templates/progress.md) và [next-steps](../../templates/next-steps.md)

## Việc đã thực hiện và artifact

Giữ lại ngoài cùng đúng bốn file dùng chung: `README.md`, `project.md`, `progress.md`, `next-steps.md`. Chuyển 21 plan/task reference vào `plans/`, năm mẫu soạn thảo vào `forms/`, checklist grader vào `checklists/`. Tám checklist tuần, notes và history tiếp tục ở các thư mục riêng. Ba view hiện hành cũ được lưu đầy đủ trong `history/`; nội dung report/notebook được giữ, các liên kết tới file đã chuyển được rebase.

Task board cũ ghi nhiều việc chưa làm dù đã đạt, ví dụ Groq V2 qualification. Đã làm gọn thành task còn mở, ghi V2 pilot train30 là DONE riêng và giữ phần full dataset/labels/baseline ở TODO/PARTIAL.

Artifact audit: [session](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/session.json), [hashes before](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/before-hashes.json), [initial verification failure](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/verification-initial.json).

## Kết quả và kiểm chứng

Ngoài cùng `docs/templates/` còn 4 Markdown files. Tổng 27 file đã gom: 21 plans, 5 forms, 1 checklist. Bảo toàn thay đổi sẵn có; không reset, clean hoặc Git operation.

Lượt kiểm giữa chừng đầu tiên đạt 15/17 check và 2 FAIL: task board chưa nhắc lại report model V2 mới nhất, và ba link trỏ đến report DOCS-04 trước khi report được tạo. Sau khi tạo report, lượt tiếp đạt16/17; assertion test cũ còn đòi DATA-01 trên board hiện hành sau khi board được rút về task active. Giữ trace [`verification-initial.json`](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/verification-initial.json) và [`verification-second.json`](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/verification-second.json); sửa link và assertion. Kiểm cuối: **17 tests PASS/0.14s; 160 Markdown + 28 notebooks, 0 link hỏng; `git diff --check` PASS**.

Task ưu tiên kế tiếp là **`FULL-RESPONSE-BUDGET/PREP`**: offline pin batch tiếp trên train IDs chưa phủ, đối soát ID/question hash với 30 pilot IDs, ghi contract/reuse, cumulative request/token/USD reserve, deadline và resume/stop rule, rồi dry-run. Còn 1.978 train IDs chưa phủ cùng 493 val và 494 test; quota đã quan sát ngày 05/12 phải kiểm lại trước khi launch. Chuẩn bị chưa bao gồm generation. Sau PREP mới mở `FULL-RESPONSE-RUN`; labels thực, routing EDA và heldout baseline vẫn phụ thuộc coverage/review. [Task board](../../templates/next-steps.md#ưu-tiên-tiếp-theo).

## Lỗi, giới hạn và tác động đã quan sát

Pilot V2 chỉ chứng nhận scope 30 train IDs/tier. Review 30 joined rows là assistant context-aware final-only, không phải human/independent review; nhãn audit 0:16 / 1:14 chưa có lớp 2/3. Không được suy chất lượng full release, full response coverage hoặc kết quả heldout từ pilot. Quota/fee hiện hành cần xác minh trước một lượt cloud mới; billed fee chưa xác minh vẫn unknown/null.

## Checkpoint templates và Git

Đã cập nhật `docs/templates/README.md`, `progress.md`, `next-steps.md`, tuần01/02; thêm chỉ mục `plans/README.md` và `forms/README.md`; cập nhật `docs/WORKFLOW.md`, `AGENTS.md`, `docs/AGENT_TEAM.md`, test layout và đường dẫn trong report/notebook. [Index report ngày](../README.md) đã có mục DOCS-04. File/hash chi tiết: [xem audit](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/).

Bố cục ngoài cùng còn đúng4 file. Hash read-only đối chiếu 2.485 inputs trước/sau move: 2.485 khớp path mới, 0 mất;92 hash thay đổi ở docs/notebooks/instructions/layout test liên quan đến chuyển link/nội dung điều hướng; 0 thay đổi hash ngoài nhóm tài liệu. Xem [hash comparison](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/hash-comparison.json), [verification](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/verification.json) và [test output](../../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/tests-layout-final.txt). `git diff --check`: PASS. Chỉ local, không stage/commit/push/merge. Sau DOCS-04, task tiếp theo vẫn `FULL-RESPONSE-BUDGET/PREP`.
