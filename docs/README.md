# Tài liệu project

**Kết quả hiện hành 08/12:** [Tiếp tục thu nhãn](2026-12-08/reports/133752-495347-label-collection-continuation.md) — **113/2.995 nhãn / 2.882 unknown**; thêm24responses/8trainIDs/41HTTPđều200. Ledger141complete/243HTTP/8.634pending, khôngblock/cooldown;Notebook47/CLI/integrityđạt. R2/R3chờLABEL; chỉlocal.

**Bàn giao trước (07/12):** [Unsent reconciliation và live resume](2026-12-07/reports/221656-958167-unsent-reconciliation.md) — recovery DONE scoped;23responses mới, **106/2.995 nhãn /2.889unknown**, khôngblock/cooldown. Notebook46/CLI/independent actual và saved-output QA đạt; fullsuite1.384PASS/1legacyinventoryFAIL được giữ rõ.

**Mốc trước recovery:** [Đối soát và tiếp tục LABEL](2026-12-07/reports/213521-162283-label-collection-resume.md): **99/2.995 nhãn**, thêm19responses; independent actualQA và Notebook45/CLI parity đạt. Dừng đúng guard tại metadataGET trước generation, không quan sát429; ưu tiên durable reconciliation trước resume.

**Mốc triển khai collector trước:** [Resumable collection](2026-12-07/reports/145609-780789-resumable-label-collection.md) — runner/CLI/Notebook44 và live acceptance DONE; đã thu27responses mới/47HTTPall200, nhãn70→79/2.995; full goal còn2.916IDs/8.748slots. 1.351tests và QA đạt; tiếp tục cùng job, chưa chuyển router.

**Chẩn đoán mới nhất:** [LABEL runner blocker](2026-12-07/reports/143733-169579-labeling-blocker-diagnosis.md) —guard đangchặn trướcdispatch do yêu cầuproof; chưaphảiGroqbáohếtquota. Đây là chẩn đoán trước khi sửa; collector đã triển khai/chạy thật theo kết quả mới nhất phía trên.

**Ưu tiên mới nhất:** [LABEL toàn bộ trước router](2026-12-07/reports/141759-054742-full-dataset-labels.md) —đã xuấtbảng2995IDs;70nhãn thực/2925null. Cần8775responses trước khi gánđủ; task vẫnPARTIAL/BLOCKED, không cóinference mới.

**Kết quả mới nhất:** [Đóng output local và đối soát PARTIAL](2026-12-07/reports/140503-319987-partial-task-closeout.md) —70nhãn train đã xuất/kiểm, Notebook42 đạt. Tám task đã đối soát: launcher implementation xong; quota/DATA/heldout bị chặn cụ thể; LABEL/EDA tổng thể còn thiếu2925IDs responses.

**Tiến độ hiện hành:** R1 fixed rules và R1-tree đã DONE trong phạm vi train70. Tree GroupKFold diagnostic50/70 vs Flash67/70;1.287tests,Notebook41 vàQAđạt. Coverage70/2.008train;providerattestation vẫnblocked, chưaheldout.

**Task mới nhất:** [R1 tree closeout — DONE scoped](2026-12-07/reports/134616-563024-r1-tree-development-closeout.md) —63/70 in-sample,50/70 GroupOOF, modeledcost$0.00630466. [R1 fixed-rule report](2026-12-07/reports/105225-838134-r1-rule-development.md) —61/70. Bướcoffline tiếp R2;khôngprojectAPI mới.

**Publication mới nhất:** [GIT-06](2026-12-07/reports/102057-247763-git-pr-merge-closeout.md), PR#8 đã merge `31e5c78`; publication giữ nguyên, R1 changes hiện chỉ local.

**Bàn giao trước:** [Train70 qualitative examples](2026-12-07/reports/082648-380944-train70-qualitative-examples.md) · [Train70 diagnostic](2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md) · [DATA reconciliation](2026-12-07/reports/084327-005290-data-open-items-reconciliation.md) · [Router simulator PREP](2026-12-07/reports/084327-005618-router-simulator-preparation.md) · [Question features PREP](2026-12-07/reports/084327-005863-question-features-preparation.md).

