# Tiến độ project

<!-- AGY-WORKER-COORD-BEGIN -->
**`LABEL-01` chunks 51–53 DONE sạch (`438/2.995` nhãn, `manual_blocked: false`, 0 task nền); `EDA-01-ROUTING/TRAIN-DIAGNOSTIC-AND-BASELINES` DONE scoped `train419` (176/176 targeted pytest PASS), 13/12/2026.** (1) Đã gỡ chặn chunk 50 (`recover-chunk50-6ccf7f00.json`, `proposal_sha256: fe1c4b91...`) và chạy xong sạch **chunks 51–53 (`3/3 rc=0`, `444,4s / 473,0s / 460,1s`, +71 responses / +19 nhãn)**: đạt **438/2.995 nhãn** (`0: 236 / 1: 196 / 2: 5 / 3: 1`, `2.557 unknown`, `1.301` complete / `1` `deferred_local_http_500` / `7.473` pending, `109 findings`, `http: 2240`, snapshot `a26e9eaf...`, `label_sha256: cf8568f4bb50...`, `worker_reaped=true`, `0` task nền); sẵn sàng chạy tiếp từ chunk 54 trong khung `free-plan-20261212.json` (hạn `21:50+07` ngày 13/12). (2) Chạy `scripts/audit_eda_and_baselines_diagnostic.py` trên **419 nhãn `train` / 409 nhóm** (`0 val/test`, `diagnostic_only=true`, `modeled_non_billed`): `local_ok_pro_wrong = 2/419 (0,48%)`, `B0 53,46% ($0)` / `B1 97,85% ($0,08060)` / `B2 99,05% ($0,16718)` / `B* Oracle 99,76% ($0,04800)` — Oracle tiết kiệm tối đa **71,29%** modeled cost so với B2; xuất 6 CSV + 4 PNG + `qualitative_sample_not_reviewed.jsonl` tại `data/processed/audits/2026-12-13/eda-routing-train419/`. (3) Lưu ý test: 176/176 targeted pytest PASS; `test_documentation_layout.py` còn 1 lỗi link cũ từ 08/12 ở `notebooks/48`; full pytest trên Python 3.14 = 1.505 PASS / 75 FAIL do thiếu thư viện `.venv` 3.10 cũ (`sympy`, `google-genai`). [Report 13/12](../2026-12-13/reports/132550-995979-eda-baselines-train419-and-chunk51-resume.md) · [Report 12/12](../2026-12-12/reports/220142-685129-r2-vi-tokenizer-and-diagnostic-models-train394.md).
<!-- AGY-WORKER-COORD-END -->

<!-- CONTINUOUS-FULL-BEGIN -->
**LABEL-01/FULL-DATASET — RUNNING_CONTINUOUS, 08/12/2026**, run `135646-587208-continuous-full-labels`, chunk018. Shared reviewed export **226/2.995 nhãn / 2769 unknown**; baseline113. Job **528 completed responses / 907 HTTP / 8247 pending slots**, uncertain=0,blocked=0,manualblock=False. Cùngjob/cumulativecaps,khôngrefund;mọinhãnđãgánởsnapshottrướcgiữnguyên. Receipt/exportsave,workerreaped=True;continuechỉkhiadmissionđạt. Nativebody/semanticreview vànotebookcuốicònlàm,khôngclaimfullLABELDONE. Parserdecisionscũkếthừahash. Localcancelrecovery1eventđãapplyđúngjournalPOST500/cancel/idle;timeoutlocal180sgiữgenerationpayload/pins,125targetedPASS. FreshFreeevidence08/12cópin,remainingquota/resetunknown. Chỉlocal,R2/R3hoãn. Artifact: `data/processed/audits/2026-12-08/135646-587208-continuous-full-labels/state.json`.
<!-- CONTINUOUS-FULL-END -->

<!-- COLLECTION-20261208-BEGIN -->
**LABEL-01/FULL-DATASET — PARTIAL_READY_TO_CONTINUE, 08/12/2026.** Đã thu thêm **24 responses / 8 train IDs / 41 HTTP đều 200 trong 458,656s**. Nhãn tăng **106 → 113/2.995 trên 111 nhóm**; còn **2.882 unknown** = 2.878 IDs chưa thu + 3 incomplete cũ + 1 output vector chưa chấm. Nhãn 0/1/2/3 = **55/56/2/0**; tất cả thuộc train, còn 1.895 train / 493 val / 494 test. Có **30 findings / 25 IDs** (27 kế thừa + 3 mới), không phải 30 dòng lỗi.

**Kiểm chứng:** 141 DB/export/native bodies khớp text/model/usage; 106 nhãn cũ × 97 fields và 118 attempts / 202 HTTP cũ giữ nguyên. 95 pins + 141 native receipt pins và shared/CLI byte parity PASS (exit 2 INCOMPLETE đúng). Hai parser gaps có quyết định assistant kèm ID/hash/provenance; không human/independent semantic review. Notebook47 final clean **5 code / 0 errors / 10 tables / 2,032s**, network denied, kernel shutdown; 10/10 saved tables và 4 visual panels đạt, đủ 24 previews / 95 full hashes. Đã sửa cách hiển thị effective_pred/boolean, giữ trace đầu. Fullsuite gần nhất giữ rõ **1.384 PASS / 1 legacy inventory FAIL**, không chạy lại runtime không đổi. Public modeled cost mới **$0.00920313**; billed/hardware unknown.

**Tiếp:** cùng canonical job hiện **141 complete / 243 HTTP / 8.634 pending**, không blocked/reserved/cooldown; worker đã reap, không daemon. Thu chunk ≤8 IDs/1.800s cùng cumulative caps; giữ 351 physical records, không tự gửi lại 4 response unresolved. Free evidence gốc hết hạn 14:57:11+07 ngày 08/12, sau đó xác minh Billing/pin mới. R2/R3 tiếp tục hoãn; tuần02 vẫn PARTIAL. [Report](../2026-12-08/reports/133752-495347-label-collection-continuation.md) · [Notebook47](../../notebooks/47_label_collection_continuation.ipynb) · [Nhãn113](../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/reviewed-final/labels.jsonl). Kiểm cuối PASS: 17 documentation tests; link/hash/diff/readback đạt, 451 protected paths có 444 giữ hash + 7 tài liệu đổi đúng scope, không missing; 95 checkpoint pins + 141 native receipt pins không drift. Chỉ local, không stage/commit/push/merge.
<!-- COLLECTION-20261208-END -->

<!-- UNSENT-RECOVERY-BEGIN -->
**Snapshot lịch sử 07/12; hiện trạng mới nhất xem COLLECTION-20261208 phía trên.**
**UNSENT-RECONCILIATION DONE scoped; LABEL-01 PARTIAL_READY_TO_CONTINUE**, run `221656-958167-unsent-reconciliation`. Đã apply 1 audited recovery event; 94 responses, attempts/history/counters và 36 pins cũ giữ nguyên, không reset/refund. Thu tiếp **23 responses /8 IDs /40 HTTP đều200 trong 428,111s**. Job hiện **117 complete /202 HTTP /8.658 pending**, không blocked/reserved/cooldown; worker đã reap.

**Nhãn hiện hành:106/2.995 trên104 nhóm;2.889 unknown**, nhãn0/1/2/3 = **53/52/1/0**. Tất cả106 thuộc train; còn1.902train/493val/494test. Có27 findings/22 IDs (26 kế thừa +1 mới), không phải27 dòng lỗi. Giữ3 incomplete unknown, gồm math-precalculus-737/flash text rỗng; không tự regenerate hoặc coi là nhãn3. Toàn bộ99 nhãn cũ ×97 fields giữ nguyên;117 DB/export khớp,71 pins và shared/CLI byte parity PASS (exit2INCOMPLETE đúng).

**Kiểm chứng:**34 recovery tests/independent preapply QA PASS,4P1 đã đóng. Fullsuite **1.384 PASS /1 legacy inventory FAIL (19,88s)**, guard/packet cũ giữ nguyên. Notebook46 final clean **5 code /0 errors /10 tables /1,327s**, network denied, kernel shutdown; đã xem4 render panels đủ23 previews/71 pins. Initial pandas truncation đã sửa bằng display options và chạy lại; trace ban đầu giữ riêng. Helper đầu dùng nhầm slots.jsonl đã sửa slots.json, final audit PASS. Final checks PASS:17 docs tests/0,19s;209 Markdown/49 notebooks không link thiếu;71 pins và392 protected paths đạt (384 giữ hash,8 docs đổi đúng scope),diffcheck đạt. Independent actual/saved-output QA PASS36/36:117/117 DB-native-export,99nhãn/9.603fields nguyên vẹn,10/10savedtables,23/23previews,71fullpins; không semantic-review claim.

