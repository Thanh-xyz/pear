# Tuần 2 (30/11 – 06/12): Chạy 3 tầng → Tạo nhãn → Baseline

> **Trạng thái: PARTIAL — 724/2.995 nhãn train; `val` 71/493, `test` 0/494 (kiểm 15/12/2026 11:45).** **Mốc mới: đã tách job held-out `resumable-labels-heldout-v1` (987 ID = 493 val + 494 test) đang thu nhãn** — trước đây `val`/`test` = 0 vì `ordered_ids` job cũ xếp 1.938 ID train trước val. Chi tiết + bước tiếp: [progress](../progress.md) · [next-steps](../next-steps.md).

- [x] COORD-DS kiểm thử nhỏ qua HMS đạt 3/3 quyết định, chưa thử worker thật hoặc xác minh quota còn lại.

- [x] **LABEL-01/HELDOUT-SPLIT (15/12/2026)**: tách job `resumable-labels-heldout-v1` gồm **987 ID = 493 val + 494 test, 0 train**, `dataset_sha256` riêng `59366858...`, 2.961 slot. Cách làm: thêm `splits=('val','test')` vào `prepare_collection`; tách runtime theo job (`<job>/runtime/`, 13 file + `verify_job_pins`) để job cũ vẫn export được 724 nhãn. Test **36 passed / 3 xfailed**. Provenance 27 artifact (`coord-tasks/T12/heldout-provenance.json`). **Chưa đủ nhãn** — đang thu, `val` 71/493.

<!-- CHUNK19-20261209-BEGIN -->
**LABEL-01/FULL-DATASET — CHUNK 96 DONE sạch (`rc=0`, `704/2.995` nhãn, `2.275` complete, `manual_blocked: false`) & đang chạy tiếp wave chunks 97–100 (14/12/2026).** Lập `free-plan-20261214.json` (`sha256: 912b69fc...`, hạn `2026-12-15T15:12:10+07:00`) + dùng `op-proof-chunk55.json` (`b08a4f8b...`). Chunk 96 (`session a287b7b4...`, `442,9s`, `rc=0`, `worker_reaped=true`): `+24` responses / `+6` nhãn → **704/2.995 nhãn** (`0: 377 / 1: 316 / 2: 7 / 3: 4`, `2.291 unknown`, `2.275` complete / `1` `deferred_local_http_500` / `1` `deferred_cloud_uncertain_transport` / `6.498` pending, `183 findings`, `http: 3.910`, snapshot `02d003b0...`, `label_sha256: 7065b936b6cf...`). Artifact: `data/processed/audits/2026-12-14/label-collection-continuous/chunk-096-cli.json`. Tuần 2 vẫn PARTIAL; đang chạy tiếp tuần tự chunks 97–100. Mốc trước (13/12): [Report Chunks 93–95](../../2026-12-13/reports/213255-583844-pr14-merge-cloud-defer-chunks93-95-and-pr15-publish.md).
<!-- CHUNK19-20261209-END -->

<!-- CONTINUOUS-FULL-BEGIN -->
**LABEL-01/FULL-DATASET — RUNNING_CONTINUOUS, 08/12/2026**, run `135646-587208-continuous-full-labels`, chunk018. Shared reviewed export **226/2.995 nhãn / 2769 unknown**; baseline113. Job **528 completed responses / 907 HTTP / 8247 pending slots**, uncertain=0,blocked=0,manualblock=False. Cùngjob/cumulativecaps,khôngrefund;mọinhãnđãgánởsnapshottrướcgiữnguyên. Receipt/exportsave,workerreaped=True;continuechỉkhiadmissionđạt. Nativebody/semanticreview vànotebookcuốicònlàm,khôngclaimfullLABELDONE. Parserdecisionscũkếthừahash. Localcancelrecovery1eventđãapplyđúngjournalPOST500/cancel/idle;timeoutlocal180sgiữgenerationpayload/pins,125targetedPASS. FreshFreeevidence08/12cópin,remainingquota/resetunknown. Chỉlocal,R2/R3hoãn. Artifact: `data/processed/audits/2026-12-08/135646-587208-continuous-full-labels/state.json`.
<!-- CONTINUOUS-FULL-END -->

<!-- COLLECTION-20261208-BEGIN -->
**LABEL-01/FULL-DATASET — PARTIAL_READY_TO_CONTINUE, 08/12/2026.** Đã thu thêm **24 responses / 8 train IDs / 41 HTTP đều 200 trong 458,656s**. Nhãn tăng **106 → 113/2.995 trên 111 nhóm**; còn **2.882 unknown** = 2.878 IDs chưa thu + 3 incomplete cũ + 1 output vector chưa chấm. Nhãn 0/1/2/3 = **55/56/2/0**; tất cả thuộc train, còn 1.895 train / 493 val / 494 test. Có **30 findings / 25 IDs** (27 kế thừa + 3 mới), không phải 30 dòng lỗi.

**Kiểm chứng:** 141 DB/export/native bodies khớp text/model/usage; 106 nhãn cũ × 97 fields và 118 attempts / 202 HTTP cũ giữ nguyên. 95 pins + 141 native receipt pins và shared/CLI byte parity PASS (exit 2 INCOMPLETE đúng). Hai parser gaps có quyết định assistant kèm ID/hash/provenance; không human/independent semantic review. Notebook47 final clean **5 code / 0 errors / 10 tables / 2,032s**, network denied, kernel shutdown; 10/10 saved tables và 4 visual panels đạt, đủ 24 previews / 95 full hashes. Đã sửa cách hiển thị effective_pred/boolean, giữ trace đầu. Fullsuite gần nhất giữ rõ **1.384 PASS / 1 legacy inventory FAIL**, không chạy lại runtime không đổi. Public modeled cost mới **$0.00920313**; billed/hardware unknown.

**Tiếp:** cùng canonical job hiện **141 complete / 243 HTTP / 8.634 pending**, không blocked/reserved/cooldown; worker đã reap, không daemon. Thu chunk ≤8 IDs/1.800s cùng cumulative caps; giữ 351 physical records, không tự gửi lại 4 response unresolved. Free evidence gốc hết hạn 14:57:11+07 ngày 08/12, sau đó xác minh Billing/pin mới. R2/R3 tiếp tục hoãn; tuần02 vẫn PARTIAL. [Report](../../2026-12-08/reports/133752-495347-label-collection-continuation.md) · [Notebook47](../../../notebooks/47_label_collection_continuation.ipynb) · [Nhãn113](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/reviewed-final/labels.jsonl). Kiểm cuối PASS: 17 documentation tests; link/hash/diff/readback đạt, 451 protected paths có 444 giữ hash + 7 tài liệu đổi đúng scope, không missing; 95 checkpoint pins + 141 native receipt pins không drift. Chỉ local, không stage/commit/push/merge.
<!-- COLLECTION-20261208-END -->

<!-- UNSENT-RECOVERY-BEGIN -->
**Snapshot lịch sử 07/12; hiện trạng mới nhất xem COLLECTION-20261208 phía trên.**
**UNSENT-RECONCILIATION DONE scoped; LABEL-01 PARTIAL_READY_TO_CONTINUE**, run `221656-958167-unsent-reconciliation`. Đã apply 1 audited recovery event; 94 responses, attempts/history/counters và 36 pins cũ giữ nguyên, không reset/refund. Thu tiếp **23 responses /8 IDs /40 HTTP đều200 trong 428,111s**. Job hiện **117 complete /202 HTTP /8.658 pending**, không blocked/reserved/cooldown; worker đã reap.

**Nhãn hiện hành:106/2.995 trên104 nhóm;2.889 unknown**, nhãn0/1/2/3 = **53/52/1/0**. Tất cả106 thuộc train; còn1.902train/493val/494test. Có27 findings/22 IDs (26 kế thừa +1 mới), không phải27 dòng lỗi. Giữ3 incomplete unknown, gồm math-precalculus-737/flash text rỗng; không tự regenerate hoặc coi là nhãn3. Toàn bộ99 nhãn cũ ×97 fields giữ nguyên;117 DB/export khớp,71 pins và shared/CLI byte parity PASS (exit2INCOMPLETE đúng).

**Kiểm chứng:**34 recovery tests/independent preapply QA PASS,4P1 đã đóng. Fullsuite **1.384 PASS /1 legacy inventory FAIL (19,88s)**, guard/packet cũ giữ nguyên. Notebook46 final clean **5 code /0 errors /10 tables /1,327s**, network denied, kernel shutdown; đã xem4 render panels đủ23 previews/71 pins. Initial pandas truncation đã sửa bằng display options và chạy lại; trace ban đầu giữ riêng. Helper đầu dùng nhầm slots.jsonl đã sửa slots.json, final audit PASS. Final checks PASS:17 docs tests/0,19s;209 Markdown/49 notebooks không link thiếu;71 pins và392 protected paths đạt (384 giữ hash,8 docs đổi đúng scope),diffcheck đạt. Independent actual/saved-output QA PASS36/36:117/117 DB-native-export,99nhãn/9.603fields nguyên vẹn,10/10savedtables,23/23previews,71fullpins; không semantic-review claim.

**Tiếp:** thu bounded chunk≤8IDs/1.800s cùng canonical job/caps và còn hạn Free evidence; không lặp recovery đã apply hoặc gửi lại327 physical records. Public modeled cost mới$0.008055; billed/hardware unknown. R2/R3 tiếp tục hoãn. [Report](../../2026-12-07/reports/221656-958167-unsent-reconciliation.md) · [Notebook46](../../../notebooks/46_unsent_reconciliation.ipynb) · [Nhãn106](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/reviewed-final/labels.jsonl).
<!-- UNSENT-RECOVERY-END -->

<!-- COLLECTION-CONTINUE-BEGIN -->
**Mốc99nhãn trước recovery; manualblock đã được giải bằng audited transition theo checkpoint UNSENT-RECOVERY phía trên.**
**LABEL-01/FULL-DATASET — PARTIAL / BLOCKED_PRE_GENERATION_METADATA_TRANSPORT**, run `213521-162283-label-collection-resume`, 07/12/2026. Hiện có **99/2.995 nhãn trên 97 nhóm, 2.896 unknown**; nhãn0/1/2/3 = **50/48/1/0**. Tất cả99 thuộc train; còn1.909train/493val/494test chưa có nhãn. Có **26 findings trên21 IDs** (21 kế thừa +5 từ các chunk trước; chunk mới0), không đồng nghĩa26 dòng lỗi. [Report](../../2026-12-07/reports/213521-162283-label-collection-resume.md).

