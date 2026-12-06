# Tài liệu project

## Kế hoạch và tiến độ dùng chung

Mở [docs/templates/README.md](templates/README.md) để xem kế hoạch, [tiến độ](templates/progress.md), [nhiệm vụ](templates/next-steps.md), [kế hoạch tổng thể](templates/project.md) và [tám tuần](templates/weeks/). **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả kết quả một phần/lỗi/bị chặn; không đợi cuối phiên.

**Publication hiện hành:** [GIT-04](2026-12-06/reports/101509-795851-git-train40-publish-merge.md) — IN_PROGRESS; guard chưa triển khai.

## Báo cáo những đợt đã chạy

| Ngày | Chỉ mục báo cáo |
|---|---|
| [2026-11-29](2026-11-29/README.md) | Audit, snapshot, agent config và normalization đã thực hiện |
| [2026-11-30](2026-11-30/README.md) | Review gold, QA dữ liệu, DATA release2.996/MATH900 và checkpoint đối soát review độc lập |
| [2026-12-01](2026-12-01/README.md) | DATA-02: VNHSGE, adjudication và review questions-first ViMathQA; VN coverage complete |
| [2026-12-02](2026-12-02/README.md) | DATA-REGISTRY-V2 local handoff;relatedwork vàmodel/pilot preparation |
| [2026-12-03](2026-12-03/README.md) | EDA/baseline/graderprep vàlocalmicrobatch6responses thật |
| [2026-12-05](2026-12-05/README.md) | Provider/free integration, pilot V2 30/tier và dọn templates |
| [2026-12-06](2026-12-06/README.md) | Đối soát tiến độ/coverage và xác định task kế tiếp; chưa chạy model mới |

Thư mục ngày chỉ giữ `reports/` và README liệt kê kết quả thực thi; không chứa plan/progress/notes chung. Report tự động dùng `src.reporting.new_report_run`; artifact dữ liệu vẫn ở data/processed/audits theo ngày/run-id.

## Quy chuẩn

- [WORKFLOW v2](WORKFLOW.md) · [AGENTS](../AGENTS.md) · [Bộ subagent và ownership](AGENT_TEAM.md)
- [Mẫu plan](templates/forms/plan.md) · [Mẫu report](templates/forms/report.md) · [Mẫu day index](templates/forms/day-index.md)

**Kiểm tra trạng thái mới nhất (06/12/2026):** [PROGRESS-CHECK](2026-12-06/reports/100516-850331-progress-next-task-check.md) — 70 train IDs audit READY, còn 2.925 IDs; 373 lượt so hash/365 file không lệch, sửa 3 mục tracking lỗi thời. Ưu tiên `FULL-RESPONSE-AUX-GUARD/PREP` vẫn TODO, chưa chạy task mới.

**Bàn giao execution mới nhất:** [FULL-RESPONSE-RUN — train40](2026-12-05/reports/150838-633639-full-response-train40.md):120completed/review120,new40/union70trainREADY;Notebook27/CLI/hash/visualđãkiểm. NativecapsPASS,auxiliary4/cap3FAIL1,total204/cap203HTTP. RAMmin8.65GiB/0stop;khôngproductionlabels/heldoutbaseline.
