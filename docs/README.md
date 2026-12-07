# Tài liệu project

**Tiến độ hiện hành:** DATA reconciliation, router simulator và question features đã hoàn tất trong phạm vi PREP; chưa huấn luyện router hoặc chạy heldout.


**Bàn giao mới nhất:** [Train70 qualitative examples](2026-12-07/reports/082648-380944-train70-qualitative-examples.md) — DONE21ví dụ,Notebook37/1.139tests/QA/visual đạt; chưa đến huấn luyện router.


**Bàn giao mới nhất:** [Train70 diagnostic — DONE có phạm vi](2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md);70train/69nhóm/210responses,Notebook36/QA/hash/visual đạt. EDA tổng thể PARTIAL; provider attestation vẫn BLOCKED_EXTERNAL_EVIDENCE.

**Publication mới nhất:** [GIT-06](2026-12-07/reports/102057-247763-git-pr-merge-closeout.md), DONE PR#8/merge`31e5c78`; 41 files, 1.208 tests PASS; GitHub báo không có CI checks.

**Kết quả mới nhất:** [PROVIDER-EVIDENCE](2026-12-06/reports/205920-193858-provider-evidence-probe.md) — 2GET/2×200, catalog/digest đã pin; generation0. Không nhận rate/resetheaders, NEXT32 còn BLOCKED_EXTERNAL_EVIDENCE; Notebook35/QA đạt, billed/quota unknown.


**Kết quả mới nhất:** [QUOTA-PROOF](2026-12-06/reports/200954-469378-quota-proof-evidence.md) — official120Blocalreference32input6855/28input5844;1094tests/Notebook34/QA/visualđạt. Consoleobservationskhôngchứngminhexactremaining/reset; realadmissionvẫnBLOCKED,0projectAPI/generation/claims,coverage70train.

**Kết quả mới nhất:** [ADMISSION-FIX](2026-12-06/reports/194342-295174-next-admission-fix.md) — launcher/validator vàQA offline đạt;5legacy+5QA gapsđóng/138targetedPASS/Notebook33cleanvisualPASS. TasktổngPARTIAL, cònrealquotaproof;NEXT32 vẫnBLOCKED,0API/generation/claims,coverage70train.

**Kết quả admission mới nhất:** [NEXT32](2026-12-06/reports/151710-062944-next32-live-admission.md) — BLOCKED trước dispatch; Free/limits/pricing/pins verified, quota input+output chưa chứng minh, launcher cũ5findings. Notebook32/visual/QA đạt;0projectAPI/generation, coverage70train. Task tiếp ADMISSION-FIX.

**Bàn giao preparation trước admission:** [NEXT-REFRESH](2026-12-06/reports/133014-213053-next32-grader-v3-refresh.md) — DONE offline:packet-v4/train32/grader-v3/9originaldecisionpins;940tests/Notebook31/native/probe/reviews/visual/hashPASS. Task tiếp NEXT32 live-gated;chưamodel/API mới.

## Kế hoạch và tiến độ dùng chung

Mở [docs/templates/README.md](templates/README.md) để xem kế hoạch, [tiến độ](templates/progress.md), [nhiệm vụ](templates/next-steps.md), [kế hoạch tổng thể](templates/project.md) và [tám tuần](templates/weeks/). **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả kết quả một phần/lỗi/bị chặn; không đợi cuối phiên.

**Publication hiện hành:** [GIT-06](2026-12-07/reports/102057-247763-git-pr-merge-closeout.md) — PR#8 đã merge vào `main`; local `main` đồng bộ `origin/main` ở `31e5c78`.

**Bàn giao guard trước packet:** [FULL-RESPONSE-AUX-GUARD/PREP](2026-12-06/reports/101744-973699-auxiliary-http-guard-prep.md) DONEoffline;831tests/Notebook28/CLI3probes/hash833/visualPASS. Task tiếp `FULL-RESPONSE-BUDGET/NEXT`, chưa launch.

**Checkpoint packet trước grader (packet-v2 nay superseded):** [FULL-RESPONSE-BUDGET/NEXT](2026-12-06/reports/104731-916406-next-response-budget-prep.md) — DONE preparation offline:packet-v2 train32/31groups,872tests/Notebook29/QAđạt;chưaliveadmitted. Grader follow-up đã có checkpoint mới phía trên; task tiếp là packetrefresh offline.

## Báo cáo những đợt đã chạy

| Ngày | Chỉ mục báo cáo |
|---|---|
| [2026-12-07](2026-12-07/README.md) | Nghiệm thu train70 routing diagnostic và đối soát tiến độ; không model/API mới |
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

**Kiểm tra trạng thái đầu phiên (06/12/2026), trước task guard:** [PROGRESS-CHECK](2026-12-06/reports/100516-850331-progress-next-task-check.md) — 70 train IDs audit READY, còn 2.925 IDs; 373 lượt so hash/365 file không lệch, sửa 3 mục tracking lỗi thời. Ưu tiên `FULL-RESPONSE-AUX-GUARD/PREP` vẫn TODO, chưa chạy task mới.

**Bàn giao execution mới nhất:** [FULL-RESPONSE-RUN — train40](2026-12-05/reports/150838-633639-full-response-train40.md):120completed/review120,new40/union70trainREADY;Notebook27/CLI/hash/visualđãkiểm. NativecapsPASS,auxiliary4/cap3FAIL1,total204/cap203HTTP. RAMmin8.65GiB/0stop;khôngproductionlabels/heldoutbaseline.