**Đã tiếp tục thực chạy:** phục hồi75 responses từ phiên trước, review baseline93 nhãn, rồi thu **19 responses mới/7 IDs (6 triples+1 Local), 334,063s**. Có33 HTTP reservations:32 status200 +1 metadataGET không có response; không quan sát429. Cumulative job: **94 completed responses/162 HTTP reservations**, **8.680 pending slots +1 blocked**; không reserved/uncertain hoặc worker còn chạy. Response thiếu/lỗi không phải nhãn3.

**Block cần xử lý:** `vimathqa-vimathqa_test_v1-880/flash`, attempt `3e144be3e0d04b7898cf11e0fe71f6f8`: metadataGET `/models` lỗi trước generation, **0 POST cho attempt này**; exception detail chưa được runner lưu nên root cause mạng vẫn unknown. Giữ manual block và counters; không retry/reset/bypass frozen pins. Hai incomplete2019_48Flash/2019_38Local giữ unknown. Hai decisions geometry741 kế thừa +một Tully7≠60 có provenance/hash; assistant review, không human/independent semantic review.

**Kiểm chứng:** independent actualQA PASS94/94 DB-export-native,41 pins,79 nhãn cũ/7.663 fields nguyên vẹn; shared/CLI byte parity PASS (exit2INCOMPLETE đúng). Notebook45 final clean **5code/0errors/9tables/1,321s**, network denied, kernel shutdown; đã xem4 render panels. Independent saved-output QA **9/9 bảng PASS**, gồm preview19/19 và cảnh báo manual block. Documentation **17 PASS/0,23s**;208Markdown/48notebooks không link thiếu;391 protected paths có382 giữ hash+9 thay đổi đúng scope,0missing/unexpected,41pins/diffcheck đạt. Ghi chú HTML chỉ có bảng đã xử lý bằng full-output export có warning/stream; không rerun notebook. Public modeled cost mới **$0.00291166**, billed/hardware unknown; cumulative reserve$2.20112896 không phải hóa đơn.

**Ưu tiên tiếp:** `LABEL-01/RESUMABLE-COLLECTION/UNSENT-RECONCILIATION` — triển khai/kiểm durable transition cho metadata-only failure, giữ attempt history/counters và có protocol pin-migration rõ ràng trước resume. FullLABEL chưa DONE; R2/R3 tiếp tục hoãn. [Notebook45](../../../notebooks/45_full_label_collection_continuation.ipynb).
<!-- COLLECTION-CONTINUE-END -->

<!-- RESUMABLE-BEGIN -->
**Mốc triển khai trước (27 responses/79 nhãn), giữ làm bằng chứng lịch sử; hiện trạng99 nhãn ở checkpoint phía trên.**
**LABEL-01/RESUMABLE-COLLECTION — DONE implementation + live acceptance, 07/12/2026.** Durable ledger/registry, transport, CLI, supervisor, immutable export và Notebook44 đã triển khai và chạy thật. Fullsuite **1.351 PASS/17,11s**; independent implementation QA **134 PASS/6,41s**, finding auxiliary 429 đã sửa/đóng. Không thay model/prompt/profile hoặc reset old packet/counters.

**Kết quả thật:** 2 chunks (1 + 8 train IDs), **27 response mới /47 HTTP, tất cả200**, không retry/error/429. First chunk7,768s; chunk8 mất435,695s. Snapshot hiện **79/2.995 nhãn /2.916 unknown**; phân bố0/1/2/3 =**40/38/1/0**. 70 nhãn cũ giữ nguyên;21 findings kế thừa,0 finding mới. Đã đọc27 finals/9 câu và lưu assistant observations theo ID/hash; không human/independent semantic review, không override gold/grade.

**Usage/caps:** 5.314 input,2.994 visible output +3.427 reasoning; public modeled actual **$0,00406622**, billed/hardware unknown. Cumulative reserved output92.160 và modeled$0,63903744; HTTP47/18.110, generation27/8.805, aux2/500. Canonical job `data/responses/resumable-labels-v1` còn **8.748 slots /2.916 IDs** (1.929train/493val/494test). No cooldown/manual block hiện tại; quota remaining/reset vẫn unknown. Worker/kernel/server/browser tabs đều kết thúc, không daemon chạy nền.

**Notebook44 PASS:** clean5code/0errors/8tables/1,569s, network denied; đã xem4renderpanels đủ27previewrecords, coverage/usage/pins. Full LABEL task vẫn **PARTIAL_READY_TO_CONTINUE**, chưa phải2.995labelsDONE. Ưu tiên tiếp: tiếp tục cùng job/cumulative caps, chunk≤8IDs/1.800s, regrade/review/export mỗi đợt; R2/R3 tiếp tục hoãn theo yêu cầu LABEL trước.

[Report](../../2026-12-07/reports/145609-780789-resumable-label-collection.md) · [Plan](../plans/resumable-label-collection.md) · [Notebook44](../../../notebooks/44_resumable_label_collection.ipynb) · [Nhãn hiện tại](../../../data/responses/resumable-labels-v1/snapshots/cea26428b1304d70bb86f825b717873d/labels.jsonl) · [Actual audit](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/collection-final-audit.json).
**QA cuối PASS:** 27 DB/native/export hashes và shared byte parity;70 nhãn cũ/6.790 fields giữ nguyên,0 duplicates/0 findings mới,9 whole groups train. Cloud intervals tối thiểu60,004s;2workers đã reap. Reviewer khớp Notebook44savedoutputs,36 input/runtime+6implementation pins; [evidence](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/qa-final.json).
**Kiểm cuối PASS:** 17 documentation tests;204 Markdown/47 notebooks không link thiếu;114 source/config/test freeze pins không drift. 3.309 protected paths:3.308 giữ hash,1 launcher đổi đúng phạm vi; không missing. Diff/index/readback đạt, chỉ local. Link-order FAIL ban đầu tới verification chưa tạo đã được sửa/recheck; giữ trace, không rerun runtime.
<!-- RESUMABLE-END -->

