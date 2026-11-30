# Tài liệu project

## Kế hoạch và tiến độ dùng chung

Mở [docs/templates/README.md](templates/README.md) để xem kế hoạch, [tiến độ](templates/progress.md), [nhiệm vụ](templates/next-steps.md), [kế hoạch tổng thể](templates/project.md) và [tám tuần](templates/weeks/). **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả kết quả một phần/lỗi/bị chặn; không đợi cuối phiên.

## Báo cáo những đợt đã chạy

| Ngày | Chỉ mục báo cáo |
|---|---|
| [2026-11-29](2026-11-29/README.md) | Audit, snapshot, agent config và normalization đã thực hiện |
| [2026-11-30](2026-11-30/README.md) | Review gold, probe API, dịch900 MATH,QA120+8+2 vàDATA-05 gold28/900 |

Thư mục ngày chỉ giữ `reports/` và README liệt kê kết quả thực thi; không chứa plan/progress/notes chung. Report tự động dùng `src.reporting.new_report_run`; artifact dữ liệu vẫn ở data/processed/audits theo ngày/run-id.

## Quy chuẩn

- [WORKFLOW v2](WORKFLOW.md) · [AGENTS](../AGENTS.md) · [Bộ subagent và ownership](AGENT_TEAM.md)
- [Mẫu plan](templates/plan.md) · [Mẫu report](templates/report.md) · [Mẫu day index](templates/day-index.md)

**Bàn giao gần nhất:** [134215-339462-math-gold-review](2026-11-30/reports/134215-339462-math-gold-review.md).
