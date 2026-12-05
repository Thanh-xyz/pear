# Báo cáo: tập trung kế hoạch và tiến độ trong templates

- Ngày: 2026-11-30, Asia/Ho_Chi_Minh; run-id `101222-578497-central-templates-workflow` do `src.reporting.new_report_run` sinh.
- Yêu cầu đã thực hiện: kế hoạch/tiến độ/nhiệm vụ/checklist tuần/notes dùng chung ở templates; thư mục ngày chỉ report. **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả partial/fail/blocked và kết quả subagent.
- Trạng thái: **PASS di chuyển/điều hướng, policy và kiểm tĩnh; không phát sinh dữ liệu/model/inference mới**.
- Theo dõi chung: [dashboard](../../templates/README.md) · [progress](../../templates/progress.md) · [next-steps](../../templates/next-steps.md) · [8 tuần](../../templates/weeks/).

## Việc đã thực hiện

1. Chuyển **19 tài liệu** ra khỏi thư mục ngày; giữ đủ8kế hoạch tuần. Tạo dashboard/tiến độ/task ổn định trong templates, bản lưu cũ trong history; 9snapshot kiểm giữ nguyên nội dung ngoài marker lịch sử và link di chuyển.
2. Giữ ngày29/30 chỉ có README liệt kê những report thực chạy và reports/. Không tạo file progress/plan hoặc forwarding stub trong thư mục ngày.
3. Cập nhật live checklist tuần1/2 theo bằng chứng có sẵn; tuần1 còn PARTIAL, tuần2 chưa đủ điều kiện chạy dài, tuần3–8 TODO. Giữ mục tiêu/lịch gốc, không tích xong theo ngày. Giữ trạng thái dữ liệu/dịch20/900 thay vì báo hoàn tất900.
4. Ghi WORKFLOWv2 và AGENTS: bắt đầu bằng dashboard/progress/task/tuần, cập nhật ngay sau từng kết quả, không chờ cuối tuần/cuối phiên; trước bàn giao đối chiếu trạng thái/bằng chứng/link report.
5. Cập nhật **8 role** trong .codex/agents/: đọc chung templates trước làm; mỗi kết quả gửi templates_delta với task/tuần/trước-sau/đạt-chưa đạt/số liệu/bằng chứng/hash. Coordinator kiểm và cập nhật ngay, một writer cho tracking chung; reviewer vẫn read-only.
6. Đồng bộ mẫu plan/report/day-index/agent-task/agent-result và AGENT_TEAM; notes chung chỉ ở templates/notes. Report mới chỉ ghi kết quả thực chạy/kiểm chứng/giới hạn, không duy trì backlog riêng.
7. Thêm tests/test_documentation_layout.py để kiểm8tuần, ngày report-only, link local, mọi role có context/delta và cả3view chung trỏ report mới nhất. Test sẽ FAIL nếu có report mới mà bảng tracking vẫn chưa cập nhật liên kết.
8. Sửa local link trong tài liệu và markdown notebook theo vị trí mới; không đổi code/output notebook hoặc nội dung số liệu/kết luận của báo cáo lịch sử.

## Bảng di chuyển

| Vị trí trước | Vị trí hiện tại |
|---|---|
| `docs/2026-11-29/plans/next-steps.md` | [docs/templates/history/next-steps-2026-11-29.md](../../templates/history/next-steps-2026-11-29.md) |
| `docs/2026-11-29/plans/project.md` | [docs/templates/project.md](../../templates/project.md) |
| `docs/2026-11-29/plans/data-pipeline.md` | [docs/templates/data-pipeline.md](../../templates/plans/data-pipeline.md) |
| `docs/2026-11-29/plans/snapshot-normalization.md` | [docs/templates/history/snapshot-normalization.md](../../templates/history/snapshot-normalization.md) |
| `docs/2026-11-29/plans/session-docs-models.md` | [docs/templates/history/session-docs-models.md](../../templates/history/session-docs-models.md) |
| `docs/2026-11-29/plans/specialized-agents.md` | [docs/templates/history/specialized-agents.md](../../templates/history/specialized-agents.md) |
| `docs/2026-11-29/plans/source-snapshots.md` | [docs/templates/history/source-snapshots.md](../../templates/history/source-snapshots.md) |
| `docs/2026-11-29/plans/weeks/week06.md` | [docs/templates/weeks/week06.md](../../templates/weeks/week06.md) |
| `docs/2026-11-29/plans/weeks/week03.md` | [docs/templates/weeks/week03.md](../../templates/weeks/week03.md) |
| `docs/2026-11-29/plans/weeks/week04.md` | [docs/templates/weeks/week04.md](../../templates/weeks/week04.md) |
| `docs/2026-11-29/plans/weeks/week02.md` | [docs/templates/weeks/week02.md](../../templates/weeks/week02.md) |
| `docs/2026-11-29/plans/weeks/week05.md` | [docs/templates/weeks/week05.md](../../templates/weeks/week05.md) |
| `docs/2026-11-29/plans/weeks/week07.md` | [docs/templates/weeks/week07.md](../../templates/weeks/week07.md) |
| `docs/2026-11-29/plans/weeks/week08.md` | [docs/templates/weeks/week08.md](../../templates/weeks/week08.md) |
| `docs/2026-11-29/plans/weeks/week01.md` | [docs/templates/weeks/week01.md](../../templates/weeks/week01.md) |
| `docs/2026-11-30/plans/next-steps.md` | [docs/templates/next-steps.md](../../templates/next-steps.md) |
| `docs/2026-11-29/progress.md` | [docs/templates/history/progress-2026-11-29.md](../../templates/history/progress-2026-11-29.md) |
| `docs/2026-11-30/progress.md` | [docs/templates/history/progress-2026-11-30.md](../../templates/history/progress-2026-11-30.md) |
| `docs/2026-11-29/notes/source-provenance.md` | [docs/templates/notes/source-provenance.md](../../templates/notes/source-provenance.md) |