<!-- LABEL-DIAGNOSIS-BEGIN -->
**LABEL blocker đã xác định, 143733-169579-labeling-blocker-diagnosis: runner tự từ chối admission; chưa có generation mới bị provider trả quotaerror.** `quota_admission.py` yêu cầu proof cho native fullinput/framing, exact remaining/reset/quota pools và exclusivity. Fresh [Groq docs](https://console.groq.com/docs/rate-limits) mô tả standard requestheaders=RPD/tokenheaders=TPM và429/retry-after; không lấy TPMheader chứng minh remainingTPD. Đây là design/protocol blocker cần xử lý trong runner, không mặc định buộc user muaquota hoặc xin chứngnhận provider.

**Bước thực hiện để hoàn tất LABEL:** chốt và triển khai contract thu nhỏ từngđợt cópersistentcounters/checkpoint/resume, stop429/quota/deadline/error vàno paid/modelfallback; không âmthầm bypass guard hayresetoldspent. Sau đó thu8775missingresponses→regrade/review→xuất2995nhãn đủ. Đây là checkpoint chẩn đoán trước implementation; collector mới và2 livechunks đã đạt theo checkpoint RESUMABLE phía trên. Oldpacket/caps giữ nguyên. R2/R3 cóthểsoạncode/fixture hoặc thửtrain70 nhưng chưanghiệmthuval/test/generalization; user ưu tiênLABEL trước nênchưa mở routermới. [Report](../../2026-12-07/reports/143733-169579-labeling-blocker-diagnosis.md).
<!-- LABEL-DIAGNOSIS-END -->

<!-- FULL-LABELS-BEGIN -->
**Snapshot export141759 trước collector; hiện trạng79labels ở RESUMABLE phía trên.**
**LABEL-01/FULL-DATASET — PARTIAL/BLOCKED_MISSING_RESPONSES, ưu tiên trước router.** Đã kiểm toàn bộ dataset V2 và xuất bảng đủ **2.995 IDs /2.932 nhóm**: **70 nhãn thực, 2.925 null**, không có nhãn suy đoán. CLI exit2INCOMPLETE đúng dự kiến. Toàn bộ field của70nhãn cũ và ID/gold chuỗi giữ nguyên;21findings/17IDs kế thừa. Inventory13rawJSONL/270physicalrecords chỉ210records khớp contract hiện hành, không tìm thêm ID ngoài70.

**Khoảng thiếu:** **8.775 response slots** =2.925local+2.925Flash+2.925Pro; theo IDs là1.938train/493val/494test. Queue cóID/group/questionhash/model/config, không có nhãn giả. Mục tiêu gắn đủ2995nhãn **chưa đạt**, không gọi export toàn bộrows là all-labelDONE. Tại checkpoint export141759 chưa dispatch; hiện collector đã thu thêm27responses theo protocol mới (xem RESUMABLE phía trên); packet32/spent/caps không thay đổi. R2/R3 tạm hoãn theo ưu tiên người dùng.

**Kiểm chứng:** Notebook43 clean4code/0errors/4tables/2,243s; output/visual và CLI byte+summary parity dưới networkdeny đạt, kernel shutdown. Không sửa runtime/test/config hoặc dữ liệu cũ; không projectAPI/generation mới. Kiểm cuối hash/link/diff ghi trong verification.

[Report](../../2026-12-07/reports/141759-054742-full-dataset-labels.md) · [Bảng đủ2995IDs](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/labels-all.jsonl) · [Thiếu responses](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/missing-response-slots.csv) · [Coverage verification](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/coverage-verification.json) · [Notebook43](../../../notebooks/43_full_dataset_label_coverage.ipynb).
**Final checks:** docs17PASS/0,19s;3285protectedpaths/105testedsourcepins giữnguyênhash. [Verification](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/verification.json). Goal vẫnINCOMPLETE; khônggeneration hoặcGitwrite.
<!-- FULL-LABELS-END -->

**Đối soát task 07/12:** [report](../../2026-12-07/reports/140503-319987-partial-task-closeout.md). LABEL-01 đã xuất70train development; fullcoverage LABEL/EDA và baseline heldout còn chặn bởi2925IDs thiếu responses. Admission-fix implementation DONE; train40 FAIL_CLOSED204/cap203, không chạy lại invocation đã đóng.

<!-- TASK-CLOSEOUT-BEGIN -->
**LABEL-01 train70 export DONE; đối soát tám task hoàn tất — 07/12/2026.** Đã xuất **70 nhãn /69 nhóm /210 targets /0 unknown**, nhãn0/1/2/3 =35/34/1/0; nguồn18/18/17/17. File nhãn giữ ID/gold chuỗi và đầy đủ lineage/review attribution. Đây là development export từ review assistant có sẵn, chưa phải canonical full2995 hoặc review mới. Đối chiếu toàn bộ210targets/70labels và CLI roundtrip khớp;21findings/17IDs kế thừa vẫn giữ.

**Trạng thái rõ hơn:** ADMISSION-FIX implementation DONE offline; quota/reference local DONE nhưng provider proof BLOCKED; train40 FAIL_CLOSED vì204/cap203HTTP (dữ liệu đã thu/review xong, không rerun để xóa lỗi). LABEL/EDA tổng thể vẫn PARTIAL vì còn **2.925 IDs thiếu responses** (1.938train/493val/494test); BASELINE blocked heldout responses; DATA follow-up blocked8IDs/scopehash. Không đổi tiêu chí toàn dự án hoặc mở router mới trong đợt này.

**Kiểm chứng:** Notebook42 clean Run All **4code/0errors/4tables/1,889s**, output đã xem, kernel shutdown đạt; CLI parity dưới network deny. Code runtime giữ nguyên; dùng lại fullsuite1.287PASS theo hash, không lặp tests cũ. Helper ban đầu dùng sai booleanidentity, đã sửa check và giữ trace; nhãn không đổi.

[Report](../../2026-12-07/reports/140503-319987-partial-task-closeout.md) · [Nhãn train70](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/labels-train70.jsonl) · [Notebook42](../../../notebooks/42_train70_label_export.ipynb) · [Export verification](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/export-verification.json) · [Task dispositions](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/task-dispositions.json). Chỉ local; project API/generation mới0, chưa commit/push/merge.
**Final checks:** documentation17PASS/0,22s;3.265protectedfiles và105testedsourcepins giữhash; link/diff/readback tại [verification](../../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/verification.json).
<!-- TASK-CLOSEOUT-END -->

<!-- QUALITATIVE-BEGIN -->
**EDA-01-ROUTING/QUALITATIVE — DONE trong phạm vi 21 ví dụ, 07/12/2026.** Seed42 chọn tối đa10/nhãn từ70train: 10 nhãn0 / 10 nhãn1 / 1 nhãn2; nhãn3 chưa quan sát. Nguồn MATH6 / ViGSM5 / ViMath4 / VNHSGE6. Packet ban đầu21not_reviewed; ledger riêng ghi21assistant_observed sau khi đọc thực toàn văn, cóID/casehash/questionhash/excerpt/notes. Không có quyết định chấm đáp án mới hoặc đổi gold/nhãn.

**Kiểm chứng:** fullsuite **1.139 PASS / 11,15s**, gồm20tests mới; shared/CLI audit +4CSV khớp dưới network deny. Notebook37 clean Run All **7code / 0errors / 5bảng / 21cards / 1,699s**, kernel đã shutdown. QA độc lập tái dựng selection và kiểm21notes,30upstreampins+3codepins,5savedtables/21cards;0finding. Đã xem11Chrome renders, đủ21cards/5bảng/49tagrows; 2.905protectedfiles +84existingPythonfiles và3newcodefiles không lệch hash. Driver notebook ban đầu trỏ sai basename trước khi mở kernel, đã sửa/chạy đạt và giữ trace; không lặp tests/kernel sau prose.

**Giới hạn:** chỉ quan sát đặc trưng câu hỏi trên mẫu train có sẵn; tag có thể chồng lặp, không chứng nhận feature dự đoán nhãn hoặc accuracy toàn bộ. Coverage vẫn70train, còn1.938train/493val/494test; EDA tổng thể PARTIAL, baseline heldout chưa có, provider attestation **BLOCKED_EXTERNAL_EVIDENCE**. Qwen2.5:3B là tầng suy luận local; chưa huấn luyện hoặc có trọng số mới.0API/generation/training mới; chỉ local, chưa stage/commit/push/merge.

[Report](../../2026-12-07/reports/082648-380944-train70-qualitative-examples.md) · [Notebook37](../../../notebooks/37_train70_qualitative_examples.ipynb) · [Audit](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/analysis/audit.json) · [QA](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/agent-qa-final.json) · [Verification](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/verification.json) · [Plan](../plans/train70-qualitative.md).

**Kiểm cuối PASS:** 191 Markdown / 40 notebooks không thiếu local link; tracked/new-file diff check đạt. Đã đọc lại9file bàn giao/tracking/index;20file kiểm prefix credential đã biết không finding. Hash code/notebook/packet/ledger giữ nguyên; không rerun tests/kernel sau prose.
<!-- QUALITATIVE-END -->


<!-- TRAIN70-EDA-BEGIN -->
**EDA-01-ROUTING/TRAIN70-DIAGNOSTIC — DONE trong phạm vi train70, nghiệm thu 07/12/2026.** Audit + 11 CSV và Notebook36 đã chốt: 70 train IDs / 69 nhóm / 210 responses; nguồn 18/18/17/17, nhãn 0:35 / 1:34 / 2:1. Local/Flash/Pro đúng 35/67/68 trên 70; có 2/70 câu local đúng nhưng Pro sai. Giữ riêng 21 response findings / 17 IDs kế thừa với 0 finding QA mới.

**Kiểm chứng:** tái sử dụng bằng chứng đã pin: 25 targeted tests PASS, Notebook36 clean Run All 7 code / 0 lỗi / 12 bảng / 4 hình. Phiên này QA độc lập kiểm 50 hash, 12 bảng và 4 PNG khớp; đã xem 7 Chrome renders phủ đủ bảng và 48 dòng token summary. Fullsuite **1.118 PASS / 1 FAIL** do thiếu README ngày mới; đã sửa mục lục và recheck **17tests tài liệu PASS / 0,16s**, giữ trace, không báo một lượt fullsuite green. 2.873 protected files + 91 code/config/test cũ + 3 file EDA mới và audit/11 CSV không lệch hash. Kiểm 189 Markdown / 39 notebooks không thiếu local link; diff và đọc lại bàn giao PASS. Source/tests/Notebook36 không đổi trong phiên; không rerun kernel/collection.

**Phần còn:** EDA tổng thể PARTIAL; coverage 70/2.008 train (3,49%), còn 1.938 train / 493 val / 494 test. Baseline heldout và production labels chưa có; provider attestation vẫn **BLOCKED_EXTERNAL_EVIDENCE**. Cloud cost chỉ là ước tính trong log, billed/hardware unknown; latency gồm limiter/counting/retries. Bước tiếp ở next-steps; không lặp diagnostic đã chốt. Chỉ local, 0 API/generation mới, chưa stage/commit/push/merge.

[Report](../../2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md) · [Notebook36](../../../notebooks/36_train70_routing_diagnostic.ipynb) · [Audit](../../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/analysis/audit.json) · [QA](../../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/agent-qa-resume-final.json) · [Verification](../../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/verification.json) · [Plan](../plans/train70-routing-diagnostic.md).
<!-- TRAIN70-EDA-END -->


<!-- GIT05-BEGIN -->
**GIT-05 — DONE:** [PR#7](https://github.com/Thanh-xyz/pear/pull/7) MERGED bằngThanh-xyz lúc22:04:32VN, merge`2aee1fd14076b74faf5cda3ae6be4618407a26ed`. Published61files/contentf7633ff/head3f878f1; exactheadguard, khôngforce/adminbypass. GitHub0checks, khôngtuyênCIPASS. Localmain đãfastforward/sạch trướccontinuation,91testedcodehashes giữnguyên.

**GIT-06 — DONE:** [PR#8](https://github.com/Thanh-xyz/pear/pull/8) MERGED 07/12/2026, merge `31e5c784f6a710f40f14d6ab34ac65168d8de38f`; 41 files. GitHub không báo CI checks. [Report](../../2026-12-07/reports/102057-247763-git-pr-merge-closeout.md).

**Kiểm chứng:** full1094PASS/9,86s; fixturefresh-export69PASS/1optionalSKIP (local70PASS); QA findingHIGH đãđóng bằngcoordinatorcode/hash+testevidence, independentfinalreview unavailable đãghi rõ.2853protected0drift;secret/index/link/diffPASS; ignoreddata/.env khôngpublish. Providerattestation vẫnblocked, khônginference mới. Tiếp EDA-01-ROUTING/TRAIN70-DIAGNOSTIC offline. [Report](../../2026-12-06/reports/215104-494415-git-admission-evidence-publish.md) · [Plan](../plans/git-admission-evidence-publication.md).
<!-- GIT05-END -->


<!-- PROVIDER-EVIDENCE-BEGIN -->
**PROVIDER-EVIDENCE — DONE trong phạm vi metadata; NEXT32 vẫn BLOCKED_EXTERNAL_EVIDENCE.** Run `205920-193858-provider-evidence-probe` thực chạy một lượt lúc 21:34:30 VN, 06/12: **2 GET / 2×200 / 0,406s; generation0, output0, questions0, claims0**. GPT-OSS20B và120B active, context131072/maxcompletion65536; Ollama qwen2.5:3b có digest đã pin. Cả19 rate/reset/retry fields trong allowlist đều vắng ở catalog response; remainingTPD/reset/framing vẫn null. Catalog không attest quota pool hoặc inference.

**Kiểm chứng:** 19 scoped mock checks PASS sau sửa fixtureclose (trace FAIL giữ riêng); independent QA actual/receipt/11 primary snapshots PASS,0finding. Notebook35 clean Run All **5code/0errors/8tables/1,218s**, audit CLI parity dưới network deny, kernel shutdown; visual4Chrome panels/8tables PASS, tabs đã đóng; documentation17PASS/0,16s; final hash/link/diff PASS. Existing2822 protected và91code/config/test files không drift. Full1094PASS của đợt trước chỉ reuse theo hash, không rerun.

**Research:** đã rà API reference và17SDKmethods, chưa thấy documented count-only/Freequotaquery trong phạm vi này. Metrics là Enterprise, không probe; requestheaders=RPD/tokenheaders=TPM. Raw SDK pin contentSHA/ETag/time; commitunknown do publicGitHub429. Không suy endpoint chưa công bố không tồn tại.

**Task tiếp: `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-ATTESTATION` — BLOCKED_EXTERNAL_EVIDENCE.** Cần provider proof cho full native input/framing của đúng Responses payload trên cả2cloudmodels, current daily remaining/reset/pool và bounded concurrent organization usage. Không lặp GET/tokenizer/PREP/tests để thay bằng chứng này. Metadata snapshot cần refresh khi đủ proof theo contract tương lai. **2HTTP evidence đã spent, phải reconcile trước live; không grant164+extras hoặc reset/refund.** Packet32/70pins/roots/4claims giữ nguyên, coverage70train; train40 vẫn204/cap203HTTP FAIL1. Billed/hardware unknown.

[Report](../../2026-12-06/reports/205920-193858-provider-evidence-probe.md) · [Notebook35](../../../notebooks/35_provider_metadata_evidence.ipynb) · [Audit](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/provider-evidence-audit.json) · [QA](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/agent-qa-final.json) · [Plan](../plans/provider-evidence-probe.md). Chỉ local, không stage/commit/push/merge.

**Kiểm cuối PASS:**2822protected/91runtime-config-tests giữhash;183Markdown/38notebooks không thiếu local link,327file credential-pattern scan không finding;diffcheckPASS. Packet70pins/roots/4claims đúng, HEADd10e350/indextrống;chỉlocal. [Verification](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/verification.json).
<!-- PROVIDER-EVIDENCE-END -->

<!-- QUOTA-PROOF-BEGIN -->
**FULL-RESPONSE-NEXT/ADMISSION-FIX/QUOTA-PROOF — PARTIAL: local-reference evidence DONE; provider evidence còn BLOCKED.** Run `200954-469378-quota-proof-evidence` đã tải4officialHFassets (27.900.469bytes, khôngweights) tại revision`b5c939de8f754692c1647ca79fbf85e8c1e70f8a`, lưulicense/hash;3tooldeps cài riêng/tmp, khôngđổi.venv/requirements.

**120B local reference:** packet32 input6855 + outputreserve196608 =203463; proposal28 input5844 + output172032 =177876. Đây làLOCAL_REFERENCE_COUNTS_NOT_PROVIDER_ATTESTED: khôngsuyactualGroq32vượtquota, khôngadmit28, khôngreusecho20B. Cả32ID/messagehashes/31wholegroups và28/27groups khớp; khôngtạo28packetmới.

**Kiểm chứng:** fullsuite **1094PASS/7,47s**, independentQA new16PASS/0,37s/0finding; sharedCLIexactparity dưới networkdeny. Notebook34 clean **6code/0errors/10tables/1PNG/2,708s**, visual4panelsPASS sau sửalegend đèbar; tracebeforefixgiữriêng. Kernelshutdown.

ConsoleđãđọcFree$0CurrentPlan, org30RPM/1000RPD/8000TPM/200000TPD mỗiGPT-OSS, projectinherits; TPMhoverchỉ8000/khôngsplitbreakdown. Dec6UTCUI0request/input/output nhưnglag15phút, **khôngphải exactremaining/reset**. Browser tabsđãđóng. CònGroqframing/nativecount, currentremaining/reset/pool/concurrentusage vàfreshmodelmetadata; **NEXT32 vẫnBLOCKED**. ProjectHTTP0/generation0/newresponse0/claim0, coverage70train;unknownkhôngquythành0.

[Report](../../2026-12-06/reports/200954-469378-quota-proof-evidence.md) · [Notebook34](../../../notebooks/34_quota_proof_evidence.ipynb) · [Audit](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/quota-evidence-audit.json) · [QA](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/agent-qa-token-final.json) · [Verification](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/verification.json) · [Plan](../plans/quota-proof-evidence.md). Task tiếp chỉbổsungprovider/account evidence; khônglặplocaltokenizer/oldPREP hoặccollectionđãđóng. Chỉlocal.

**Kiểm cuối PASS:**2772protectedfiles và88runtime/config/testfiles cósẵn giữhash,91testedfiles đãpin; documentation17PASS/0,16s,181Markdown/37notebooks khôngthiếulocallink. Knowncredential-patternscan309files khôngfinding; tracked/newfilediffcheckPASS. Packet70pins/roots/4claimsvắng; HEADd10e350/indextrống/localonly. Khôngreruncode/kernel sau khi chỉ sửa prose.
<!-- QUOTA-PROOF-END -->

<!-- ADMISSION-FIX-BEGIN -->
**FULL-RESPONSE-NEXT/ADMISSION-FIX — PARTIAL: implementation/QA offline DONE; real quota proof chưa đủ.** Run `194342-295174-next-admission-fix` đã tạo launcher packet-driven và validator quota; đóng **5legacyfindings +5integrationgaps**, independentQA **138targetedtestsPASS/0,97s**,0findingmở. Bind packet/caps/4claims/frozenproof, clockgốc/sharedauxjournal, watchdog/stopgate, terminate→kill→reap vàworkerartifact-only; kiểm receipt/raw/journal vàusage so proofbound.

**Kiểm chứng:** fullsuite đầu **1077PASS/1FAIL/7,79s**; lỗi duy nhất là Notebook33 link tới report chưa tạo. Đã tạo report, recheck đúngnavigationtest **1PASS/0,13s**; giữtrace, khôngreruncode vìprose. Native3tiersdryrun/CLIverify/probemissingproofPASS. Notebook33 clean **6code/0errors/12tables/1,651s**, sharedCLIparity/visual4rendersPASS, đọc đủ32IDs. Không dùng testmock thaybằngchứngquota thật.

Packet32/31wholegroups/8mỗi nguồn/70pinrows giữ nguyên; khôngpacket28mới. **NEXT32 vẫn BLOCKED_BEFORE_DISPATCH**: thiếu nativeinput/framing vàcurrentremaining/reset/pool/concurrentusage/exclusivity/freshmodelFreeproof. Probe từchối trướcclient/claims, runtime/response rootsvắng; **projectHTTP0/generation0/newresponses0/claims0**, coverage70train; bill/quota hiệnunknown/null. Train40giữ204/cap203HTTP FAIL1.

[Report](../../2026-12-06/reports/194342-295174-next-admission-fix.md) · [Notebook33](../../../notebooks/33_next_admission_fix.ipynb) · [Audit](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/admission-fix-audit.json) · [QA](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/agent-qa-final.json) · [Verification](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/verification.json) · [Plan](../plans/next-admission-fix.md). Task tiếp chỉ hoànthiệnrealproof củaADMISSION-FIX, khônglặpPREP/tests/collectionđãđóng; localonly.

**Kiểm cuối PASS:** 2.729 protected files và 82 file code/config/test có sẵn giữ nguyên hash; 88 file đã test không đổi. Documentation17PASS; 179Markdown/36notebooks không thiếu local link, known-credential-pattern scan303files không finding; tracked/new-file diffcheckPASS. HEAD`d10e350`, indextrống, chỉlocal. Trace fullsuite1077PASS/1linkFAIL và navigation recovery giữ riêng; không báo một lượtfullsuitegreen.

**Handoff readback PASS:** đã đọc lại9file report/tracking/plan/index;4trackingviews trỏ đúng report hiện hành,0local link thiếu. Điều chỉnh scope của check tựđộng về đúngtrackingviews; traceở`final-readback.json`.
<!-- ADMISSION-FIX-END -->

<!-- NEXT32-LIVE-BEGIN -->
**FULL-RESPONSE-RUN/NEXT32 — BLOCKED_BEFORE_DISPATCH.** Đã kiểm admission ngày06/12: tài khoản Free $0; project kế thừa **30RPM/1.000RPD/8.000TPM/200.000TPD** cho mỗi GPT-OSS. Public models/pricing khớp profile. Quota còn lại, reset window, exact input tokens và server framing chưa xác minh; usage UI có độ trễ tốiđa15phút. Authenticated catalog/local digest chưa probe.

Pro32×6.144=**196.608output**, chỉ còn**3.392input** nếu200.000TPD chưa dùng. Prompt32 có12.399chars/16.177UTF8bytes; bytebound+output vượtquota **không chứng minh actual sẽ vượt**, nhưng chưa có bằng chứng đủ để admit. QA phát hiện5điểm cần sửa khi dùng launchertrain40 cho packet mới: schema/caps/claims, cleanup timeout, auxiliary/clocks, RAMwatchdog vàtracking.

Đã kiểm70pins và32IDs/31wholegroups/8source; **projectHTTP0/generation0/newresponses0/claims0**, coverage vẫn70train. Proposal**28IDs/27groups/7source** có13.523contentbytes+172.032Prooutput=185.555, chỉconditional trước framing/priorusage; packet32 giữ nguyên. Ba subagent đã hoàn tất reviewcode/quota/input/Notebook32; QA cuối tái dựng audit khớp100%.

**Notebook32 PASS:** clean6code/0errors/7bảng/1,403s; đã xem3Chrome renders, đọc đủ32IDs. Fullsuite940PASS thuộc đợt trước, không chạy lại runtime vì không đổi code. [Report](../../2026-12-06/reports/151710-062944-next32-live-admission.md) · [Notebook32](../../../notebooks/32_next32_live_admission.ipynb) · [Admission audit](../../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/admission-audit.json) · [Plan](../plans/next32-live-admission.md).

**Trace kiểm link ban đầu đã đóng:** lượt đầu phát hiện1link tới chính verification.json trước khi file được ghi; sau khi tạo file, recheck đã PASS. Giữ bằng chứng trong `verification-first-link-order.json`; không chạy lại pytest/kernel/model.

**Kiểm cuối PASS:**2.700protectedfiles/82testedcode-config-testfiles giữhash;177Markdown/35notebooks không link thiếu sau recheck,0credentialpattern trong phạm vi327files đã scan;diffcheckPASS. Trace link-order ban đầu giữriêng. HEADd10e350/indextrống; chỉlocal. Admission vẫnBLOCKED, task tiếp ADMISSION-FIX; khôngprojectAPI/generation.
<!-- NEXT32-LIVE-END -->

<!-- NEXT-REFRESH-BEGIN -->
**FULL-RESPONSE-BUDGET/NEXT-REFRESH — DONE offline.** Packet-v4 pin grader `strict-output-v3`, 9 derived review ledgers và 9 file quyết định gốc: **70 pin rows / 61 paths** đã đối chiếu. Scope giữ **32 train IDs / 31 whole groups**, 8 câu mỗi nguồn, seed42; ID/group overlap với prior70 bằng0. Tất cả32 mẫu mới `not_reviewed`; coverage thực vẫn70 train.

**Đề xuất:** 96 generations; native160 + auxiliary4 = **164 HTTP**; output reserve327680; modeled required2,27213312 USD / ceiling2,28 USD. Quota/bill/account usage hiện tại unknown/null. Giữ13receipts:270 physical generations/470 nativeHTTP khác210effectiveoutputs; original remainingHTTP0, legacy6pending córaw; train40 vẫn204/cap203 FAIL1.

**Kiểm chứng:** **940 tests PASS / 7,05s**, 50 targeted PASS; native dry-run3tiers và factory probe4slots/chặn5 đạt. Notebook31 clean Run All **7 code / 0 errors / 10 bảng / 2,766s**, CLI/shared rebuild/whole groups/lineage/visual PASS. Hai reviewer code/evidence đạt; coordinator tích hợp, chạy fullsuite rồi kernel tuần tự. 2.661 file dữ liệu/notebook cũ giữ hash.

**Chưa live-admitted:** v2/v3 giữ nguyên và bị guard từ chối; v4 validate PASS, response/runtime/claims vắng. Task tiếp `FULL-RESPONSE-RUN/NEXT32` cần metadata/model/Free/quota(input+output), admission, exclusive claims, deadline và RAM trước dispatch. [Report](../../2026-12-06/reports/133014-213053-next32-grader-v3-refresh.md) · [Notebook31](../../../notebooks/31_next_response_grader_v3_refresh.ipynb) · [Packet-v4](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/packet-v4/packet.json) · [Verification](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/verification.json).

**Kiểm cuối PASS:** 2.661 protected files và82tested code/config/test files giữ hash;175Markdown/34notebooks không link thiếu;338file pattern scan không phát hiện credential pattern;diffcheckPASS. HEADd10e350/indextrống, chỉlocal.
<!-- NEXT-REFRESH-END -->


<!-- GRADER-FOLLOWUP-BEGIN -->
**LABEL-01-GRADER-FOLLOWUP — DONE phạm vi triage/sửa hỗ trợ offline, 06/12/2026.** Đã xử lý đủ **12 grading-gap records / 11 IDs**: `strict-output-v3` tự chấm thêm **5** (3 MCQ đúng, 2 tuple sai); **7 giữ unknown/review_required**. Không nới `44.99 = 45`, không lấy box cuối của final mơ hồ. Semantic review bởi subagent assistant khớp 4 đúng / 8 sai; không human/blind, không sửa gold.

Audit **210 responses / 70 train IDs**, tạo **9 derived ledgers**, 5 automatic snapshot changes; giữ original raw/decisions/provenance. Current shared CLI train40 **40 assigned / 0 unknown**, union70 **70 / 0**, nhãn **0:35 / 1:34 / 2:1**. Coverage vẫn70train, còn1.938train/493val/494test; chưa productionlabels hoặc heldoutmetrics.

Notebook30 clean Run All **6 code / 0 errors / 9 bảng / 1 PNG / 3,091s**; CLI/shared parity và visual QA PASS. Đã kiểm 2,587 protected files, drift0; **fullsuite 936 tests PASS / 6,79s**. Ba subagent đã thực hiện parser, math và QA; parser agent tiếp tạo notebook, coordinator thực thi/tích hợp.

**Packet-v2 train32 nay `SUPERSEDED_DO_NOT_LAUNCH`.** Guard bổ sung grader version và4 evaluation code pins; refresh offline đã đạt ở checkpoint mới phía trên; v4 còn cần live admission. Không model/API/generation mới, không reset budget; train40 vẫn204/cap203HTTP FAIL1. [Report](../../2026-12-06/reports/125942-833368-train40-grader-followup.md) · [Notebook30](../../../notebooks/30_train40_grader_followup.ipynb) · [Verification](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/verification.json).

**Kiểm cuối PASS:** 2.587 protected files và82tested code/config/test hashes khớp;173Markdown/33notebooks không link thiếu,365file patternscan không credentialpattern, diffcheckPASS. HEADd10e350/indextrống;chỉlocal.
<!-- GRADER-FOLLOWUP-END -->


**FULL-RESPONSE-BUDGET/NEXT PREP lịch sử; packet-v2 nay SUPERSEDED:** packet-v2 train32/31groups,8/source/overlap0;872tests,Notebook29,native3tiers,factoryprobe,2lightagentreviews/ownerfixes,visual vàhash848PASS. Chưa liveadmission/generation. [Report](../../2026-12-06/reports/104731-916406-next-response-budget-prep.md).

**Guard hiện hành DONE offline:**831tests/Notebook28/CLI3probes/833protectedhashes/visualPASS. Packettrain32 đãchuẩnbị;task tiếp `FULL-RESPONSE-RUN/NEXT32` live-gated;tuần02vẫnPARTIAL,chưafullcoverage/productionlabels/heldoutbaseline. [Report](../../2026-12-06/reports/101744-973699-auxiliary-http-guard-prep.md).

**GIT-04 DONE:** PR#6/merge`d10e350` đã xác minh; bắt đầu guard offline sau merge. [Report](../../2026-12-06/reports/101509-795851-git-train40-publish-merge.md).

<!-- STATUS-CHECK-BEGIN -->
**Đối soát đầu phiên 06/12/2026 — tuần02 vẫn PARTIAL:** pilot30 + batch40 = 70 train IDs có đủ ba tầng; audit 70 assigned / 0 unknown, chưa production labels. Còn 1.938 train / 493 val / 494 test. Đã sửa dòng task hiện hành từ RUN sang `FULL-RESPONSE-AUX-GUARD/PREP`; khi đó task guard còn TODO và nay đã đạt offline theo checkpoint phía trên. Budget train40 giữ FAIL1 HTTP. Kiểm read-only 373 SHA256/365 file không lệch; không inference, pytest hay notebook Run All mới. [Report](../../2026-12-06/reports/100516-850331-progress-next-task-check.md) · [Verification](../../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json).
<!-- STATUS-CHECK-END -->

<!-- TRAIN40-HANDOFF-BEGIN -->
## Checkpoint train40 hiện hành

Collection/review/audit DONE40IDs/39groups,seed42:local19correct/21incorrect,flash39/1,pro40/0;unknown0.120completed/error0/retry0/pending0. Union70trainIDs READY,nhãn0:35/1:34/2:1;non-monotonic localđúng/Prosai2/70,không phải heldoutmetric.

Native120generations/200HTTP đúng cap;auxiliary4/cap3 **FAIL1**,total204/cap203 doOllamaCLI HEAD+GET. Không đánh dấu ngân sách tổng PASS. RAMmin8852.8MiB/0stop;Notebook27 clean7code/0error/8tables/2PNG/visualPASS,346protectedhasheskhớp;795testsPREPđược tái dùng vìcodekhôngđổi. Full2.995/productionlabels/heldoutbaseline vẫnTODO.

[Report](../../2026-12-05/reports/150838-633639-full-response-train40.md) · [Notebook27](../../../notebooks/27_full_response_train40.ipynb) · [Verification](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json). Packettrain32 đãchuẩnbị;packet-v4 refresh đã đạt;execution còn live-gated.
<!-- TRAIN40-HANDOFF-END -->

**GIT-03 DONE:** PR [#5](https://github.com/Thanh-xyz/pear/pull/5) đã merge bằng Thanh-xyz vào `main` (`afc3412`) trước PREP. **FULL-RESPONSE-BUDGET/PREP DONE offline:** batch40 train IDs/39 nhóm,10 câu mỗi nguồn; native dry-run3/3, synthetic budget probes3/3, full795tests và Notebook26 PASS. Generation/API0; execution vẫn cần live gates. [Report](../../2026-12-05/reports/144727-716013-full-response-budget-prep.md).

**Trạng thái hiện hành tuần02:** pilot30 + batch40 đã collection/review/audit, union70 train IDs READY; full response coverage, production labels, routing EDA và baseline val/test còn TODO. Guard `FULL-RESPONSE-AUX-GUARD/PREP` đã DONE offline; packettrain32 đãchuẩnbị,task tiếp là `FULL-RESPONSE-RUN/NEXT32` (live-gated) theo [next-steps](../next-steps.md). Không restart packet train40 đã đóng.

<!-- GROQ-V2-RUN-BEGIN -->
**PILOT-01-GROQ-V2-RUN DONE — train30 valid coverage**, `110654-731957-groq-v2-qualification27`.54newgeneration/retry0/error0; reuse3V2/tier, mỗi cloud30completed/0unknown. Flash28đúng/2sai;Pro28đúng/2sai. Localreuse16đúng14sai. Reviewed join30assigned/0unknown,labels{'0': 16, '1': 14};khôngproductionlabels/full2995/training. Defaultcaps3072/6144/1RPM đãápdụng,models/keys/tiergiữnguyên;fingerprintkhớpV2. 775 passed in 7.93s;Notebook25clean/visualPASS. Billedfeeunknown/null;modeledcost0.02270937USD. [Report](../../2026-12-05/reports/110654-731957-groq-v2-qualification27.md) · [Notebook25](../../../notebooks/25_groq_v2_qualification.ipynb).
Kiểm hash đã đối chiếu: chỉ config thay đổi trong2164protectedinputs, session lifecycle cóadmissionfieldsnguyênvẹn. Bốn linkNotebook25 mới thiếu thưmục đãsửa;traceverificationFAILbanđầuđượcgiữ,khôngrerunmodel/tests.

**Kiểm cuối PASS:**2164protectedinputs/2163giữhash/chỉmodels.yamlđổicóchủđích;54newgeneration/108nativeHTTPđãđốisoát.1387locallinks/0broken,398filessecret-scan/0leak,`.env`ignored0600,diffcheckPASS. [Verification](../../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/verification.json). Chỉlocal,khôngstage/commit/push/merge.
<!-- GROQ-V2-RUN-END -->

<!-- GROQ-V2-REVIEW-BEGIN -->
**Review V2 hoàn tất — 54/54 bản ghi mới đã đối chiếu:** Flash 27 (26 đúng/1 sai/0 unknown), Pro 27 (26 đúng/1 sai/0 unknown). Assistant context-aware final-only, không human/independent. Sáu đáp án calibration cũ giữ riêng. [Evidence](../../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/review-current-summary.json). Đã đóng raw files, bind SHA/ledger và xác minh shared join.
<!-- GROQ-V2-REVIEW-END -->

<!-- CLOUD-PILOT-BEGIN -->
*Mốc V1/calibration trước qualification; trạng thái hiện hành ở checkpoint V2 phía trên.*
**PILOT-01-GROQ: thu V1 DONE; nghiệm thu PARTIAL.** Cùng 30 train IDs/tier: Flash 23 completed (22 đúng/1 sai), 7 incomplete; Pro 27 completed (27 đúng/0 sai), 3 incomplete; API error0/retry0. Raw view20 assigned/10 unknown; assistant-reviewed view23 assigned/7 unknown, labels {0:14,1:9} chỉ cho audit train. Sáu physical sources/hash/ledger riêng; không sửa raw/gold. Không suy accuracy toàn bộ từ completed subset. [Report V1](../../2026-12-05/reports/102130-985988-groq-pilot-continuation26.md).

**Output-budget calibration DONE — scope3×2**, `103246-096191-groq-output-budget-calibration`: output3072/6144,6/6 completed/0 API error; mỗi tầng2 đúng/1 sai, Pro1 parser gap được semantic review. Ba case chọn từ incomplete của cả hai tầng; không độc lập/blind/human, không merge V1/V2. Modeled public-list cost V1 0.02278471 USD, calibration0.00620977 USD; bill thực tế unknown/null. Chưa nghiệm thu30 với V2, chưa chạy2.995 hoặc train router. [Report calibration](../../2026-12-05/reports/103246-096191-groq-output-budget-calibration.md). [Notebook24](../../../notebooks/24_groq_pilot_and_output_budget.ipynb) clean7code/0error/7tables/1PNG/visual PASS; GPT key giữ nguyên/vendor403 vẫn chặn script.

V2-preparation initial harness FAIL đã recovery: giữ failure artifact; Flash CLI exit0/stdoutkhôngretained, selection đọc lại shared loader; Pro CLI exit0/outputretained.0API,khôngrerunFlash/model.

**PILOT-01-GROQ-V2-PREP DONE — offline:**3existing+27remaining mỗi tầng, overlap0/union30, native dry-run và fingerprint PASS,0API; source root mới chưa tạo. Packet `data/processed/audits/2026-12-05/103246-096191-groq-output-budget-calibration/qualification-preparation`. ExecutionV2 chưa chạy; phải tuần tự1RPM/caps theoplan.

**Bàn giao kiểm chứng PASS:** 1.909 baseline files:1.907 giữ hash, chỉ2filecode sửa có chủ đích; dataset/raw/ledger/config cũ không drift.775testsPASS tái dùng; Notebook23–24 clean/visualPASS;1.351 local links/0broken +postwrite11verificationlinks/0broken,442files secret scan/0leak,`.env`ignored0600,`git diff --check`PASS. [Verification](../../../data/processed/audits/2026-12-05/101031-246292-local-review-multisource-completion/verification.json). Chỉlocal,khôngstage/commit/push/merge.
<!-- CLOUD-PILOT-END -->

<!-- RESUME-REVIEW-BEGIN -->
**LOCAL24-REVIEW / MULTISOURCE DONE — local30scope**, `101031-246292-local-review-multisource-completion`. New24review13correct/11incorrect, goldmatches24/goldchange0;18findings/13IDs. Raw30local14correct/10wrong/6unknown→reviewed16correct/14wrong/0unknown;labels0/unknown30khiphạmvi chỉlocal. Hai physicalsources/ledgersgiữhash,recordnumberkhôngđổi. NativeCLI67targeted/full775testsPASS;Notebook23 clean7code/0errors/6tables/1PNG/visualPASS. Khônghuman/independent/blindreview,khôngrerunlocal. Cloudpilot V1 vàcalibration đãđóng; xemcheckpointcloud riêng. [Report](../../2026-12-05/reports/101031-246292-local-review-multisource-completion.md).
<!-- RESUME-REVIEW-END -->

<!-- FREE-INTEGRATION-BEGIN -->
*Mốc integration trước pilot; kết quả mới nhất ở checkpoint CLOUD phía trên.*
**MODEL-01-FREE-INTEGRATION DONE — technical/config/setup scope**, `094318-106472-free-model-plan-integration` (05/12/2026). **Default: local Qwen2.5:3B → Groq GPT-OSS20B → Groq GPT-OSS120B**, Groq Billing Free/$0/CurrentPlan đã xác minh. Hai cloud native setup PASS39; reuse local evidence với fingerprintkhớp, không rerun. OpenRouterfree Lightning/Ultra nativePASS39, còn46/50lượtngày/balance0USD; profile opt-in riêng, không autođổi model. GPT key được userxácnhậngiữnguyên; credit2032.1078353USD của provider, nhưng403`client_not_allowed` chặnscript/SDK. **759testsPASS/6.06s;Notebook22 clean6code/0errors/6tables/visualPASS;dryrun30IDs/tier,labels0**, chưa datasetpilot. Public-list modeled cost tách billedfeeunknown; giữcácguard. Tuần01/02 vẫnPARTIAL, review24/multisource còn dở. [Plan](../plans/free-model-integration.md) · [Report](../../2026-12-05/reports/094318-106472-free-model-plan-integration.md).
<!-- FREE-INTEGRATION-END -->

<!-- PROVIDER-AUDIT-BEGIN -->
**MODEL-01-PROVIDER-AUDIT DONE — API scope; Groq/Gemini USD unknown** (2026-12-05, `092923-998071-provider-key-credit-audit`). Auth3/3;7GET +8bounded generation attempts/4PASS/4FAIL trên6models, không benchmark. Gemini Flash-Lite3.5 PASS;3.8=503→timeout. Groq GPT-OSS20B/120B PASS,headers1000RPD/8000TPM. OpenRouter balance0USD/keycap100USD/free49/50còn;Nemotron Ultra freePASS/Gemma free429×2. Key mới chuyển từ`.env.example` sang`.env`,sample placeholders. Đềxuất Groq20B→120B, chưa đổi tiers;bounded CLI thiếu native count hook, integration TODO;review24/labels giữ nguyên. [Report](../../2026-12-05/reports/092923-998071-provider-key-credit-audit.md).
<!-- PROVIDER-AUDIT-END -->

> **Hồ sơ cũ đã đóng — LABEL-01-LOCAL24-REVIEW** — run `142527-539819-local30-review-and-multisource`; questions-first24 rồi multisource reviewed view30, không dừng giữa hai task khi còn làm offline được. Chưa mở model text/gold trong pha này, mới pin packet; không generation/API/Git write. [Plan](../plans/local30-reviewed.md) · [Report](../../2026-12-03/reports/142527-539819-local30-review-and-multisource.md).

> **PILOT-01-LOCAL-COVERAGE-RUN DONE — execution24, chưa manual review24.** Run `141236-106686-local-coverage-execution`: **24/24 response /24 attempts/retry0/error0/allSTOP/pending0**, native359.562s; input3759/output3587tokens, reserved24576, APIfee logged0USD (điện/phần cứngunknown). Local raw6+24 phủ30/30, raw aggregate gradeable24/30; Flash/Pro0/30, **labels0assigned/30unknown**. Notebook21 clean6code/0errors/11tables/1PNG/visual PASS, 352 immutable hashes khớp; tái dùng731testsPASS vì code không đổi. Không paid API/Git write. [Plan](../plans/local-coverage-run.md) · [Report](../../2026-12-03/reports/141236-106686-local-coverage-execution.md) · [Notebook21](../../../notebooks/21_local_coverage_execution.ipynb).

> **PILOT-01-LOCAL-COVERAGE-PREP DONE — preparation24, chưa generation.** Run `134104-690724-local-coverage-preparation`: parent30−completed6=remaining24, overlap0/union30, train24 và mỗi nguồn6. Model metadata loopback2GET/digest khớp, native dry-run đúng24, namespace/claim chưa tạo. Caps24requests/1920s/24576reserved tokens/1024percall/retry0/timeout90s/APIfee cap0USD; chi phí phần cứng chưa đo. **731 tests PASS**, Notebook20 clean6code/0errors/9tables/1PNG, visual/guard/hash PASS; 319 inputs bất biến khớp. [Plan](../plans/local-coverage.md) · [Report](../../2026-12-03/reports/134104-690724-local-coverage-preparation.md) · [Notebook20](../../../notebooks/20_local_coverage_preparation.ipynb).

> **LABEL-01-MANUAL-OVERLAY DONE — phạm vi offline 6 response / 30 pinned train IDs.** Run `120233-491341-manual-adjudication-overlay`: raw gradeable local **4/30**, opt-in reviewed view **6/30**; automatic **2 đúng / 2 sai / 2 unknown**, assistant self-review **3 đúng / 3 sai**. Flash/Pro vẫn 0/30, labels **0 assigned / 30 unknown**. **703 tests PASS**, Notebook19 clean Run All **6 code cells / 0 lỗi / 7 bảng / 1 hình**, network probe/visual QA PASS; 285 hash input bất biến khớp. Không generation/API trả phí hoặc Git write. [Plan](../plans/manual-adjudication.md) · [Report](../../2026-12-03/reports/120233-491341-manual-adjudication-overlay.md) · [Notebook19](../../../notebooks/19_manual_adjudication_overlay.ipynb).

> **GIT-02 DONE — đã push và merge vào `main` bằng Thanh-xyz.** PR #4, merge commit `e009dce`; local `main` đã đồng bộ với GitHub sau merge. Secret/diff/link checks đạt; 60 hash code/config/tests và 222 file bất biến đối chiếu read-only không lệch. Dùng lại kết quả 652 tests PASS vì code không đổi; PR không có status checks được báo cáo. Không gọi model/API trả phí. [Report](../../2026-12-03/reports/114145-154081-git-publish-merge.md).

> **PILOT-01-LOCAL-OFFLINE DONE — scope6** `110517-348223-local-offline-microbatch`:6localresponses thật/selfreview6 (3correct3incorrect),auto2unknown;rawjoin4valid/30,labels0assigned/30unknown. Notebook18 7cells/10tables/1hình/visualQA PASS;652testsPASS. Nhánhlocalriêng,full3-tiergatevẫnBLOCKED. [Report](../../2026-12-03/reports/110517-348223-local-offline-microbatch.md).

> **LABEL-01-GRADER-PREP DONE — offline** `095045-696061-grader-offline-audit`: strict-output-v2,93/93syntheticcontracts,649tests PASS;Notebook17 7cells/8tables/1hình/guard/visualQA PASS. Readiness thật0assigned/30unknown/results0; manualgraderreview chưa làm. [Report](../../2026-12-03/reports/095045-696061-grader-offline-audit.md) · [Checklist kiểm tay](../checklists/grader-pilot-checklist.md).

> **BASELINE-01-PREP DONE — offline** `092427-062762-baseline-offline-preparation`: shared B0–B3/twooracles,33tests mới/full537PASS;Notebook16 7cells/7tables/1hình synthetic,guard/visualQA PASS. Real30train readiness0assigned/30unknown/results0; chưa benchmarkmodel. [Report](../../2026-12-03/reports/092427-062762-baseline-offline-preparation.md) · [Plan](../plans/baseline-preparation.md).

> **EDA-01-STRUCTURE DONE offline** `090305-319356-eda-structure-offline`: Notebook01 external clean kernel7code/0errors/8tables/3figures, 504tests PASS/4,15s, visualQA PASS. Người dùng chọn chỉoffline03/12; không gọi model, routing EDA/baseline thực vẫn BLOCKED. [Report](../../2026-12-03/reports/090305-319356-eda-structure-offline.md) · [Plan](../plans/eda-structure.md).

> **MODEL-01-MIGRATE DONE preparation** `194328-259319-gemini-migration-preparation`: profile candidate, sửa countTokens/system instruction và bỏ temperature;487tests PASS;Notebook15 clean RunAll5cells/0errors. Metadata2/2/count2/2PASS,105input/model;generation0. Chờ chốt candidate +USDcap đềxuất2USD;smoke vẫn1/3,tuần vẫn PARTIAL. [Report](../../2026-12-02/reports/194328-259319-gemini-migration-preparation.md).

> **Trạng thái lịch sử trước Groq (xem checkpoint CLOUD hiện hành):** PARTIAL cho code/offline; TODO/BLOCKED cho inference/nhãn/EDA/baseline thực; input local hiện hành là `150506-226498-data-registry-v2` (2.995/MATH900, native verify/Notebook12 PASS). Human review theo xác nhận người dùng; dry-run đã pin 30 train IDs cho ba tầng, smoke local đã PASS1/3;Gemini bị chặn do alias đổimodel từ2026-12-01,pilot dataset chưa chạy. Guards và410tests đạt;Notebook13 đãlưu output. [Report mới](../../2026-12-02/reports/160510-610925-model-run-guards.md). Xem [progress](../progress.md) và [task](../next-steps.md). Cập nhật templates ngay sau mỗi kết quả mới, kể cả partial/fail/blocked. Không khởi chạy dài chỉ vì đến ngày trong lịch.

**METRIC-01 / LABEL-01-PREP DONE code/offline:**469tests PASS/3,99s;readiness0assigned/30unknown,missing30/tier;Notebook14 cleanRunAll4cells/0errors/1,347s vàvisualQA PASS. Actualinference/nhãn/EDA/baseline chưa hoàn tất. [Report](../../2026-12-02/reports/163803-146287-metrics-labels-offline.md).

**Mục tiêu:** có log đầy đủ của 3 tầng trên toàn bộ ~3.000 câu, file nhãn routing, phân tích dữ liệu (EDA) và số liệu baseline. Từ cuối tuần này **không cần gọi API cho router nữa**.

**Code đã kiểm:** `scripts/make_labels.py`, `src/labeling.py`, `src/metrics.py` và `notebooks/14_metrics_and_label_readiness.ipynb`. `notebooks/01_eda.ipynb` đã có EDA cấu trúc offline; EDA routing và số liệu baseline model thực vẫn chưa làm.

---

## Ngày 1 (T2 30/11): Khởi động các lượt chạy dài

- [x] MODEL-01-PROVIDER-AUDIT: auth3providers,8bounded probes/4PASS;credit OR0USD/free49;Groq/Gemini USDunknown. Chưa benchmark/integration.

- [x] PILOT-01-LOCAL-COVERAGE-PREP:24 train IDs/6 mỗi nguồn, native pinned selection/dry-run/one-time packet đã kiểm;731tests/Notebook20 PASS.
- [x] PILOT-01-LOCAL-COVERAGE-RUN:24/24response/attempts,retry0/error0/allSTOP/pending0;localraw30/30,không paid API hoặc reset run6.
- [x] LABEL-01-LOCAL24-REVIEW/MULTISOURCE:24new13correct11wrong;reviewedlocal30=16correct14wrong,source/hash/CLI/775tests/Notebook23PASS;cloudchưanghiệmthutrongscope này.
- [x] PILOT-01-GROQ V1 collection:30/tier,error0/retry0;reviewed80/90pilotoutputs,10incompleteunknown;qualificationPARTIAL.
- [x] CalibrationV2:3case×2/6completed/4correct2wrong;Notebook24PASS;khôngmergeV1.
- [x] V2remaining27 preparation:3+27/overlap0/union30,contract/fingerprint/nativecheck;0API.
- [x] V2 qualification:54new+6reuse,cloud30valid/tier;reviewedjoin30READY,config3072/6144/1RPM;full2995/productionlabels cònTODO.

- [x] Nhánh PILOT-01-LOCAL-OFFLINE: thu6prefixIDs local/loopback/cap6; dữliệuthật, không phải chạytoànbộ hoặc fullthree-tierpilot.

- [x] PILOT-01-GROQ-V2: Flash/Pro đều có30/30 valid train outputs;54 generation mới +6 reuse;reviewed join30assigned/0unknown. Xem checkpoint V2 ở đầu checklist.
- [x] Assistant grader review V2 pilot:54/54 cloud outputs; context-aware final-only, không human/independent review.
- [x] `FULL-RESPONSE-BUDGET/PREP`: pin40 train IDs/39groups/10 mỗi nguồn, input/model hashes và cumulative caps;120 generations/200nativeHTTP+3preflightGET/reserve2.85USD modeled; native dry-run/probes/795tests/Notebook26PASS.
- [x] `FULL-RESPONSE-RUN/TRAIN40` collection/review/audit:120completed;40mới+30cũ=70trainREADY,khôngphải full2.995.
- [x] `FULL-RESPONSE-AUX-GUARD/PREP` DONE offline:831tests/Notebook28/CLI3probes/hash833/visualPASS;HEAD+GETđếmriêng,capchặntrướcsend. Oldrunauxiliary4/cap3FAIL1giữnguyên;futurepacketphảiwireguard,khôngCLIẩn.
- [x] `FULL-RESPONSE-BUDGET/NEXT` DONE offline:packet-v2 train32/31groups,872tests/Notebook29/native3/probe/visual/hash848;2reviewerfindingsđãsửa.
- [x] `FULL-RESPONSE-NEXT/ADMISSION-FIX/LAUNCHER-OFFLINE`: launcher+quota validator/5legacy+5QA gaps đóng,138targetedPASS,Notebook33clean/visualPASS; khôngliveadmission.
- [x] `FULL-RESPONSE-NEXT/ADMISSION-FIX/QUOTA-REFERENCE`: official120Btokenizer/localcounts/1094tests/Notebook34/visualQAđạt; không phảiGroqnativeproof.
- [x] `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-EVIDENCE`: boundedmetadata2GET/2×200, catalog/digest/11primarysnapshots/19mockchecks/Notebook35/QA đạt; không quotaadmission.
- [ ] `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-ATTESTATION`: native framing/count và currentdailyremaining/reset/pool/concurrentorgusage cònthiếu; BLOCKED_EXTERNAL_EVIDENCE.
- [ ] `FULL-RESPONSE-RUN/NEXT32`: BLOCKED_BEFORE_DISPATCH; packetHTTP0/generation0/claims0, riêngmetadataevidence2HTTPđãspent phải reconcile; coverage70.

## Ngày 2 (T3 01/12): Bộ metric

- [x] Viết `src/metrics.py` (code đã kiểm;không phải metricbenchmark thực):
  - `accuracy`, `total_cost`, `latency_p50/p95`
  - `pgr(acc_router, acc_weak, acc_strong) = (acc_router - acc_weak) / (acc_strong - acc_weak)`; gap không dương thì undefined theo convention project. Không clip giá trị âm/>1.
  - `apgr(curve, acc_weak, acc_strong)`: diện tích PGR theo strong-model call share [0,1], cần cả curve; ghi rõ grid/interpolation. Đối chiếu paper trong [related_work.md](../notes/related_work.md).
  - `cpt(curve, target_pgr, acc_weak, acc_strong)`: share nhỏ nhất trong các điểm đã quan sát đạt target fraction0.5/0.8; không nội suy, không đạt thì trảNone. CPT(80%) không phải accuracy80%; USD vàlatency tính riêng.
  - `bootstrap_ci(values, n=1000)`
- [x] Unit tests metric bằng ví dụ tính tay,coverage/missing/invalidcurve/seed;fullsuite469PASS.

## Ngày 3 (T4 02/12): Tạo nhãn

- [x] `LABEL-01/TRAIN70-EXPORT`: 70development rows/69groups/210targets; CLI+Notebook42 đã kiểm. [Report](../../2026-12-07/reports/140503-319987-partial-task-closeout.md). Full labels2995 và heldout vẫn chưa đạt.

- [x] LABEL-01-GRADER-PREP offline:93fixture contracts/112newtests/full649PASS, diagnostics nullable; giữ parser dữ liệu legacy và unknown propagation. Đây chưa phải nghiệm thu grader trên pilot thật.
- [x] LABEL-01-MANUAL-OVERLAY: optional snapshot/source provenance/revocation guards và shared join/CLI; local raw4/reviewed6 gradeable;703tests/Notebook19 PASS. Không phải full labels/benchmark.
- [x] LABEL-01-GRADER-MANUAL — pilot V2: assistant context-aware review cho54/54 cloud outputs và reviewed join30assigned/0unknown; không human/independent. Full-dataset label qualification còn TODO.

- [x] Viết `scripts/make_labels.py` +shared`src/labeling.py` (code/fixtures/CLIreadiness đạt;actual labels0):
  - StrictJSONL +dataset/version/manifest/question hash +explicitmodel/configcontract;dùng response hợp lệ cuối cùng vàregrade bằng bộchấm dùngchung. Error/truncated/no-pred không xóa response hợp lệ trước đó;grading mismatch đưa finding,không tự sửa ngầm.
  - Join theoID/hash;nullable`correct_{tier}`,`cost_usd_{tier}`,`latency_s_{tier}`,`input_tokens_{tier}`,`output_tokens_{tier}`,`thinking_tokens_{tier}`;không nhận latency legacy làend-to-end.
  - Chỉ khi đủ response hợp lệ cho phạm vi ba tầng: `label` = tầng rẻ nhất đúng (0/1/2), `3` nếu không tầng nào đúng. Response lỗi/thiếu giữ unknown/chưa gán nhãn, không coi là sai.
  - Nhãn nhị phân phụ: `need_strong = label >= 2` (dùng cho router 2 tầng).
  - Chỉ ghi khi chỉ định`--output`,không overwrite;missingthì check-only hoặc`--allow-incomplete` tườngminh. Đợt này không tạo filelabels thực.
- [ ] Kiểm tra tính hợp lý: audittrain70 đã thấy2/70 localđúng/Prosai;fullscope/heldout còn chờ. Câu local đúng mà Pro sai có nhiều không? (Hiện tượng này gọi là *non-monotonic*: model yếu đúng, model mạnh sai.) Ghi tỉ lệ lại, đây là một quan sát thú vị cho báo cáo.

## Ngày 4 (T5 03/12): EDA

`notebooks/01_eda.ipynb`:
- [x] EDA-01-STRUCTURE: nguồn/split/answer-type/MATH-level, độ dài train, group integrity; 8 bảng/3 hình từ dữ liệu thật, external clean RunAll/visual QA/504tests PASS. Đây chỉ là EDA cấu trúc, không thay năm tiêu chí EDA routing bên dưới.
- [x] `EDA-01-ROUTING/TRAIN70-DIAGNOSTIC`: scope70train/69groups/210responses; audit+11CSV/12savedtables/4figures, QA/hash/visual và documentation recovery đạt. [Bàn giao](../../2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md). Đây là diagnostic có phạm vi, không thay các tiêu chí fullcoverage bên dưới.
- [x] `EDA-01-ROUTING/QUALITATIVE`: đã đọc21ví dụ train (10/10/1; nhãn3n0), ghi question-only observations cóID/hash/excerpt; Notebook37/1.139tests/QA/visual đạt. [Report](../../2026-12-07/reports/082648-380944-train70-qualitative-examples.md); không thay tiêu chí10mỗi nhãn trênfullcoverage.
- [ ] Accuracy, chi phí và latency trung bình của từng tầng theo từng nguồn (bảng + bar chart).
- [ ] Phân bố nhãn 0/1/2/3 theo nguồn (stacked bar). Kỳ vọng: ViMathQA chủ yếu nhãn 0, MATH L5 chủ yếu nhãn 2–3.
- [ ] Quan hệ độ dài câu hỏi với nhãn; quan hệ MATH level với nhãn.
- [ ] Phân bố số output token theo tầng (Pro có thinking nên tốn hơn nhiều?).
- [ ] Xem tay 10 câu mỗi nhãn để hiểu cảm tính "câu khó" trông như thế nào. Ý tưởng feature cho R1. Scopedtrain70 đã đọc10/10/1/0 tại Notebook37; thiếu nhãn2/3 để đạt đủ10mỗi nhãn, không tạo mẫu giả.

## Ngày 5 (T6 04/12): Baseline + Oracle

- [x] BASELINE-01-PREP: code/fixtures/CLI/Notebook16 offline đã kiểm; full537tests/cleanRunAll/visualQA PASS. Mọi kết quả minh họa là synthetic; các tiêu chí baseline thực dưới đây chưa đạt.

- [ ] Tính trên **val** và **test**:
  - B0 luôn local, B1 luôn Flash, B2 luôn Pro
  - B3 ngẫu nhiên local→Pro với p = 0, 10, …, 100%; kỳ vọng là hỗn hợp tuyến tính, realization hữu hạn có thể dao động. Báo requested/realized share và metric hai curve riêng.
  - **B\* Oracle:** báo tier-order Oracle theo nhãn hiện hành và min observed-USD Oracle riêng khi biết đủ cost của các tầng đúng. Cảba sai fallbacklocal, không bỏ dòng/cho cost0. Đây là hindsight benchmark, không phải router triển khai được hoặc latency đo cả overhead.
- [ ] Vẽ đồ thị Cost–Accuracy đầu tiên chỉ với baseline + oracle → `report/figures/pareto_baselines.png`.
- [ ] Viết 1 đoạn nhận xét: khoảng cách giữa B2 và B\* lớn cỡ nào, tức là router có thể tiết kiệm tối đa bao nhiêu.

## Ngày 6–7 (T7–CN 05–06/12): Hoàn tất + dọn dẹp

- [ ] Rà/retry các câu lỗi API trong giới hạn lượt/thời gian/chi phí được giao; mục tiêu phủ≥99% trong phạm vi đã chốt, không lập vòng lặp vô hạn.
- [ ] **Đóng băng test set:** ghi số dòng và hash `sha256sum data/processed/labels.jsonl` vào docs/templates/progress.md.
- [x] Đã có README tái tạo pipeline hiện hành; version đầy đủ/response thí nghiệm vẫn cần cập nhật sau khi chạy thật.
- [ ] Tổng kết tuần vào docs/templates/progress.md.

---

## Bàn giao cuối tuần 2

| Bàn giao | Tiêu chí |
|---|---|
| `responses/{local,flash,pro}.jsonl` | Phủ ≥ 99% câu |
| `labels.jsonl` | Đủ cột cho cả 3 tầng |
| `src/metrics.py` + test | APGR/CPT đúng trên ví dụ tay |
| EDA notebook | ≥ 5 bảng/hình |
| Bảng baseline B0–B3, B\* | Trên val + test |

## Nếu bị trễ / hết quota

- Có thể lập phạm vi chạy Pro trên Flash sai và một mẫu Flash đúng, nhưng response chưa chạy phải giữ thiếu/unknown. Không giả định Pro đúng để tạo nhãn hoặc điểm benchmark. Phân tích giả định nếu có phải tách riêng khỏi số đo/nhãn thực và nêu bằng chứng/mẫu số.
- Local chưa xong: làm router 2 tầng Flash/Pro trước, tầng local bổ sung sau.

## Checkpoint

Sau mỗi kết quả mới, coordinator cập nhật checklist/tiến độ/task chung ngay; subagent trả templates_delta. Truyền rõ --data version đã QA và dùng cùng pilot ID; không suy nhãn từ lỗi/thiếu response. Commit/push/merge chỉ theo yêu cầu lại của người dùng.

Localmicrobatch launcherimportFAIL trướcgeneration0; đãlưu receipt vàsửaROOT, cap6khôngđổi. Run`110517-348223-local-offline-microbatch`.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:1/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:2/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:3/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:4/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:5/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:6/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Manual overlay checkpoint `120233-491341-manual-adjudication-overlay`: targeted FAIL; xem `tests-targeted.json`; chưa nhận nghiệm thu cuối.

Manual overlay targeted PASS: 117 passed in 2.31s. Lượt đầu 14 FAIL do synthetic review fixture thiếu source/split/answer_type; đã bổ sung fixture, không nới validator. Evidence `data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/tests-targeted.json`, `tests-targeted-first-failure.json`. Chưa notebook/fullsuite/handoff.

Manual overlay full suite PASS: 703 passed in 6.10s; CLI raw/reviewed đều exit2 INCOMPLETE đúng dự kiến, reviewed-view30 dòng với attribution, local4→6 gradeable và labels0/unknown30. Evidence `data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/tests-full.json`, `reviewed-readiness-cli.json`. Đang notebook/visual QA; không generation/API/Git write.

Notebook19 checkpoint PASS, evidence `data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/notebook-execution.json`; full703PASS/6,10s; chưa visual QA/hash/link/handoff. Không inference/API.

Coverage prep checkpoint `134104-690724-local-coverage-preparation`: parent30−completed6=remaining24, overlap0/union30, nguồn6×4/train24; receipt đã tiêu6/6, không reset. Model tags PASS, metadata GET1/generation0; native selection AST invariants PASS. Evidence `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/scope-reconciliation.json`, `execution-plan.json`, `local-model-metadata.json`. Chưa tests/dry-run/Notebook20 hoặc generation.

Scope selection targeted PASS: 62 passed in 0.91s; evidence `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/tests-targeted.json`. Mock-only, không model requests. Chưa fullsuite/dry-run/Notebook20/handoff.

Coverage native dry-run24/launcher verify-only PASS: selected=pending24, namespace/claim chưa tạo; one-time marker và loopback guard probes PASS, reservation24 synthetic/real0. Full suite PASS: 731 passed in 5.61s. Evidence `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/launcher-verification.json`, `budget-probe.json`, `worker-guard-probes.json`, `tests-full.json`. Tổng local metadata GET2, generation0; đang Notebook20/visual/handoff.

Notebook20 PASS; evidence `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/notebook-execution.json`; native dry-run24, namespace/claim absent, generation0. Full731PASS/5,61s; chưa visual/hash/link/read-back cuối.

Notebook21 PASS; evidence `data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/notebook-execution.json`. Native24/24 attempts/retry0/error0/allSTOP,not_reviewed24;raw30gradeable24,labels0/unknown30. Đang visual/hash/link/handoff; không generation thêm.

Questions-first checkpoint `142527-539819-local30-review-and-multisource`: derived/crosschecked12/24 trước displaygold/modeltext trong pha này,sourcegold/modelreview0/24;không blind/human/independent. Evidence `data/processed/audits/2026-12-03/142527-539819-local30-review-and-multisource/questions-first-solutions-part01.jsonl`. Không generation/API.

Questions-first24/24 pinned `142527-539819-local30-review-and-multisource`; exact/symbolic proof + offline arithmetic checksPASS, gold/modeltext display0ởpha derive; chưa dispositionmodel. Evidence `data/processed/audits/2026-12-03/142527-539819-local30-review-and-multisource/questions-first-solutions24.jsonl`, `questions-first-checks.json`. Tiếp đối chiếu gold/model, không generation/API.

- [x] `LABEL-01-GRADER-FOLLOWUP` offline:12records/11IDs đã triage,5automatic/7explicitreview;derived210/sharedjoin70/Notebook30/visualPASS.
- [x] `FULL-RESPONSE-BUDGET/NEXT-REFRESH`: packet-v4 pin grader v3/4evaluationdeps/derived9ledgers/9originaldecisions;940tests/Notebook31/native/probe/reviews/visual/hashPASS, chưa live.
