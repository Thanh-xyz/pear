# Báo cáo: Kiểm tra tiến độ và task tiếp theo

- Ngày địa phương: 2026-12-06T10:07:41.114589+07:00 · UTC: 2026-12-06T03:07:41.114589+00:00.
- Run ID: `100516-850331-progress-next-task-check`, tạo bằng `src.reporting.new_report_run`.
- Task ID/tuần: `PROGRESS-CHECK` / tuần02; chỉ đối soát trạng thái và đồng bộ tracking.
- Kết quả: **PASS đối soát; tuần01/02 vẫn PARTIAL, tuần03–08 TODO.** Task kỹ thuật kế tiếp chưa triển khai.
- Theo dõi chung: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [week02](../../templates/weeks/week02.md).

## Việc thực chạy và bằng chứng

Đọc AGENTS/WORKFLOW, docs index, dashboard/progress/next-steps, checklist tuần01/02/03, kế hoạch tổng thể và plan full-response-budget; đối chiếu report execution train40 mới nhất ngày 05/12/2026. Dùng `.venv/bin/python` và pandas đọc dataset/9 raw sources; giữ ID và gold dạng chuỗi. Đọc lại summary readiness, budget reconciliation và kiểm SHA256 file, không gọi endpoint hay model.

Dataset `150506-226498-data-registry-v2`: **2.995 câu / 2.932 nhóm**, train/val/test **2.008 / 493 / 494**. Theo nguồn: MATH900, ViGSM8K1.000, ViMathQA900, VNHSGE195. Group split leakage0 theo kiểm cấu trúc, không phải chứng nhận chất lượng toán học.

- Dataset SHA256: `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`.
- Manifest SHA256: `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.
- [Status artifact](../../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/status-check.json).
- [Hash comparisons](../../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/hash-checks.json).
- [Final verification](../../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json).

## Tiến độ đã đối soát

| Hạng mục | Kết quả và giới hạn |
|---|---|
| Dataset V2 | Release local đã có, 2.995 câu; DATA follow-up/hồ sơ review vẫn PARTIAL |
| Pilot30 + train40 | 70 train IDs, 9 physical sources; local/flash/pro đều có70 response, không trùng ID trong từng tầng |
| Audit reviewed | 70 assigned / 0 unknown; nhãn0:35 / 1:34 / 2:1; MATH18 / ViGSM8K18 / ViMathQA17 / VNHSGE17 |
| Coverage | 70/2.008 = 3,49% train; 70/2.995 = 2,34% toàn dataset; không phải tỷ lệ hoàn tất toàn project |
| Còn thiếu coverage ba tầng | **2.925 IDs = 1.938 train + 493 val + 494 test** |
| Train40 | 120 completed, local19/40, flash39/40, pro40/40 đúng theo assistant final-only review trước đó |
| Budget train40 | Native120generations/200HTTP đúng cap; auxiliary4/cap3, tổng204/cap203: **FAIL1 HTTP**, giữ nguyên actual/receipt |
| Chưa đạt | Full response coverage, production labels, routing EDA, heldout baseline và router training |

Review70 là audit development có provenance từ đợt trước, không human/independent/blind review; hôm nay không review mới hoặc thay gold. Không suy accuracy/phân bố nhãn toàn bộ từ70 câu. `labels.jsonl` production chưa được viết theo artifact, không biến readiness thành production output. Val/test tiếp tục giữ ngoài chỉnh prompt/model/caps.

## Phát hiện tracking và điều chỉnh

Có **3 findings trạng thái** trên **2 file** (không phải data findings):

1. `progress.md` còn ghi chưa thu batch40 trong bảng tuần02; sửa thành collection/review/audit đã hoàn tất trong scope40.
2. `progress.md` còn remaining2.965/1.978train theo pilot30; sửa thành2.925/1.938train sau union70.
3. `week02.md` còn đặt `FULL-RESPONSE-RUN` là task tiếp; sửa thành `FULL-RESPONSE-AUX-GUARD/PREP`.

Thứ tự ưu tiên trong next-steps được giữ: auxiliary guard offline → packet bounded mới → grader follow-up → coverage/production labels/EDA/baseline theo protocol. Guard phải đếm từng dispatch trước khi gửi (gồm HEAD+GET), có mock cap exhaustion/accounting; không cần gọi model để kiểm. Nội dung nhiệm vụ chỉ duy trì ở [task board](../../templates/next-steps.md#ưu-tiên-tiếp-theo), chưa thực thi trong đợt kiểm tra này.

## Kiểm chứng và giới hạn

SHA256 read-only: **373 lượt so sánh / 365 file duy nhất, 0 drift / 0 missing**; gồm346 protected inputs từ train40, dataset/manifest,9raw,9review ledgers,3receipts,report cũ,Notebook27 và2PNG. Đã đối chiếu tậpID của9sources vớimanifest và scope70; group leakage0 trên dataset hiện hành.

Không pytest hoặc notebook Run All mới vì chỉ sửa tài liệu. 795testsPASS/Notebook27PASS là bằng chứng đợt trước, không phải kết quả thực chạy hôm nay. Không gọi model/API, không sửa raw/gold/config/code/notebook hoặc tạo nhãn; không xác minh quota/billing hiện tại và không fetch Git. Kết quả link/diff/read-back và hash cuối nằm trong final verification.

## Checkpoint templates và Git

Đã cập nhật dashboard/progress/next-steps/week02 và docs/day index; `PROGRESS-CHECK` DONE, trạng thái milestone không nâng. Tuần01 và tuần03 không thay checklist vì không có kết quả triển khai mới. Execution report cũ giữ nguyên; thêm report kiểm tra mới thay vì ghi đè.

7 file Markdown được ghi trong đợt này: docs/README.md; docs/templates/README.md, progress.md, next-steps.md, weeks/week02.md; docs/2026-12-06/README.md; report này. Artifact kiểm chứng ở data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/.

Git trước kiểm: `main`, HEAD và `origin/main` cached cùng `afc341266862baff527ff2b51ccc24751d6981c9`; có16path thay đổi sẵn (8modified/8untracked), được bảo toàn. Chỉ local, không stage/commit/push/merge. Git cached không khẳng định remote đã được kiểm online hôm nay.
