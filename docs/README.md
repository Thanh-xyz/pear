# Tài liệu project

## Kế hoạch và tiến độ dùng chung

Mở [docs/templates/README.md](templates/README.md) để xem kế hoạch, [tiến độ](templates/progress.md), [nhiệm vụ](templates/next-steps.md), [kế hoạch tổng thể](templates/project.md) và [tám tuần](templates/weeks/). **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả kết quả một phần/lỗi/bị chặn; không đợi cuối phiên.

## Báo cáo những đợt đã chạy

| Ngày | Chỉ mục báo cáo |
|---|---|
| [2026-11-29](2026-11-29/README.md) | Audit, snapshot, agent config và normalization đã thực hiện |
| [2026-11-30](2026-11-30/README.md) | Review gold, QA dữ liệu, DATA release2.996/MATH900 và checkpoint đối soát review độc lập |
| [2026-12-01](2026-12-01/README.md) | DATA-02: VNHSGE, adjudication và review questions-first ViMathQA; VN coverage complete |
| [2026-12-02](2026-12-02/README.md) | DATA-REGISTRY-V2 local handoff;relatedwork vàmodel/pilot preparation |
| [2026-12-03](2026-12-03/README.md) | EDA/baseline/graderprep vàlocalmicrobatch6responses thật |
| [2026-12-05](2026-12-05/README.md) | Provider/free integration, pilot V2 30/tier và dọn templates |

Thư mục ngày chỉ giữ `reports/` và README liệt kê kết quả thực thi; không chứa plan/progress/notes chung. Report tự động dùng `src.reporting.new_report_run`; artifact dữ liệu vẫn ở data/processed/audits theo ngày/run-id.

## Quy chuẩn

- [WORKFLOW v2](WORKFLOW.md) · [AGENTS](../AGENTS.md) · [Bộ subagent và ownership](AGENT_TEAM.md)
- [Mẫu plan](templates/forms/plan.md) · [Mẫu report](templates/forms/report.md) · [Mẫu day index](templates/forms/day-index.md)

**Đợt hiện hành:** [{run}](2026-12-05/reports/143913-952435-git-pr-merge.md) — full suite 775 PASS, PR/merge đang tiến hành. **Bàn giao tài liệu:** [140942-802874-templates-cleanup](2026-12-05/reports/140942-802874-templates-cleanup.md). **Checkpoint model gần nhất:** [110654-731957-groq-v2-qualification27](2026-12-05/reports/110654-731957-groq-v2-qualification27.md). V2 pilot30 train IDs/tier valid; full 2.995/heldout baseline/training chưa chạy.