**Tiếp:** thu bounded chunk≤8IDs/1.800s cùng canonical job/caps và còn hạn Free evidence; không lặp recovery đã apply hoặc gửi lại327 physical records. Public modeled cost mới$0.008055; billed/hardware unknown. R2/R3 tiếp tục hoãn. [Report](../2026-12-07/reports/221656-958167-unsent-reconciliation.md) · [Notebook46](../../notebooks/46_unsent_reconciliation.ipynb) · [Nhãn106](../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/reviewed-final/labels.jsonl).
<!-- UNSENT-RECOVERY-END -->

<!-- COLLECTION-CONTINUE-BEGIN -->
**Mốc99nhãn trước recovery; manualblock đã được giải bằng audited transition theo checkpoint UNSENT-RECOVERY phía trên.**
**LABEL-01/FULL-DATASET — PARTIAL / BLOCKED_PRE_GENERATION_METADATA_TRANSPORT**, run `213521-162283-label-collection-resume`, 07/12/2026. Hiện có **99/2.995 nhãn trên 97 nhóm, 2.896 unknown**; nhãn0/1/2/3 = **50/48/1/0**. Tất cả99 thuộc train; còn1.909train/493val/494test chưa có nhãn. Có **26 findings trên21 IDs** (21 kế thừa +5 từ các chunk trước; chunk mới0), không đồng nghĩa26 dòng lỗi. [Report](../2026-12-07/reports/213521-162283-label-collection-resume.md).

**Đã tiếp tục thực chạy:** phục hồi75 responses từ phiên trước, review baseline93 nhãn, rồi thu **19 responses mới/7 IDs (6 triples+1 Local), 334,063s**. Có33 HTTP reservations:32 status200 +1 metadataGET không có response; không quan sát429. Cumulative job: **94 completed responses/162 HTTP reservations**, **8.680 pending slots +1 blocked**; không reserved/uncertain hoặc worker còn chạy. Response thiếu/lỗi không phải nhãn3.

**Block cần xử lý:** `vimathqa-vimathqa_test_v1-880/flash`, attempt `3e144be3e0d04b7898cf11e0fe71f6f8`: metadataGET `/models` lỗi trước generation, **0 POST cho attempt này**; exception detail chưa được runner lưu nên root cause mạng vẫn unknown. Giữ manual block và counters; không retry/reset/bypass frozen pins. Hai incomplete2019_48Flash/2019_38Local giữ unknown. Hai decisions geometry741 kế thừa +một Tully7≠60 có provenance/hash; assistant review, không human/independent semantic review.

**Kiểm chứng:** independent actualQA PASS94/94 DB-export-native,41 pins,79 nhãn cũ/7.663 fields nguyên vẹn; shared/CLI byte parity PASS (exit2INCOMPLETE đúng). Notebook45 final clean **5code/0errors/9tables/1,321s**, network denied, kernel shutdown; đã xem4 render panels. Independent saved-output QA **9/9 bảng PASS**, gồm preview19/19 và cảnh báo manual block. Documentation **17 PASS/0,23s**;208Markdown/48notebooks không link thiếu;391 protected paths có382 giữ hash+9 thay đổi đúng scope,0missing/unexpected,41pins/diffcheck đạt. Ghi chú HTML chỉ có bảng đã xử lý bằng full-output export có warning/stream; không rerun notebook. Public modeled cost mới **$0.00291166**, billed/hardware unknown; cumulative reserve$2.20112896 không phải hóa đơn.

**Ưu tiên tiếp:** `LABEL-01/RESUMABLE-COLLECTION/UNSENT-RECONCILIATION` — triển khai/kiểm durable transition cho metadata-only failure, giữ attempt history/counters và có protocol pin-migration rõ ràng trước resume. FullLABEL chưa DONE; R2/R3 tiếp tục hoãn. [Notebook45](../../notebooks/45_full_label_collection_continuation.ipynb).
<!-- COLLECTION-CONTINUE-END -->

<!-- RESUMABLE-BEGIN -->
**Mốc triển khai trước (27 responses/79 nhãn), giữ làm bằng chứng lịch sử; hiện trạng99 nhãn ở checkpoint phía trên.**
**LABEL-01/RESUMABLE-COLLECTION — DONE implementation + live acceptance, 07/12/2026.** Durable ledger/registry, transport, CLI, supervisor, immutable export và Notebook44 đã triển khai và chạy thật. Fullsuite **1.351 PASS/17,11s**; independent implementation QA **134 PASS/6,41s**, finding auxiliary 429 đã sửa/đóng. Không thay model/prompt/profile hoặc reset old packet/counters.

**Kết quả thật:** 2 chunks (1 + 8 train IDs), **27 response mới /47 HTTP, tất cả200**, không retry/error/429. First chunk7,768s; chunk8 mất435,695s. Snapshot hiện **79/2.995 nhãn /2.916 unknown**; phân bố0/1/2/3 =**40/38/1/0**. 70 nhãn cũ giữ nguyên;21 findings kế thừa,0 finding mới. Đã đọc27 finals/9 câu và lưu assistant observations theo ID/hash; không human/independent semantic review, không override gold/grade.

**Usage/caps:** 5.314 input,2.994 visible output +3.427 reasoning; public modeled actual **$0,00406622**, billed/hardware unknown. Cumulative reserved output92.160 và modeled$0,63903744; HTTP47/18.110, generation27/8.805, aux2/500. Canonical job `data/responses/resumable-labels-v1` còn **8.748 slots /2.916 IDs** (1.929train/493val/494test). No cooldown/manual block hiện tại; quota remaining/reset vẫn unknown. Worker/kernel/server/browser tabs đều kết thúc, không daemon chạy nền.

**Notebook44 PASS:** clean5code/0errors/8tables/1,569s, network denied; đã xem4renderpanels đủ27previewrecords, coverage/usage/pins. Full LABEL task vẫn **PARTIAL_READY_TO_CONTINUE**, chưa phải2.995labelsDONE. Ưu tiên tiếp: tiếp tục cùng job/cumulative caps, chunk≤8IDs/1.800s, regrade/review/export mỗi đợt; R2/R3 tiếp tục hoãn theo yêu cầu LABEL trước.

[Report](../2026-12-07/reports/145609-780789-resumable-label-collection.md) · [Plan](plans/resumable-label-collection.md) · [Notebook44](../../notebooks/44_resumable_label_collection.ipynb) · [Nhãn hiện tại](../../data/responses/resumable-labels-v1/snapshots/cea26428b1304d70bb86f825b717873d/labels.jsonl) · [Actual audit](../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/collection-final-audit.json).
**QA cuối PASS:** 27 DB/native/export hashes và shared byte parity;70 nhãn cũ/6.790 fields giữ nguyên,0 duplicates/0 findings mới,9 whole groups train. Cloud intervals tối thiểu60,004s;2workers đã reap. Reviewer khớp Notebook44savedoutputs,36 input/runtime+6implementation pins; [evidence](../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/qa-final.json).
**Kiểm cuối PASS:** 17 documentation tests;204 Markdown/47 notebooks không link thiếu;114 source/config/test freeze pins không drift. 3.309 protected paths:3.308 giữ hash,1 launcher đổi đúng phạm vi; không missing. Diff/index/readback đạt, chỉ local. Link-order FAIL ban đầu tới verification chưa tạo đã được sửa/recheck; giữ trace, không rerun runtime.
<!-- RESUMABLE-END -->

