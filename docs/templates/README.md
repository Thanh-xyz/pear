# Trung tâm kế hoạch và tiến độ

<!-- GIT04-BEGIN -->
**GIT-04 IN_PROGRESS:** người dùng đã yêu cầu push/merge trước, rồi làm `FULL-RESPONSE-AUX-GUARD/PREP`. Đã fetch; base `afc3412`, remote Thanh-xyz/pear, branch `codex/train40-handoff`. GitHub CLI ban đầu là account chỉ đọc; đã chọn credential có sẵn của Thanh-xyz và xác minh quyền push. Readiness PASS; contentcommit `8e1c3d0` đã push, PR [#6](https://github.com/Thanh-xyz/pear/pull/6) OPEN. GitHub báo0CI/statuschecks; không coi làCI PASS. Chưa merge; guard chưa bắt đầu. [Report](../2026-12-06/reports/101509-795851-git-train40-publish-merge.md).
<!-- GIT04-END -->

<!-- STATUS-CHECK-BEGIN -->
**Đối soát mới nhất — 06/12/2026:** 70 train IDs có đủ ba tầng và audit (3,49% train; 2,34% toàn dataset); còn 2.925 IDs. Kiểm 373 SHA256/365 file, 0 drift/missing; đã sửa 3 mục trạng thái lỗi thời. Tuần02 vẫn PARTIAL; ưu tiên `FULL-RESPONSE-AUX-GUARD/PREP` còn TODO, chưa triển khai/gọi model. [Report kiểm tra](../2026-12-06/reports/100516-850331-progress-next-task-check.md) · [Verification](../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json). Kết quả execution gần nhất vẫn là train40 bên dưới.
<!-- STATUS-CHECK-END -->

<!-- TRAIN40-HANDOFF-BEGIN -->
**Train40 đã đóng:** local19/40,flash39/40,pro40/40 đúng theo assistant final-only review;không human/independent. RAMmin8.65GiB/0stop. **Auxiliary budget FAIL1:** tổng204HTTP/cap203 doCLIheartbeat;native200HTTP/120generations đúng cap. [Report](../2026-12-05/reports/150838-633639-full-response-train40.md) · [Verification](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json).
<!-- TRAIN40-HANDOFF-END -->

Ngoài cùng chỉ giữ **4 file dùng chung**. Đọc [tiến độ](progress.md), rồi [task tiếp theo](next-steps.md); [project.md](project.md) là lộ trình tổng thể tám tuần.

| File / thư mục | Dùng khi nào |
|---|---|
| [progress.md](progress.md) | Kết quả và số liệu hiện hành đã xác minh |
| [next-steps.md](next-steps.md) | Task ID, thứ tự ưu tiên, điều kiện hoàn tất |
| [project.md](project.md) | Mục tiêu, phương pháp, lộ trình tổng thể |
| [plans/](plans/) | Plan chi tiết từng task; bắt đầu ở [plans/README.md](plans/README.md) |
| [weeks/](weeks/) | Tám checklist week01–week08 |
| [checklists/](checklists/) | Checklist chuyên môn, hiện có [grader pilot](checklists/grader-pilot-checklist.md) |
| [forms/](forms/) | Mẫu [plan](forms/plan.md), [report](forms/report.md), [day index](forms/day-index.md), [agent task](forms/agent-task.md), [agent result](forms/agent-result.md) |
| [notes/](notes/) | Tri thức, nguồn và provenance dùng chung |
| [history/](history/README.md) | Snapshot đã đóng; không dùng làm task board hiện hành |
| [Báo cáo đã chạy](../README.md) | Bằng chứng thực thi theo ngày |

**Hiện tại:** reviewed audit70trainIDs ở cả ba tầng,70assigned/0unknown;nhãn0:35/1:34/2:1. New40đã thu/rà đủ;budget phụ FAIL1HTTP. Full2.995,productionlabels,heldoutbaseline vàroutertraining chưa chạy. Xem [progress](progress.md).

**Task kế tiếp: `FULL-RESPONSE-AUX-GUARD/PREP`** — guard mọi auxiliaryHTTP rồi chuẩn bị packetremaining;không restart batch đã đóng. [Chi tiết](next-steps.md#ưu-tiên-tiếp-theo).

**Bàn giao mới nhất:** [FULL-RESPONSE-RUN — train40](../2026-12-05/reports/150838-633639-full-response-train40.md). Collection/review/auditDONE;nativecapsPASS,auxiliary4/cap3FAIL1. Notebook27/CLI/hash/visual đã kiểm;không generation thêm.

Sau **mỗi kết quả mới**, coordinator cập nhật `progress.md`, `next-steps.md` và tuần liên quan ngay, kể cả PARTIAL/FAIL/BLOCKED; không đợi cuối phiên. Subagent trả `templates_delta`; chỉ coordinator ghi tracking chung. Kết quả cũ chuyển vào `history/`, plan chi tiết vào `plans/`; thư mục ngày chỉ có README và reports. Làm local, commit/push/merge khi người dùng yêu cầu lại.