## Kế hoạch và tiến độ dùng chung

Mở [docs/templates/README.md](templates/README.md) để xem kế hoạch, [tiến độ](templates/progress.md), [nhiệm vụ](templates/next-steps.md), [kế hoạch tổng thể](templates/project.md) và [tám tuần](templates/weeks/). **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả kết quả một phần/lỗi/bị chặn; không đợi cuối phiên.

**Publication hiện hành:** [GIT-06](2026-12-07/reports/102057-247763-git-pr-merge-closeout.md) — PR#8 đã merge vào `main`; local `main` hiện đồng bộ `origin/main` ở `5010090` (docs commit sau merge; kiểm lại trong closeout R1-tree).

**Bàn giao guard trước packet:** [FULL-RESPONSE-AUX-GUARD/PREP](2026-12-06/reports/101744-973699-auxiliary-http-guard-prep.md) DONEoffline;831tests/Notebook28/CLI3probes/hash833/visualPASS. Task tiếp `FULL-RESPONSE-BUDGET/NEXT`, chưa launch.

**Checkpoint packet trước grader (packet-v2 nay superseded):** [FULL-RESPONSE-BUDGET/NEXT](2026-12-06/reports/104731-916406-next-response-budget-prep.md) — DONE preparation offline:packet-v2 train32/31groups,872tests/Notebook29/QAđạt;chưaliveadmitted. Grader follow-up đã có checkpoint mới phía trên; task tiếp là packetrefresh offline.

## Báo cáo những đợt đã chạy

| Ngày | Chỉ mục báo cáo |
|---|---|
| [2026-12-18](2026-12-18/README.md) | Smoke test `agy -p` headless làm worker: exit 0, 12,5 s, `--json-schema` đúng, `--sandbox` không ghi file, **cache_read 68%** (khác HMS 0%) |
| [2026-12-15](2026-12-15/README.md) | Sự cố 3,27M token/1 câu hỏi: HMS không có cache + 68 bước + AGENTS.md buộc đọc hết → sửa còn 56k token (−98%) · Kiểm tích hợp điều phối HMS ↔ worker OpenCode: 3 subagent song song PASS 3/3, 30 test PASS — còn 3 lỗ hổng hợp đồng |
| [2026-12-14](2026-12-14/README.md) | Test giới hạn luồng điều phối DeepSeek HMS: 2 subagent song song, 3 worker PASS 3/3, ngưỡng file ~600 KiB bị cắt im lặng · Luồng điều phối OpenCode (28→30 test) · Thử DeepSeek V4.1 Flash Free qua HMS |
| [2026-12-13](2026-12-13/README.md) | Merge **PR #13** (`0d9b651`) & **PR #14** (`09586f9`), mở **PR #15** + `LABEL-01` chunks 51–95 (**698/2.995 nhãn**, `2.251` complete, `manual_blocked: false`, 0 task nền) + trọn bộ khung offline Tuần 4–8 + `scripts/run_heldout_eval.py` + `src/collection_cloud_defer.py` + Clean Run All `notebooks/03_error_analysis.ipynb` & `04_ablation.ipynb` (`train532`, `0 val/test`, **415/415 targeted pytest PASS** trên 19 suites, `check_repo_readiness` PASS / `0` secret) |
| [2026-12-12](2026-12-12/README.md) | R2 `pyvi` ablation & xuất `models/*.joblib` (`train394`, QA PASS) + `LABEL-01` chunks 46–48 (**413/2.995 nhãn**, dừng fail-closed ở chunk 48) |
| [2026-12-10](2026-12-10/README.md) | Checkpoint LABEL-01 chunks 19–31 (**314/2.995 nhãn**) & 2 chặn trước chunk 32 |
| [2026-12-09](2026-12-09/README.md) | Thiết lập điều phối Antigravity CLI Coordinator + External Codex-API Workers & thu nhãn chunks 19–31 |
| [2026-12-08](2026-12-08/README.md) | Tiếp tục thu nhãn:113/2.995;Notebook47 và audit |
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