<!-- LABEL-DIAGNOSIS-BEGIN -->
**LABEL blocker đã xác định, 143733-169579-labeling-blocker-diagnosis: runner tự từ chối admission; chưa có generation mới bị provider trả quotaerror.** `quota_admission.py` yêu cầu proof cho native fullinput/framing, exact remaining/reset/quota pools và exclusivity. Fresh [Groq docs](https://console.groq.com/docs/rate-limits) mô tả standard requestheaders=RPD/tokenheaders=TPM và429/retry-after; không lấy TPMheader chứng minh remainingTPD. Đây là design/protocol blocker cần xử lý trong runner, không mặc định buộc user muaquota hoặc xin chứngnhận provider.

**Bước thực hiện để hoàn tất LABEL:** chốt và triển khai contract thu nhỏ từngđợt cópersistentcounters/checkpoint/resume, stop429/quota/deadline/error vàno paid/modelfallback; không âmthầm bypass guard hayresetoldspent. Sau đó thu8775missingresponses→regrade/review→xuất2995nhãn đủ. Đây là checkpoint chẩn đoán trước implementation; collector mới và2 livechunks đã đạt theo checkpoint RESUMABLE phía trên. Oldpacket/caps giữ nguyên. R2/R3 cóthểsoạncode/fixture hoặc thửtrain70 nhưng chưanghiệmthuval/test/generalization; user ưu tiênLABEL trước nênchưa mở routermới. [Report](../2026-12-07/reports/143733-169579-labeling-blocker-diagnosis.md).
<!-- LABEL-DIAGNOSIS-END -->

<!-- FULL-LABELS-BEGIN -->
**Snapshot export141759 trước collector; hiện trạng79labels ở RESUMABLE phía trên.**
**LABEL-01/FULL-DATASET — PARTIAL/BLOCKED_MISSING_RESPONSES, ưu tiên trước router.** Đã kiểm toàn bộ dataset V2 và xuất bảng đủ **2.995 IDs /2.932 nhóm**: **70 nhãn thực, 2.925 null**, không có nhãn suy đoán. CLI exit2INCOMPLETE đúng dự kiến. Toàn bộ field của70nhãn cũ và ID/gold chuỗi giữ nguyên;21findings/17IDs kế thừa. Inventory13rawJSONL/270physicalrecords chỉ210records khớp contract hiện hành, không tìm thêm ID ngoài70.

**Khoảng thiếu:** **8.775 response slots** =2.925local+2.925Flash+2.925Pro; theo IDs là1.938train/493val/494test. Queue cóID/group/questionhash/model/config, không có nhãn giả. Mục tiêu gắn đủ2995nhãn **chưa đạt**, không gọi export toàn bộrows là all-labelDONE. Tại checkpoint export141759 chưa dispatch; hiện collector đã thu thêm27responses theo protocol mới (xem RESUMABLE phía trên); packet32/spent/caps không thay đổi. R2/R3 tạm hoãn theo ưu tiên người dùng.

**Kiểm chứng:** Notebook43 clean4code/0errors/4tables/2,243s; output/visual và CLI byte+summary parity dưới networkdeny đạt, kernel shutdown. Không sửa runtime/test/config hoặc dữ liệu cũ; không projectAPI/generation mới. Kiểm cuối hash/link/diff ghi trong verification.

[Report](../2026-12-07/reports/141759-054742-full-dataset-labels.md) · [Bảng đủ2995IDs](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/labels-all.jsonl) · [Thiếu responses](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/missing-response-slots.csv) · [Coverage verification](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/coverage-verification.json) · [Notebook43](../../notebooks/43_full_dataset_label_coverage.ipynb).
**Final checks:** docs17PASS/0,19s;3285protectedpaths/105testedsourcepins giữnguyênhash. [Verification](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/verification.json). Goal vẫnINCOMPLETE; khônggeneration hoặcGitwrite.
<!-- FULL-LABELS-END -->

<!-- TASK-CLOSEOUT-BEGIN -->
**LABEL-01 train70 export DONE; đối soát tám task hoàn tất — 07/12/2026.** Đã xuất **70 nhãn /69 nhóm /210 targets /0 unknown**, nhãn0/1/2/3 =35/34/1/0; nguồn18/18/17/17. File nhãn giữ ID/gold chuỗi và đầy đủ lineage/review attribution. Đây là development export từ review assistant có sẵn, chưa phải canonical full2995 hoặc review mới. Đối chiếu toàn bộ210targets/70labels và CLI roundtrip khớp;21findings/17IDs kế thừa vẫn giữ.

**Trạng thái rõ hơn:** ADMISSION-FIX implementation DONE offline; quota/reference local DONE nhưng provider proof BLOCKED; train40 FAIL_CLOSED vì204/cap203HTTP (dữ liệu đã thu/review xong, không rerun để xóa lỗi). LABEL/EDA tổng thể vẫn PARTIAL vì còn **2.925 IDs thiếu responses** (1.938train/493val/494test); BASELINE blocked heldout responses; DATA follow-up blocked8IDs/scopehash. Không đổi tiêu chí toàn dự án hoặc mở router mới trong đợt này.

**Kiểm chứng:** Notebook42 clean Run All **4code/0errors/4tables/1,889s**, output đã xem, kernel shutdown đạt; CLI parity dưới network deny. Code runtime giữ nguyên; dùng lại fullsuite1.287PASS theo hash, không lặp tests cũ. Helper ban đầu dùng sai booleanidentity, đã sửa check và giữ trace; nhãn không đổi.

[Report](../2026-12-07/reports/140503-319987-partial-task-closeout.md) · [Nhãn train70](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/labels-train70.jsonl) · [Notebook42](../../notebooks/42_train70_label_export.ipynb) · [Export verification](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/export-verification.json) · [Task dispositions](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/task-dispositions.json). Chỉ local; project API/generation mới0, chưa commit/push/merge.
**Final checks:** documentation17PASS/0,22s;3.265protectedfiles và105testedsourcepins giữhash; link/diff/readback tại [verification](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/verification.json).
<!-- TASK-CLOSEOUT-END -->

<!-- R1-DEV-BEGIN -->
**ROUTER-01/R1-DEVELOPMENT — DONE scoped trên train70, 07/12/2026.** Fixed question-text policy v1 frozen trước replay; không fitted P(correct), model/API, tuning hoặc heldout. [Plan](plans/r1-rule-development.md) · [Report](../2026-12-07/reports/105225-838134-r1-rule-development.md).
Independent source/actual QA PASS: 70 train IDs/69 groups; rule counts 11/35/11/13; tier calls R1 Local/Flash/Pro 11/48/11; accuracy R1/B0/B1/B2 = 61/70, 35/70, 67/70, 68/70. R1 total/mean modeled cost $0.01649515/$0.000235645 per question vs B1 $0.01571869/$0.0002245527. QA matched 210 response slots, source/rule group summaries, 8 CSV, 70 overhead observations and 111 code pins. Measured route overhead mean/p50/p95 = 0.0029506088/0.0029279595/0.0031364353s. R1 is worse than B1 on this train replay; v1 retained without tuning. [Actual QA](../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/agent-qa-actual.json).
Notebook40 clean Run All/root saved-output and visual review PASS: 7 code cells/0 errors/9 tables/1 chart/3.044s, exact shared/saved/CLI parity under network deny; 1600×7000 render reviewed. Launcher clock injection fix plus week03/report links; full pytest 1,264 passed/11.42s, final source freeze 111/0 drift, final docs/navigation 17 passed/0, and `git diff --check` PASS. Of 3,164 pre-existing protected paths, 3,163 are unchanged; the sole change is the documented `src/next_run_launcher.py` clock-injection fix, with no missing paths. Initial failing traces retained. [Notebook review](../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/notebook-output-review.json) · [Fullsuite](../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/pytest-full-final2.json) · [Protected check](../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/protected-check.json).
<!-- R1-DEV-END -->

<!-- R1-TREE-BEGIN -->
**ROUTER-01/R1-TREE-DEVELOPMENT — DONE scoped train70, 07/12/2026.** Ba cây độc lập depth4/seed42, 22 question-text features, 70 train IDs /69 nhóm /210 targets. Dispatch τ=0,5: in-sample **63/70**, GroupKFold OOF **50/70** (Local46/Flash23/Pro1), B1 Flash **67/70**, B2 Pro **68/70**. OOF modeled total **$0.00630466**, B1 **$0.01571869**; giảm chi phí đi kèm giảm độ chính xác. Nhãn vẫn diagnostic/noncanonical; Pro chỉ có hai negative, billing/hardware unknown. Chưa tune hoặc đánh giá heldout.

**Kiểm chứng:** independent actual QA khớp 420 scores, tám bảng, năm fold không giao nhóm và model roundtrip; saved-output QA khớp chín bảng/một PNG. Fullsuite **1.287 PASS /14,01s**; Notebook41 final clean **7 code /0 errors /9 bảng /1 chart /2,384s**, exact shared/saved/CLI parity dưới network deny, kernel shutdown đạt. Coordinator xem ba render panels. Snapshot 3.210 paths: 3.206 giữ hash, bốn thay đổi đúng scope, không missing/unexpected; 105 source freeze pins không drift. Initial test/presentation traces giữ riêng; các findings đã đóng. Documentation/navigation **17 PASS /0,20s**; final link/diff/readback ghi trong verification.

[Plan](plans/r1-tree-development.md) · [Report](../2026-12-07/reports/134616-563024-r1-tree-development-closeout.md) · [Notebook41](../../notebooks/41_r1_tree_development.ipynb) · [Audit](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/analysis/audit.json) · [Actual QA](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-actual.json) · [Notebook QA](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-notebook.json) · [Verification](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/verification.json).

**Còn lại:** coverage 70/2.008 train; còn 1.938 train /493 val /494 test. Provider attestation BLOCKED_EXTERNAL_EVIDENCE. Bước offline tiếp là R2 TF-IDF development với protocol đóng băng trước fit; heldout/tuning chờ dữ liệu/nhãn phù hợp. Project API/generation mới bằng 0; chỉ local, bảo toàn thay đổi trước phiên; chưa stage/commit/push/merge.
**Final-check checkpoint:** link/hash đạt; driver ban đầu gán nhầm `git diff --no-index --check` exit1 là lỗi dù diagnostic rỗng. Đã sửa diễn giải exit code và kiểm lại đạt, giữ trace trong verification-initial-driver.json. Git thực tế là `5010090` (docs commit sau PR#8), đồng bộ origin/main; không có Git mutation trong phiên.
<!-- R1-TREE-END -->

<!-- CONTINUOUS-BEGIN -->
**OFFLINE CONTINUATION — scoped PREP checkpoints DONE, 07/12/2026.** DATA-OPEN-ITEMS/RECONCILE completed with 18 pins / 4 manifests and zero group split crossings; DATA overall remains PARTIAL because 8 requested MATH IDs are unidentified and evidence for human review scope/hash is not pinned. ROUTER-01 simulator/interface and feature extraction PREP are complete on 70 train IDs / 69 groups. No model/API call or training occurred.

**Git publication DONE:** PR#8 merged as `31e5c784f6a710f40f14d6ab34ac65168d8de38f`, 41 files. Local `main` matches `origin/main`; GitHub reported no CI checks. [Report](../2026-12-07/reports/102057-247763-git-pr-merge-closeout.md).

**Verification:** full pytest **1,208 PASS / 11.07s**; scoped QA tests **114 PASS / 1.22s**; documentation layout **17 PASS / 0.18s**; `scripts.check_agents` PASS (8 roles, concurrency 3); `git diff --check` PASS. Notebook38 clean Run All **6 code / 0 errors / 9 tables**; Notebook39 **7 / 0 / 7**. Both saved renders were inspected at 1600×6000 with readable tables and no visible clipping. Independent simulator QA closed the lazy-iterator timer finding and checked 420 ID/tier joins; feature QA independently checked 1,540 values and 30 upstream pins. Artifacts and hashes are linked in the reports.

**Scope limits:** simulator results are train70 development replay, not heldout or deployment latency. AlwaysPro matches B2 at τ=0/0.5/1: 68/70 correct, modeled total cost $0.03028029, stored mean model latency 57.528971s; billing and deployment latency are unknown. Features are 22 fixed question-text fields; no predictive claim. Coverage stays 70/2,008 train; 1,938 train / 493 val / 494 test remain. No R1/R2/R3 fit, tuning, heldout metric or Pareto benchmark. Provider attestation remains BLOCKED_EXTERNAL_EVIDENCE.

[DATA reconciliation](../2026-12-07/reports/084327-005290-data-open-items-reconciliation.md) · [Simulator PREP](../2026-12-07/reports/084327-005618-router-simulator-preparation.md) · [Features PREP](../2026-12-07/reports/084327-005863-question-features-preparation.md) · [Plan](plans/offline-continuation.md).
<!-- CONTINUOUS-END -->


<!-- QUALITATIVE-BEGIN -->
**EDA-01-ROUTING/QUALITATIVE — DONE trong phạm vi 21 ví dụ, 07/12/2026.** Seed42 chọn tối đa10/nhãn từ70train: 10 nhãn0 / 10 nhãn1 / 1 nhãn2; nhãn3 chưa quan sát. Nguồn MATH6 / ViGSM5 / ViMath4 / VNHSGE6. Packet ban đầu21not_reviewed; ledger riêng ghi21assistant_observed sau khi đọc thực toàn văn, cóID/casehash/questionhash/excerpt/notes. Không có quyết định chấm đáp án mới hoặc đổi gold/nhãn.

**Kiểm chứng:** fullsuite **1.139 PASS / 11,15s**, gồm20tests mới; shared/CLI audit +4CSV khớp dưới network deny. Notebook37 clean Run All **7code / 0errors / 5bảng / 21cards / 1,699s**, kernel đã shutdown. QA độc lập tái dựng selection và kiểm21notes,30upstreampins+3codepins,5savedtables/21cards;0finding. Đã xem11Chrome renders, đủ21cards/5bảng/49tagrows; 2.905protectedfiles +84existingPythonfiles và3newcodefiles không lệch hash. Driver notebook ban đầu trỏ sai basename trước khi mở kernel, đã sửa/chạy đạt và giữ trace; không lặp tests/kernel sau prose.

**Giới hạn:** chỉ quan sát đặc trưng câu hỏi trên mẫu train có sẵn; tag có thể chồng lặp, không chứng nhận feature dự đoán nhãn hoặc accuracy toàn bộ. Coverage vẫn70train, còn1.938train/493val/494test; EDA tổng thể PARTIAL, baseline heldout chưa có, provider attestation **BLOCKED_EXTERNAL_EVIDENCE**. Qwen2.5:3B là tầng suy luận local; chưa huấn luyện hoặc có trọng số mới.0API/generation/training mới; chỉ local, chưa stage/commit/push/merge.

[Report](../2026-12-07/reports/082648-380944-train70-qualitative-examples.md) · [Notebook37](../../notebooks/37_train70_qualitative_examples.ipynb) · [Audit](../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/analysis/audit.json) · [QA](../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/agent-qa-final.json) · [Verification](../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/verification.json) · [Plan](plans/train70-qualitative.md).

**Kiểm cuối PASS:** 191 Markdown / 40 notebooks không thiếu local link; tracked/new-file diff check đạt. Đã đọc lại9file bàn giao/tracking/index;20file kiểm prefix credential đã biết không finding. Hash code/notebook/packet/ledger giữ nguyên; không rerun tests/kernel sau prose.
<!-- QUALITATIVE-END -->


<!-- TRAIN70-EDA-BEGIN -->
**EDA-01-ROUTING/TRAIN70-DIAGNOSTIC — DONE trong phạm vi train70, nghiệm thu 07/12/2026.** Audit + 11 CSV và Notebook36 đã chốt: 70 train IDs / 69 nhóm / 210 responses; nguồn 18/18/17/17, nhãn 0:35 / 1:34 / 2:1. Local/Flash/Pro đúng 35/67/68 trên 70; có 2/70 câu local đúng nhưng Pro sai. Giữ riêng 21 response findings / 17 IDs kế thừa với 0 finding QA mới.

**Kiểm chứng:** tái sử dụng bằng chứng đã pin: 25 targeted tests PASS, Notebook36 clean Run All 7 code / 0 lỗi / 12 bảng / 4 hình. Phiên này QA độc lập kiểm 50 hash, 12 bảng và 4 PNG khớp; đã xem 7 Chrome renders phủ đủ bảng và 48 dòng token summary. Fullsuite **1.118 PASS / 1 FAIL** do thiếu README ngày mới; đã sửa mục lục và recheck **17tests tài liệu PASS / 0,16s**, giữ trace, không báo một lượt fullsuite green. 2.873 protected files + 91 code/config/test cũ + 3 file EDA mới và audit/11 CSV không lệch hash. Kiểm 189 Markdown / 39 notebooks không thiếu local link; diff và đọc lại bàn giao PASS. Source/tests/Notebook36 không đổi trong phiên; không rerun kernel/collection.

**Phần còn:** EDA tổng thể PARTIAL; coverage 70/2.008 train (3,49%), còn 1.938 train / 493 val / 494 test. Baseline heldout và production labels chưa có; provider attestation vẫn **BLOCKED_EXTERNAL_EVIDENCE**. Cloud cost chỉ là ước tính trong log, billed/hardware unknown; latency gồm limiter/counting/retries. Bước tiếp ở next-steps; không lặp diagnostic đã chốt. Chỉ local, 0 API/generation mới, chưa stage/commit/push/merge.

[Report](../2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md) · [Notebook36](../../notebooks/36_train70_routing_diagnostic.ipynb) · [Audit](../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/analysis/audit.json) · [QA](../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/agent-qa-resume-final.json) · [Verification](../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/verification.json) · [Plan](plans/train70-routing-diagnostic.md).
<!-- TRAIN70-EDA-END -->


<!-- GIT05-BEGIN -->
**GIT-05 — DONE:** [PR#7](https://github.com/Thanh-xyz/pear/pull/7) MERGED bằngThanh-xyz lúc22:04:32VN, merge`2aee1fd14076b74faf5cda3ae6be4618407a26ed`. Published61files/contentf7633ff/head3f878f1; exactheadguard, khôngforce/adminbypass. GitHub0checks, khôngtuyênCIPASS. Localmain đãfastforward/sạch trướccontinuation,91testedcodehashes giữnguyên.

**Kiểm chứng:** full1094PASS/9,86s; fixturefresh-export69PASS/1optionalSKIP (local70PASS); QA findingHIGH đãđóng bằngcoordinatorcode/hash+testevidence, independentfinalreview unavailable đãghi rõ.2853protected0drift;secret/index/link/diffPASS; ignoreddata/.env khôngpublish. Providerattestation vẫnblocked, khônginference mới. Tiếp EDA-01-ROUTING/TRAIN70-DIAGNOSTIC offline. [Report](../2026-12-06/reports/215104-494415-git-admission-evidence-publish.md) · [Plan](plans/git-admission-evidence-publication.md).
<!-- GIT05-END -->


<!-- PROVIDER-EVIDENCE-BEGIN -->
**PROVIDER-EVIDENCE — DONE trong phạm vi metadata; NEXT32 vẫn BLOCKED_EXTERNAL_EVIDENCE.** Run `205920-193858-provider-evidence-probe` thực chạy một lượt lúc 21:34:30 VN, 06/12: **2 GET / 2×200 / 0,406s; generation0, output0, questions0, claims0**. GPT-OSS20B và120B active, context131072/maxcompletion65536; Ollama qwen2.5:3b có digest đã pin. Cả19 rate/reset/retry fields trong allowlist đều vắng ở catalog response; remainingTPD/reset/framing vẫn null. Catalog không attest quota pool hoặc inference.

**Kiểm chứng:** 19 scoped mock checks PASS sau sửa fixtureclose (trace FAIL giữ riêng); independent QA actual/receipt/11 primary snapshots PASS,0finding. Notebook35 clean Run All **5code/0errors/8tables/1,218s**, audit CLI parity dưới network deny, kernel shutdown; visual4Chrome panels/8tables PASS, tabs đã đóng; documentation17PASS/0,16s; final hash/link/diff PASS. Existing2822 protected và91code/config/test files không drift. Full1094PASS của đợt trước chỉ reuse theo hash, không rerun.

**Research:** đã rà API reference và17SDKmethods, chưa thấy documented count-only/Freequotaquery trong phạm vi này. Metrics là Enterprise, không probe; requestheaders=RPD/tokenheaders=TPM. Raw SDK pin contentSHA/ETag/time; commitunknown do publicGitHub429. Không suy endpoint chưa công bố không tồn tại.

**Task tiếp: `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-ATTESTATION` — BLOCKED_EXTERNAL_EVIDENCE.** Cần provider proof cho full native input/framing của đúng Responses payload trên cả2cloudmodels, current daily remaining/reset/pool và bounded concurrent organization usage. Không lặp GET/tokenizer/PREP/tests để thay bằng chứng này. Metadata snapshot cần refresh khi đủ proof theo contract tương lai. **2HTTP evidence đã spent, phải reconcile trước live; không grant164+extras hoặc reset/refund.** Packet32/70pins/roots/4claims giữ nguyên, coverage70train; train40 vẫn204/cap203HTTP FAIL1. Billed/hardware unknown.

[Report](../2026-12-06/reports/205920-193858-provider-evidence-probe.md) · [Notebook35](../../notebooks/35_provider_metadata_evidence.ipynb) · [Audit](../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/provider-evidence-audit.json) · [QA](../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/agent-qa-final.json) · [Plan](plans/provider-evidence-probe.md). Chỉ local, không stage/commit/push/merge.

**Kiểm cuối PASS:**2822protected/91runtime-config-tests giữhash;183Markdown/38notebooks không thiếu local link,327file credential-pattern scan không finding;diffcheckPASS. Packet70pins/roots/4claims đúng, HEADd10e350/indextrống;chỉlocal. [Verification](../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/verification.json).
<!-- PROVIDER-EVIDENCE-END -->

<!-- QUOTA-PROOF-BEGIN -->
**FULL-RESPONSE-NEXT/ADMISSION-FIX/QUOTA-PROOF — PARTIAL: local-reference evidence DONE; provider evidence còn BLOCKED.** Run `200954-469378-quota-proof-evidence` đã tải4officialHFassets (27.900.469bytes, khôngweights) tại revision`b5c939de8f754692c1647ca79fbf85e8c1e70f8a`, lưulicense/hash;3tooldeps cài riêng/tmp, khôngđổi.venv/requirements.

**120B local reference:** packet32 input6855 + outputreserve196608 =203463; proposal28 input5844 + output172032 =177876. Đây làLOCAL_REFERENCE_COUNTS_NOT_PROVIDER_ATTESTED: khôngsuyactualGroq32vượtquota, khôngadmit28, khôngreusecho20B. Cả32ID/messagehashes/31wholegroups và28/27groups khớp; khôngtạo28packetmới.

**Kiểm chứng:** fullsuite **1094PASS/7,47s**, independentQA new16PASS/0,37s/0finding; sharedCLIexactparity dưới networkdeny. Notebook34 clean **6code/0errors/10tables/1PNG/2,708s**, visual4panelsPASS sau sửalegend đèbar; tracebeforefixgiữriêng. Kernelshutdown.

ConsoleđãđọcFree$0CurrentPlan, org30RPM/1000RPD/8000TPM/200000TPD mỗiGPT-OSS, projectinherits; TPMhoverchỉ8000/khôngsplitbreakdown. Dec6UTCUI0request/input/output nhưnglag15phút, **khôngphải exactremaining/reset**. Browser tabsđãđóng. CònGroqframing/nativecount, currentremaining/reset/pool/concurrentusage vàfreshmodelmetadata; **NEXT32 vẫnBLOCKED**. ProjectHTTP0/generation0/newresponse0/claim0, coverage70train;unknownkhôngquythành0.

[Report](../2026-12-06/reports/200954-469378-quota-proof-evidence.md) · [Notebook34](../../notebooks/34_quota_proof_evidence.ipynb) · [Audit](../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/quota-evidence-audit.json) · [QA](../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/agent-qa-token-final.json) · [Verification](../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/verification.json) · [Plan](plans/quota-proof-evidence.md). Task tiếp chỉbổsungprovider/account evidence; khônglặplocaltokenizer/oldPREP hoặccollectionđãđóng. Chỉlocal.

**Kiểm cuối PASS:**2772protectedfiles và88runtime/config/testfiles cósẵn giữhash,91testedfiles đãpin; documentation17PASS/0,16s,181Markdown/37notebooks khôngthiếulocallink. Knowncredential-patternscan309files khôngfinding; tracked/newfilediffcheckPASS. Packet70pins/roots/4claimsvắng; HEADd10e350/indextrống/localonly. Khôngreruncode/kernel sau khi chỉ sửa prose.
<!-- QUOTA-PROOF-END -->

<!-- ADMISSION-FIX-BEGIN -->
**FULL-RESPONSE-NEXT/ADMISSION-FIX — PARTIAL: implementation/QA offline DONE; real quota proof chưa đủ.** Run `194342-295174-next-admission-fix` đã tạo launcher packet-driven và validator quota; đóng **5legacyfindings +5integrationgaps**, independentQA **138targetedtestsPASS/0,97s**,0findingmở. Bind packet/caps/4claims/frozenproof, clockgốc/sharedauxjournal, watchdog/stopgate, terminate→kill→reap vàworkerartifact-only; kiểm receipt/raw/journal vàusage so proofbound.

**Kiểm chứng:** fullsuite đầu **1077PASS/1FAIL/7,79s**; lỗi duy nhất là Notebook33 link tới report chưa tạo. Đã tạo report, recheck đúngnavigationtest **1PASS/0,13s**; giữtrace, khôngreruncode vìprose. Native3tiersdryrun/CLIverify/probemissingproofPASS. Notebook33 clean **6code/0errors/12tables/1,651s**, sharedCLIparity/visual4rendersPASS, đọc đủ32IDs. Không dùng testmock thaybằngchứngquota thật.

Packet32/31wholegroups/8mỗi nguồn/70pinrows giữ nguyên; khôngpacket28mới. **NEXT32 vẫn BLOCKED_BEFORE_DISPATCH**: thiếu nativeinput/framing vàcurrentremaining/reset/pool/concurrentusage/exclusivity/freshmodelFreeproof. Probe từchối trướcclient/claims, runtime/response rootsvắng; **projectHTTP0/generation0/newresponses0/claims0**, coverage70train; bill/quota hiệnunknown/null. Train40giữ204/cap203HTTP FAIL1.

[Report](../2026-12-06/reports/194342-295174-next-admission-fix.md) · [Notebook33](../../notebooks/33_next_admission_fix.ipynb) · [Audit](../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/admission-fix-audit.json) · [QA](../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/agent-qa-final.json) · [Verification](../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/verification.json) · [Plan](plans/next-admission-fix.md). Task tiếp chỉ hoànthiệnrealproof củaADMISSION-FIX, khônglặpPREP/tests/collectionđãđóng; localonly.

**Kiểm cuối PASS:** 2.729 protected files và 82 file code/config/test có sẵn giữ nguyên hash; 88 file đã test không đổi. Documentation17PASS; 179Markdown/36notebooks không thiếu local link, known-credential-pattern scan303files không finding; tracked/new-file diffcheckPASS. HEAD`d10e350`, indextrống, chỉlocal. Trace fullsuite1077PASS/1linkFAIL và navigation recovery giữ riêng; không báo một lượtfullsuitegreen.

**Handoff readback PASS:** đã đọc lại9file report/tracking/plan/index;4trackingviews trỏ đúng report hiện hành,0local link thiếu. Điều chỉnh scope của check tựđộng về đúngtrackingviews; traceở`final-readback.json`.
<!-- ADMISSION-FIX-END -->

<!-- NEXT32-LIVE-BEGIN -->
**FULL-RESPONSE-RUN/NEXT32 — BLOCKED_BEFORE_DISPATCH.** Đã kiểm admission ngày06/12: tài khoản Free $0; project kế thừa **30RPM/1.000RPD/8.000TPM/200.000TPD** cho mỗi GPT-OSS. Public models/pricing khớp profile. Quota còn lại, reset window, exact input tokens và server framing chưa xác minh; usage UI có độ trễ tốiđa15phút. Authenticated catalog/local digest chưa probe.

Pro32×6.144=**196.608output**, chỉ còn**3.392input** nếu200.000TPD chưa dùng. Prompt32 có12.399chars/16.177UTF8bytes; bytebound+output vượtquota **không chứng minh actual sẽ vượt**, nhưng chưa có bằng chứng đủ để admit. QA phát hiện5điểm cần sửa khi dùng launchertrain40 cho packet mới: schema/caps/claims, cleanup timeout, auxiliary/clocks, RAMwatchdog vàtracking.

Đã kiểm70pins và32IDs/31wholegroups/8source; **projectHTTP0/generation0/newresponses0/claims0**, coverage vẫn70train. Proposal**28IDs/27groups/7source** có13.523contentbytes+172.032Prooutput=185.555, chỉconditional trước framing/priorusage; packet32 giữ nguyên. Ba subagent đã hoàn tất reviewcode/quota/input/Notebook32; QA cuối tái dựng audit khớp100%.

**Notebook32 PASS:** clean6code/0errors/7bảng/1,403s; đã xem3Chrome renders, đọc đủ32IDs. Fullsuite940PASS thuộc đợt trước, không chạy lại runtime vì không đổi code. [Report](../2026-12-06/reports/151710-062944-next32-live-admission.md) · [Notebook32](../../notebooks/32_next32_live_admission.ipynb) · [Admission audit](../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/admission-audit.json) · [Plan](plans/next32-live-admission.md).

**Trace kiểm link ban đầu đã đóng:** lượt đầu phát hiện1link tới chính verification.json trước khi file được ghi; sau khi tạo file, recheck đã PASS. Giữ bằng chứng trong `verification-first-link-order.json`; không chạy lại pytest/kernel/model.

**Kiểm cuối PASS:**2.700protectedfiles/82testedcode-config-testfiles giữhash;177Markdown/35notebooks không link thiếu sau recheck,0credentialpattern trong phạm vi327files đã scan;diffcheckPASS. Trace link-order ban đầu giữriêng. HEADd10e350/indextrống; chỉlocal. Admission vẫnBLOCKED, task tiếp ADMISSION-FIX; khôngprojectAPI/generation.
<!-- NEXT32-LIVE-END -->

<!-- NEXT-REFRESH-BEGIN -->
**FULL-RESPONSE-BUDGET/NEXT-REFRESH — DONE offline.** Packet-v4 pin grader `strict-output-v3`, 9 derived review ledgers và 9 file quyết định gốc: **70 pin rows / 61 paths** đã đối chiếu. Scope giữ **32 train IDs / 31 whole groups**, 8 câu mỗi nguồn, seed42; ID/group overlap với prior70 bằng0. Tất cả32 mẫu mới `not_reviewed`; coverage thực vẫn70 train.

**Đề xuất:** 96 generations; native160 + auxiliary4 = **164 HTTP**; output reserve327680; modeled required2,27213312 USD / ceiling2,28 USD. Quota/bill/account usage hiện tại unknown/null. Giữ13receipts:270 physical generations/470 nativeHTTP khác210effectiveoutputs; original remainingHTTP0, legacy6pending córaw; train40 vẫn204/cap203 FAIL1.

**Kiểm chứng:** **940 tests PASS / 7,05s**, 50 targeted PASS; native dry-run3tiers và factory probe4slots/chặn5 đạt. Notebook31 clean Run All **7 code / 0 errors / 10 bảng / 2,766s**, CLI/shared rebuild/whole groups/lineage/visual PASS. Hai reviewer code/evidence đạt; coordinator tích hợp, chạy fullsuite rồi kernel tuần tự. 2.661 file dữ liệu/notebook cũ giữ hash.

**Chưa live-admitted:** v2/v3 giữ nguyên và bị guard từ chối; v4 validate PASS, response/runtime/claims vắng. Task tiếp `FULL-RESPONSE-RUN/NEXT32` cần metadata/model/Free/quota(input+output), admission, exclusive claims, deadline và RAM trước dispatch. [Report](../2026-12-06/reports/133014-213053-next32-grader-v3-refresh.md) · [Notebook31](../../notebooks/31_next_response_grader_v3_refresh.ipynb) · [Packet-v4](../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/packet-v4/packet.json) · [Verification](../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/verification.json).

**Kiểm cuối PASS:** 2.661 protected files và82tested code/config/test files giữ hash;175Markdown/34notebooks không link thiếu;338file pattern scan không phát hiện credential pattern;diffcheckPASS. HEADd10e350/indextrống, chỉlocal.
<!-- NEXT-REFRESH-END -->


<!-- GRADER-FOLLOWUP-BEGIN -->
**LABEL-01-GRADER-FOLLOWUP — DONE phạm vi triage/sửa hỗ trợ offline, 06/12/2026.** Đã xử lý đủ **12 grading-gap records / 11 IDs**: `strict-output-v3` tự chấm thêm **5** (3 MCQ đúng, 2 tuple sai); **7 giữ unknown/review_required**. Không nới `44.99 = 45`, không lấy box cuối của final mơ hồ. Semantic review bởi subagent assistant khớp 4 đúng / 8 sai; không human/blind, không sửa gold.

Audit **210 responses / 70 train IDs**, tạo **9 derived ledgers**, 5 automatic snapshot changes; giữ original raw/decisions/provenance. Current shared CLI train40 **40 assigned / 0 unknown**, union70 **70 / 0**, nhãn **0:35 / 1:34 / 2:1**. Coverage vẫn70train, còn1.938train/493val/494test; chưa productionlabels hoặc heldoutmetrics.

Notebook30 clean Run All **6 code / 0 errors / 9 bảng / 1 PNG / 3,091s**; CLI/shared parity và visual QA PASS. Đã kiểm 2,587 protected files, drift0; **fullsuite 936 tests PASS / 6,79s**. Ba subagent đã thực hiện parser, math và QA; parser agent tiếp tạo notebook, coordinator thực thi/tích hợp.

**Packet-v2 train32 nay `SUPERSEDED_DO_NOT_LAUNCH`.** Guard bổ sung grader version và4 evaluation code pins; refresh offline đã đạt ở checkpoint mới phía trên; v4 còn cần live admission. Không model/API/generation mới, không reset budget; train40 vẫn204/cap203HTTP FAIL1. [Report](../2026-12-06/reports/125942-833368-train40-grader-followup.md) · [Notebook30](../../notebooks/30_train40_grader_followup.ipynb) · [Verification](../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/verification.json).

**Kiểm cuối PASS:** 2.587 protected files và82tested code/config/test hashes khớp;173Markdown/33notebooks không link thiếu,365file patternscan không credentialpattern, diffcheckPASS. HEADd10e350/indextrống;chỉlocal.
<!-- GRADER-FOLLOWUP-END -->


<!-- NEXT-PACKET-BEGIN -->
**FULL-RESPONSE-BUDGET/NEXT — checkpoint PREP trước grader; packet-v2 nay SUPERSEDED.** Packet-v2 pin **32 train IDs / 31 whole groups**, 8 câu mỗi nguồn, seed42; không trùng ID/nhóm với70câu đã phủ, val493/test494 giữ ngoài scope. Tất cả32mẫu mới `not_reviewed`; coverage thực tế vẫn70train.

**Đề xuất giới hạn:** 96 generations; native160 + auxiliary4 = **164 HTTP**; output reserve327.680; modeled ceiling **2,28USD**, bill/quota hiện tại unknown. Đã đối soát13receipts:270physicalgenerations/470nativeHTTP khác210effectiveoutputs, originalHTTPremaining0. Giữ legacy pending6 đã córaw và actualtrain40 **204/cap203FAIL1**; khôngresetbudget/namespace.

**Kiểm chứng:** 872testsPASS/6,65s (41mới),97targetedPASS; native dry-run3tiers vàfactoryguardprobePASS. Notebook29 cleanRunAll6code/0errors/6tables/3,561s,CLIcoreparity/wholegroups/visualPASS;848protectedfiles/0drift,77testedcode/config/testhasheskhớp. Hai agent nhẹ đã hoàn tất: code reviewer phát hiện2lỗi đã sửa/recheckPASS; metadatareviewPASS với giới hạn đã nêu. Chạyfullsuite rồinotebook tuần tự; peaknotebookprocess-treeRSS345MiB,MemAvailablemin19.000,2MiB(~18,6GiB),0RAMstop.

Khôngmodel/API/generation/productionlabels mới; response roots/runtimeclaims vắng. **Task tiếp: `FULL-RESPONSE-RUN/NEXT32` — live-gated; packet-v4 refresh đã đạt ở checkpoint mới phía trên.** Chạytrain32 là taskgated riêng, cầnmetadata/quota/admission mới vàclaim trước launch. [Report](../2026-12-06/reports/104731-916406-next-response-budget-prep.md) · [Notebook29](../../notebooks/29_next_response_budget.ipynb) · [Verification](../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/verification.json).
<!-- NEXT-PACKET-END -->

<!-- AUX-GUARD-BEGIN -->
**FULL-RESPONSE-AUX-GUARD/PREP DONE — phạm vi offline, 06/12/2026.** Mỗi HEAD/GET được đếm vào cap phụ và shared HTTP counter; journal được ghi bền vững trước khi gửi. Hết cap, timeout hoặc lỗi sẽ dừng; không hoàn lại lượt, tự retry hoặc theo redirect. Setup metadata/catalog đã dùng guard; chẩn đoán Ollama dùng HEAD + GET trực tiếp.

**Kiểm chứng:** 831 tests PASS / 6,70s (36 tests mới); Notebook28 clean Run All 5 code cells / 0 lỗi / 4 bảng / 2,553s; CLI khớp notebook, 3 probes và visual QA PASS. 833 file dữ liệu/response/audit cũ cùng 74 file code/config/test đã kiểm giữ nguyên hash. Không gọi model hoặc metadata thật; actual train40 vẫn **204/cap203 HTTP — FAIL1**.

**Bước sau guard:** packet32 đã được chuẩn bị offline ở checkpoint mới phía trên; chưa launch. Packet tiếp tục phải qua live gates. Guard hiện là interface per-process, không chặn chương trình ngoài. [Report](../2026-12-06/reports/101744-973699-auxiliary-http-guard-prep.md) · [Notebook28](../../notebooks/28_auxiliary_http_guard.ipynb) · [Verification](../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/verification.json).
<!-- AUX-GUARD-END -->

<!-- GIT04-BEGIN -->
**GIT-04 DONE:** PR [#6](https://github.com/Thanh-xyz/pear/pull/6) đã merge bằng Thanh-xyz 2026-12-06T03:17:05Z; content `8e1c3d0`, PRhead `398d633`, merge `d10e350`. Local main fast-forward đúng merge, working tree sạch trước task guard; 70 file code/config/test giữ nguyên hash. GitHub không báo CI checks. Guard sau merge chỉ local. [Report](../2026-12-06/reports/101509-795851-git-train40-publish-merge.md).
<!-- GIT04-END -->

<!-- STATUS-CHECK-BEGIN -->
## PROGRESS-CHECK — đối soát ngày 06/12/2026

**DONE phạm vi kiểm tra trạng thái; tuần02 vẫn PARTIAL.** Đối chiếu dataset V2, 9 physical response sources, 9 review ledgers và 3 train40 receipts: 70/2.008 train IDs có đủ ba tầng (**3,49% train; 2,34% toàn dataset**), audit 70 assigned / 0 unknown, nhãn 0:35 / 1:34 / 2:1. Còn 2.925 IDs = 1.938 train + 493 val + 494 test. Đây là audit development do assistant rà final-only ở đợt trước, không phải production labels hoặc heldout metrics.

Kiểm SHA256 read-only **373 lượt so sánh / 365 file duy nhất, 0 drift / 0 missing**; gồm 346 protected inputs của train40. Sửa 3 mục trạng thái lỗi thời trong progress/week02: batch40 đã thu/rà, remaining sau union70 và task kế tiếp. Không gọi model, review mới, chạy lại pytest/notebook hay thay raw/gold. Test 795 PASS thuộc đợt PREP trước, không phải lượt chạy hôm nay. Tại checkpoint đầu phiên, `FULL-RESPONSE-AUX-GUARD/PREP` còn TODO; task đã đạt ở checkpoint mới phía trên. Budget cũ giữ **204/cap203 HTTP, FAIL1**.

[Report kiểm tra](../2026-12-06/reports/100516-850331-progress-next-task-check.md) · [Verification](../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json).
<!-- STATUS-CHECK-END -->

<!-- TRAIN40-HANDOFF-BEGIN -->
## FULL-RESPONSE-RUN — train40 đã thu/rà; sai lệch budget phụ

Run `150838-633639-full-response-train40`, tuần02. **Collection, review và audit DONE trong scope40; budget tổng PARTIAL vì auxiliary HTTP vượt cap1.** Không đánh dấu full2.995 hoặc production labels đã xong.

| Tầng | Completed | Review đúng | Review sai | Unknown |
|---|---:|---:|---:|---:|
| Local Qwen2.5:3B |40|19|21|0|
| Groq GPT-OSS20B |40|39|1|0|
| Groq GPT-OSS120B |40|40|0|0|

120/120 generations,200/200 nativeHTTP, error0/retry0/pending0. Auxiliary thực tế4/cap3: preflight2 + `ollama ps`2 (HEAD heartbeat và GET `/api/ps`); tổng **204/cap203**. Checkpoint trước đã đếm CLI invocation thành1HTTP; journal đính chính, không reset chi tiêu hoặc che bằng testPASS. [Sai lệch và bằng chứng](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/auxiliary-cap-deviation.json).

New40 gồm39nhóm,10IDs/nguồn,seed42,không trùng ID/nhóm với pilot30. Raw29assigned/11unknown → reviewed40assigned/0unknown,nhãn0:19/1:20/2:1. Union9physical sources: **70trainIDs READY70/0**,nhãn0:35/1:34/2:1;local/flash/pro đúng35/67/68 trên70. Non-monotonic localđúng/Prosai2/70.34finding records/25IDs mới;12grading-gap records. Không sửa raw/gold;assistant context-aware final-only,không human/independent/blind.

RAM available thấp nhất từ khi bật watchdog **8852.8MiB (~8.65GiB)**,ngưỡng3072MiB,2479samples/0stop;workers1/tuần tự. Notebook27 cleanRunAll7code/0error/8tables/2PNG/4.054s,peak kernel208.7MiB,visual/CLI parity/networkguardPASS.346protectedfiles/0drift/0missing;70code/config/testfiles không đổi,nên tái dùng795testsPASS từPREP,không chạy lại fullsuite. Actualoutput40636/409600reserved;public-list modeledUSD0.02328961/reserved2.8401664(ceiling2.85),billed/hardwareunknown.

**Tiếp theo:** grader follow-up đã triage12cases; packet-v4 refresh đã đạt; tiếp theo metadata/quota/admission cho `FULL-RESPONSE-RUN/NEXT32`. Coveragecòn1.938train/493val/494test. Không restart packet đã dùng hết120lượt hoặc tự mở thêm generation. Chưa productionlabels/heldoutbaseline/routertraining.

[Report](../2026-12-05/reports/150838-633639-full-response-train40.md) · [Notebook27](../../notebooks/27_full_response_train40.ipynb) · [Reconciliation](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/collection-reconciliation.json) · [Readiness](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/readiness-execution.json) · [Verification](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json).
<!-- TRAIN40-HANDOFF-END -->

Cập nhật ngay sau mỗi kết quả mới, gồm PARTIAL/FAIL/BLOCKED. [Task tiếp](next-steps.md) · [Lộ trình](project.md).

## FULL-RESPONSE-BUDGET/PREP — DONE phạm vi offline

Run `144727-716013-full-response-budget-prep` sau khi PR #5 merge. Pin **40 train IDs /39 complete groups,10 mỗi nguồn** từ1978eligible ngoài pilot30; ID overlap0/group overlap0,seed42. Val493/test494 giữ ngoài scope. Tất cả40 mới `not_reviewed`; đây là scope dự kiến, **chưa có40responses mới**.

| Tier | Generation cap | Native HTTP cap | Tổng output cap | Modeled USD reserve | Deadline s |
|---|---:|---:|---:|---:|---:|
| Local |40|40|40960|0.00|3600|
| Flash20B |40|80|122880|0.94|3000|
| Pro120B |40|80|245760|1.91|3000|

Tổng120generation/200nativeHTTP +tốiđa3preflightGET,409600output tokens; modeled reserve2.85USD, billed/hardware unknown/null. Cloud tuần tự1RPM,65s nghỉ giữa tiers; giá/contextbound dùng bằng chứng cũ đãpin, phải kiểm lại quota/Free/model metadata trước launch. Input tokens chính xác chưa biết; context131072 chỉ là reservation bound.

**Kiểm chứng:**795tests PASS/6.86s;targeted48PASS;native dry-run3/3 và syntheticbudgetprobes3/3PASS. Notebook26 clean .venv RunAll7code/0errors/10tables/1PNG/2.472s,networkguard/visualQA PASS.306pre-existing protected files giữhash,0drift/0mất; source/raw/ledger/config cũ không đổi. **Generation/API0**, response root vàclaimvắng;khônglabels/training. Các lỗi selector/fixture/Styler ban đầu cótrace vàđãrecovery,khôngnớiguard.

[Report](../2026-12-05/reports/144727-716013-full-response-budget-prep.md) · [Notebook26](../../notebooks/26_full_response_budget_preparation.ipynb) · [Plan](plans/full-response-budget.md) · [Packet](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/packet.json) · [Execution plan](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/execution-plan.json) · [Cumulative budget](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/cumulative-budget.json) · [Verification](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/verification.json).

**Chưa live-admitted.** Native RunLimits chỉ per invocation; chưa có auto-resume. Không chạy lại full caps hoặc đổi namespace để reset. Continuation cần receipt/hash reconciliation, trừ mọi spentattempt/reservation vàelapseddeadline trước packet mới. PREP bắtđầuspent0;10 datasetreceipts cũ150gen/270HTTP làhồsơ khácscope/accountquota,không đồngnghĩapilot90 hoặcremainingquota.

## GIT-03 — PR và merge DONE

PR [#5](https://github.com/Thanh-xyz/pear/pull/5) đã merge bằng Thanh-xyz; merge `afc341266862baff527ff2b51ccc24751d6981c9`, local main đãđồngbộ trướcPREP. Local suite775PASS trướcmerge;GitHub khôngbáoCIchecks,khôngsuybranchpolicytừđó. [Report](../2026-12-05/reports/143913-952435-git-pr-merge.md). PREP/handoff saumerge chỉlocal,chưacommit/push.

## DOCS-04 — DONE

Templates ngoài cùng4files,27tài liệuđãgom;historygiữviewcũ. [Report](../2026-12-05/reports/140942-802874-templates-cleanup.md).

## Model và pilot mới nhất đã xác minh

**PILOT-01-GROQ-V2-RUN DONE — chỉ trong phạm vi 30 train IDs**, run `110654-731957-groq-v2-qualification27`. Có 54 generations mới, reuse 6 cloud responses V2 và local30 trước đó; effective 90/90 outputs hợp lệ, không unknown.

| Tier | Đúng | Sai | Unknown | Tổng |
|---|---:|---:|---:|---:|
| Qwen2.5:3B local | 16 | 14 | 0 | 30 |
| Groq GPT-OSS20B (`flash`) | 28 | 2 | 0 | 30 |
| Groq GPT-OSS120B (`pro`) | 28 | 2 | 0 | 30 |

Shared reviewed audit: **30 assigned / 0 unknown**, nhãn **0:16 / 1:14**, chưa có class 2/3 trong pilot. Review là assistant context-aware final-only, không human/independent/blind. Không suy chất lượng toàn dataset hoặc train router từ mẫu này. Cloud có 7 finding records / 4 question IDs; không sửa gold.

Default đã áp dụng output caps **3072/6144**, dispatch **1 RPM**, giữ model/key/tier definitions. Public-list modeled cost V2 cả 30/tier **0.02270937 USD**; billed fee và hardware cost **unknown/null**. Quota 1.000 RPD / 8.000 TPM là quan sát ở run cũ, cần kiểm lại trước launch.

[Report V2](../2026-12-05/reports/110654-731957-groq-v2-qualification27.md) · [Notebook25](../../notebooks/25_groq_v2_qualification.ipynb) · [Manifest sáu physical sources](../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/pilot-v2-response-sources.json) · [Verification V2](../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/verification.json).

Đợt V2 đã chạy **775 tests PASS**, Notebook25 clean Run All 7 code / 0 lỗi, visual QA PASS. Đây là bằng chứng đợt trước; đợt DOCS-04 chỉ kiểm tài liệu và tính nguyên vẹn, không chạy lại inference/benchmark.

## Dữ liệu hiện hành

- Release `150506-226498-data-registry-v2`: **2.995 câu / 2.932 nhóm**, train/val/test **2.008 / 493 / 494**; MATH 900, ViGSM8K 1.000, ViMathQA 900, VNHSGE 195 (target=null).
- Dataset SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA256 `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.
- 171 dispositions đã compose: 89 fix / 49 quarantine / 33 review; 106 replacement decisions mới đã áp, 101 selected IDs mới có hash-bound review/correction, replacement pending 0. Các scope này có thể giao nhau, không cộng thành coverage.
- Human review theo xác nhận người dùng; chưa có artifact scope/ID/hash/disposition để thống kê coverage. Không yêu cầu review lại toàn bộ vì thiếu hồ sơ. Coverage VN 2.096/2.096 là scope V1 đã đóng, không tự kế thừa cho V2.
- DATA-02/03 và DATA-COMPLETION còn PARTIAL: danh sách 8 targeted MATH IDs chưa có; `math-intermediate_algebra-1026`, `math-precalculus-627` và quarantine/caveat chỉ mở lại khi có evidence mới.

[Release summary](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/release-summary.json) · [Native verify](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/native-verification.json) · [Notebook12](../../notebooks/12_data_registry_v2_release.ipynb).

## Trạng thái tám tuần

| Tuần | Trạng thái | Phần còn thiếu |
|---|---|---|
| [01](weeks/week01.md) | PARTIAL — DATA V2/setup/pilot30 đạt | Hồ sơ review và DATA follow-up còn mở |
| [02](weeks/week02.md) | PARTIAL — pilot30 + batch40 collection/review/audit DONE; union70 train READY | Guard và grader follow-up DONE offline; còn livegates/fullcoverage/productionlabels/routingEDA/heldoutbaseline |
| [03](weeks/week03.md) | TODO — metrics/simulation prep đã có | Router cổ điển và đánh giá trên dữ liệu thật |
| [04](weeks/week04.md) | TODO | Router nâng cao |
| [05](weeks/week05.md) | TODO | Prompt chaining, cache |
| [06](weeks/week06.md) | TODO | Proxy, demo, benchmark |
| [07](weeks/week07.md) | TODO | Phân tích lỗi, ablation, báo cáo |
| [08](weeks/week08.md) | TODO | Buffer, hoàn thiện |

EDA cấu trúc và code metrics/labels/baseline đã kiểm offline; chưa phải routing EDA hoặc model benchmark thật. Còn **2.925 IDs** ngoài union70: **1.938 train + 493 val + 494 test** chưa có coverage ba tầng theo contract V2. Val/test đóng băng, không dùng để chỉnh prompt/model/caps.

## Lịch sử và giới hạn

[Toàn bộ progress trước khi dọn](history/progress-before-layout-2026-12-05.md) · [Task board cũ](history/next-steps-before-layout-2026-12-05.md) · [Dashboard cũ](history/readme-before-layout-2026-12-05.md). Giữ raw/ledger/dataset cũ; missing/error là unknown, không phải model sai hoặc nhãn 3. Chỉ local; chưa commit/push/merge cho đợt này.
