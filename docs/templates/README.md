# Trung tâm kế hoạch và tiến độ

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

**Hiện tại:** pilot V2 đủ 30 câu train ở cả ba tầng; reviewed audit 30 assigned / 0 unknown, nhãn 0:16 / 1:14. Full 2.995 câu, production labels, heldout baseline và router training chưa chạy. Chi tiết và giới hạn ở [progress](progress.md).

**Task kế tiếp: `FULL-RESPONSE-BUDGET/PREP`** — chuẩn bị batch train mở rộng có ID/hash, quota, request/token/USD reserve và deadline; chưa có packet/caps được chốt. Không lặp pilot30 đã đạt. Xem [tiêu chí cụ thể](next-steps.md#ưu-tiên-tiếp-theo).

**Đợt hiện hành:** [GIT-03 — 143913-952435-git-pr-merge](../2026-12-05/reports/143913-952435-git-pr-merge.md). **Bàn giao tài liệu:** [DOCS-04 — 140942-802874-templates-cleanup](../2026-12-05/reports/140942-802874-templates-cleanup.md). [Bàn giao model gần nhất](../2026-12-05/reports/110654-731957-groq-v2-qualification27.md).

Sau **mỗi kết quả mới**, coordinator cập nhật `progress.md`, `next-steps.md` và tuần liên quan ngay, kể cả PARTIAL/FAIL/BLOCKED; không đợi cuối phiên. Subagent trả `templates_delta`; chỉ coordinator ghi tracking chung. Kết quả cũ chuyển vào `history/`, plan chi tiết vào `plans/`; thư mục ngày chỉ có README và reports. Làm local, commit/push/merge khi người dùng yêu cầu lại.