Ngoài các file đã chuyển, lưu nguyên snapshot next-steps30/11 và data-pipeline29/11 trong history trước khi viết view hiện hành gọn hơn. Các file history có nhãn lịch sử và trỏ về progress/task đang hoạt động; không tạo bản trạng thái sống thứ hai.

## Kiểm chứng thực chạy

- `.venv/bin/python -m pytest -q tests/test_documentation_layout.py tests/test_agent_config.py tests/test_reporting.py`: **61 passed / 0,15 giây** ở lượt cuối sau cập nhật checklist tuần; lượt trước 61passed/0,14giây. Không chạy lại pipeline hoặc toàn bộ suite305 chỉ vì đổi prose.
- `.venv/bin/python -m scripts.check_agents --json`: **PASS 8 role**, concurrency3/depth1; static_config_only, runtime_verified=false. Không tuyên bố client đã reload instructions hoặc subagent đã chạy thật.
- **108 file protected** hash trước/sau không đổi: raw, mọi dataset version/legacy, config dữ liệu/model/correction, source/scripts, các test cũ và registry .codex/config.toml. Role chỉ đổi developer_instructions, metadata/features/model/provider/quyền/registration giữ nguyên.
- Đối chiếu **14 report lịch sử**: đúng nội dung trước sau phép sửa local link; **9** file có link được cập nhật, không viết lại kết quả đo. Giữ9snapshot cũ có trace.
- Kiểm tất cả notebook: code cell/output/metadata giữ nguyên; **4 notebook** đổi markdown link và do đó đổi file hash. Không rerun notebook/ghi lại output đo cũ.

| Notebook | Chỉ đổi link điều hướng | SHA-256 sau di chuyển |
|---|---|---|
| `notebooks/00_data_quality.ipynb` | False | `635c00a0be48e228f5d868fe7ab06643bb68e4de3360004f8f6df9afae7a5f47` |
| `notebooks/00_source_snapshots.ipynb` | True | `ca9594e08e759f34b8d9126e0269023d69c937439e79f5aa041da93d31f0108b` |
| `notebooks/01_snapshot_preparation.ipynb` | True | `b3af03924afbf50d7f638f25c8dd05a5361caf613c80088f304f9cf50b5b9c94` |
| `notebooks/02_gold_math_preparation.ipynb` | True | `9eb6a552ad3c14cfc88907b4b96e52bd2257cfcfe2cf8befa11bbb81655a14d1` |
| `notebooks/03_math_translation_review.ipynb` | True | `43776bf024600724d8db187d8665979b69902d9991a0e912db75a5690a6373a1` |

- Hash notebook trong report cũ là hash tại thời điểm report đó; bảng trên ghi hash mới sau sửa link, không thay thế kết quả Run All lịch sử.
- Kiểm link/Git cuối: 310 local link targets tồn tại, git diff --check PASS; hash 108 protected file giữ nguyên.
- [Baseline](../../../data/processed/audits/2026-11-30/101222-578497-central-templates-workflow/baseline.json) · [Mapping/markdown changes](../../../data/processed/audits/2026-11-30/101222-578497-central-templates-workflow/migration.json) · [Handoff checks](../../../data/processed/audits/2026-11-30/101222-578497-central-templates-workflow/handoff-checks.json).

## Checkpoint templates và Git

Coordinator đã cập nhật DOCS-01/02/03 thành DONE trong progress và next-steps, ghi kết quả test/static/hash và liên kết report này ở cả3view; checklist tuần1/2 đã phản ánh kết quả thực có. Mỗi kết quả về sau, kể cả không đạt hoặc kết quả subagent, phải cập nhật templates ngay.

File chính: AGENTS.md, docs/WORKFLOW.md, docs/AGENT_TEAM.md, templates/ và8role .toml, root/daily README, markdown navigation của4notebook và test policy mới. Dữ liệu giữ nguyên2.116câu; MATH20/900,còn880; không thêm API call, không lấy key/token hoặc model response.

Giữ thay đổi có sẵn trên `docs/data-pipeline-plan`; chỉ local, không stage/commit/push/merge. Đây là cập nhật quy chuẩn/tài liệu, không chứng nhận workload runtime hoặc chất lượng dữ liệu/model toàn bộ.
