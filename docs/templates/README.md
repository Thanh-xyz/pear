# Trung tâm kế hoạch và tiến độ

<!-- GIT-PUBLICATION-BEGIN -->
**GIT-02 DONE — đã push và merge vào `main` bằng Thanh-xyz.** PR #4, merge commit `e009dce`; local `main` đã đồng bộ với GitHub sau merge. Secret/diff/link checks đạt; 60 hash code/config/tests và 222 file bất biến đối chiếu read-only không lệch. Dùng lại kết quả 652 tests PASS vì code không đổi; PR không có status checks được báo cáo. Không gọi model/API trả phí. [Plan](git-publication.md) · [Report](../2026-12-03/reports/114145-154081-git-publish-merge.md).
Ưu tiên nghiên cứu tiếp: `LABEL-01-MANUAL-OVERLAY`, chỉ offline; task vẫn TODO trong next-steps.
<!-- GIT-PUBLICATION-END -->

<!-- CURRENT-ADJUDICATION-BEGIN -->
**PILOT-01-LOCAL-OFFLINE — DONE — scope6; thu và review đủ scope6.** Run `110517-348223-local-offline-microbatch`: **6response thật / 6localrequests / retry0 / 52,321s**, allstop/noerror, localqwen2.5:3b vàmodeldigest trước/sau khớp. Đây là nhánh6prefixIDs của30trainIDs đãpin; chỉloopback, khôngpullmodel/APItrảphí, gatefull3-tier vẫnBLOCKED. Input814/output470tokens; APIfee0USD, điện/phầncứng chưađo. [Report](../2026-12-03/reports/110517-348223-local-offline-microbatch.md) · [Plan](local-offline-pilot.md).

**Assistant self-review6/6: 3correct/3incorrect**, khônghuman/independentreview. Automaticgrader:2correct/2incorrect/2unknown;4findings/4IDs, trongđó2gradinggaps. Hai unknown đã cómanualdisposition nhưng **chưa áp overlay vào sharedjoin**: rawlocalgradeable4/30, flash/pro0/30, **0assigned/30unknown**. Rawresponse/gold/receipt giữ nguyên hash. [Manualledger](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/manual-grader-review.jsonl) · [Findings](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/review-findings.jsonl) · [Readiness](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/reviewed-readiness.json).

Đã sửa future receiptbookkeeping: giữinitial_pending_ids, cập nhật pending_ids sau requestthànhcông. Native receiptcũpending6đượcgiữnguyên; derivedreconciliation actualpendingmicrobatch0/originallocalpilotremaining24. Fullsuite **652tests PASS / 5,98s**, thêm3mocktests; khôngrerunmodel. [Notebook18](../../notebooks/18_local_offline_microbatch.ipynb) externalcleankernel **7cells/0errors/2.125s**, **10bảng/1hình thật**, blocknetwork/runtimeprobe/visualQA PASS. [Summary](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/analysis-summary.json) · [Execution](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/notebook-execution.json) · [VisualQA](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/visual-qa.json).

Tuần02 vẫnPARTIAL; V2 giữ2.995rows/2.932groups, model/generationfingerprint khôngđổi. Số liệu6ca là mô tả scope đãchạy, chưa có benchmark đủ3tầng hoặc labels thật. Bướcoffline tiếp theo: optionalmanualoverlay ràngbuộc ID/hash/provenance, giữrawlogs vàunknownngoàiscope.
<!-- CURRENT-ADJUDICATION-END -->

**BẮT BUỘC: cập nhật ngay khi có kết quả mới**, kể cả kết quả một phần, FAIL hoặc BLOCKED. Không đợi cuối tuần/cuối phiên. Coordinator kiểm bằng chứng và cập nhật các view liên quan; subagent trả `templates_delta`, không ghi đè bảng chung.

| Mở nhanh | Nội dung |
|---|---|
| [Tiến độ](progress.md) | Kết quả đã xác minh, số liệu, trạng thái tám tuần và bằng chứng |
| [Nhiệm vụ tiếp theo](next-steps.md) | Ưu tiên, task ID, điều kiện hoàn tất và phần còn dở |
| [Kế hoạch tổng thể](project.md) | Mục tiêu và lộ trình tám tuần |
| [Kế hoạch theo tuần](weeks/) | Tám checklist cố định week01–week08 |
| [Pipeline dữ liệu](data-pipeline.md) | Luồng dữ liệu và các cổng QA |
| [Notes chung](notes/) | Nguồn/provenance và tài liệu dùng chung |
| [Lịch sử theo dõi cũ](history/) | Snapshot cũ, không phải trạng thái hiện hành |
| [Báo cáo đã chạy](../README.md) | Các đợt thực thi trong thư mục ngày |

## Quy tắc checkpoint

Sau mỗi kết quả: ghi sự kiện/bằng chứng → cập nhật `progress.md` và `next-steps.md` → cập nhật checklist tuần liên quan nếu trạng thái thay đổi → liên kết report/artifact. Chỉ tích hoàn thành khi tiêu chí đạt. Luôn tách dữ liệu đã xác minh khỏi mục tiêu/ước tính.

**Báo cáo checkpoint mới nhất:** [114145-154081-git-publish-merge](../2026-12-03/reports/114145-154081-git-publish-merge.md).

**DATA release hiện hành:** 150506-226498-data-registry-v2,2.995câu/MATH900,split2.008/493/494. Dataset SHA 4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128;manifest SHA f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359. V1 là baseline bất biến. [Verify](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/native-verification.json) · [Notebook12](../../notebooks/12_data_registry_v2_release.ipynb).

**DATA-02 PARTIAL:** coverage2.096/2.096VN là phạm vi V1 đã đóng,không dùng để chứng nhận toàn V2.171dispositions đã compose và106 replacement decisions mới đã áp;101 ID selected mới đều có hash-bound review/correction. Người dùng xác nhận human đã review data; chưa có artifact scope/ID/hash/disposition để thống kê coverage. Không dùng khoảng trống hồ sơ này để yêu cầu review lại toàn bộ.8targetedMATHIDlist vàquarantine/caveat giữ riêng, chỉ mở lại khi có dữ kiện mới.

**Bộ171 decisions đã tích hợp:**89fix/49quarantine/33review;5 prior reviews superseded,1 prior explanation fix được giữ và review mới có trace riêng. [Trace](../../data/processed/audits/2026-12-02/142322-855556-data-registry-v2-proposal-preview/supersession-trace-171.jsonl). Không lặp queue72 hay replacement review đã xong.

**Notebook12 release:** [Notebook](../../notebooks/12_data_registry_v2_release.ipynb),clean RunAll5code/0errors;[execution](../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/notebook-execution.json),[tests](../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/tests-full.json),[visualQA](../../data/processed/audits/2026-12-02/151441-900989-data-registry-v2-handoff/visual-qa.json). Notebook10/11 giữ nguyên hồ sơ adjudication.8targetedMATH chưa cóID;MATH1026/627 vẫn unresolved. Không suy review coordinator thành human review theo từng dòng;không API/inference/pilot/labels.

## Nhật ký checkpoint trước (lịch sử)

Các số coverage/trạng thái ở phần này là mốc cũ; dùng checkpoint hiện hành và task board ở đầu tài liệu để tiếp tục.

<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-BEGIN -->
**Checkpoint IN_PROGRESS `100014-686231-vn-review-batch-next`:** thêm 580 review questions-first;495 reference matches/85 mismatch hoặc unresolved. CoverageVN **1416/2096**:ViGSM8K920/1000,ViMathQA300/900,VNHSGE196/196. Còn680VN;findings mới đang đối soát,không suy mismatch thành gold sai. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/reviews.jsonl`,`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-summary.json`. Trợ lýcoordinator,không reviewerđộc lập/human mới;V1/registry và81adjudications trước không đổi;tuần2 không đổi.
<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-END -->


Latest checkpoint `100014-686231-vn-review-batch-next`: coverage VN1416/2096 (VG920/1000, VM300/900, VNH196/196), còn680; run ledger580 rows,495 reference matches/85 mismatch-unresolved. Rows741–760 đãcorrected sau misalignment (20 context-aware), rows911–950 có39 post-reference corrections; traces ở `../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next`. Prior81 dispositions/V1/registry giữ nguyên. Bước tiếp: ViGSM8K row921 và ViMathQA row301.

Checkpoint `111236-621759-vn-review-microbatch`: scope corrected from planned VG921–930 to actual uncovered VG791–810 + VM301–310. Blind micro-batch30 rows:29 matches,1 assistant arithmetic mismatch;post-reference correction trace saved. Coverage now1446/2096 (VG940/1000,VM310/900,VNH196/196),remaining650. V1/registry/prior81 unchanged. Evidence:`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/review-summary.json`,`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/coverage-index.jsonl`.

### EDA-01-STRUCTURE — bàn giao PASS (090305-319356-eda-structure-offline)

Đã đọc lại report/notebook/templates. Giữ hash **201/201** tệp bảo vệ; source hashes khớp, dataset/manifest không đổi. **1.024 liên kết local / 0 broken**, `git diff --check` và whitespace file mới PASS. Notebook01 7cells/0errors/8tables/3figures; full504PASS/4,15s; visualQA PASS. Candidate response root chưa tạo, không model/API call mới, không stage/commit/push/merge. [Report](../2026-12-03/reports/090305-319356-eda-structure-offline.md). Chỉ làm offline; BASELINE-01-PREP TODO, routing EDA/baseline thực vẫn thiếu responses.

### BASELINE-01-PREP — bàn giao PASS (092427-062762-baseline-offline-preparation)

Giữ hash 207/207 tệp được bảo vệ; source/fixture/notebook output khớp, dataset/manifest/config/registry/notebook cũ không đổi. Kiểm 1.057 liên kết local/0broken và `git diff --check` PASS. Full537PASS/5,71s; Notebook16 7code/0errors/7tables/1syntheticfigure,visualQA PASS. Real30train assigned0/unknown30/results0; không model/API call/labels/response export, không stage/commit/push/merge. [Report](../2026-12-03/reports/092427-062762-baseline-offline-preparation.md). Tuần02 vẫnPARTIAL; chỉ code/offline preparation DONE.

### LABEL-01-GRADER-PREP — bàn giao PASS (095045-696061-grader-offline-audit)

Giữ hash 211/211 tệp được bảo vệ; parse_number/_latex_to_plain/numbers_equal legacy và model fingerprint/selection/resume functions giữ AST. Chỉ ba codefiles có sẵn được sửa cục bộ, đã lưu bản trước. Kiểm 1.112 liên kết local/0broken, `git diff --check`/whitespace PASS. Fixture93/93, full649PASS/5,91s; Notebook17 7code/0errors/8tables/1hình/guard/visualQA PASS. Real30train assigned0/unknown30/results0, manualgraderreview chưa làm; không model/API/labels/response export, không stage/commit/push/merge. [Report](../2026-12-03/reports/095045-696061-grader-offline-audit.md). Tuần02 vẫnPARTIAL.

### PILOT-01-LOCAL-OFFLINE — response1/6

Run`110517-348223-local-offline-microbatch`: savedID`math-number_theory-94`, error=False, finish=stop, manualreview=not_reviewed. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/checkpoint-01.json`. Chỉlocal; paid0, full3-tiergateBLOCKED, chưalabels/modelcomparison.

### PILOT-01-LOCAL-OFFLINE — response2/6

Run`110517-348223-local-offline-microbatch`: savedID`vigsm8k-train-747`, error=False, finish=stop, manualreview=not_reviewed. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/checkpoint-02.json`. Chỉlocal; paid0, full3-tiergateBLOCKED, chưalabels/modelcomparison.

### PILOT-01-LOCAL-OFFLINE — response3/6

Run`110517-348223-local-offline-microbatch`: savedID`vimathqa-vimathqa_train_v1-2273`, error=False, finish=stop, manualreview=not_reviewed. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/checkpoint-03.json`. Chỉlocal; paid0, full3-tiergateBLOCKED, chưalabels/modelcomparison.

### PILOT-01-LOCAL-OFFLINE — response4/6

Run`110517-348223-local-offline-microbatch`: savedID`vnhsge-MET_Math_IE_2020_12`, error=False, finish=stop, manualreview=not_reviewed. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/checkpoint-04.json`. Chỉlocal; paid0, full3-tiergateBLOCKED, chưalabels/modelcomparison.

### PILOT-01-LOCAL-OFFLINE — response5/6

Run`110517-348223-local-offline-microbatch`: savedID`math-number_theory-252`, error=False, finish=stop, manualreview=not_reviewed. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/checkpoint-05.json`. Chỉlocal; paid0, full3-tiergateBLOCKED, chưalabels/modelcomparison.

### PILOT-01-LOCAL-OFFLINE — response6/6

Run`110517-348223-local-offline-microbatch`: savedID`vigsm8k-test-889`, error=False, finish=stop, manualreview=not_reviewed. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/checkpoint-06.json`. Chỉlocal; paid0, full3-tiergateBLOCKED, chưalabels/modelcomparison.

### PILOT-01-LOCAL-OFFLINE — bàn giao PASS (110517-348223-local-offline-microbatch)

Giữhash 220/220 tệp immutable; raw6response/receipt/questions-firstderivations giữhash, modeldigest/config/dataset/gold/grader khôngđổi. Mộtcodefile sửa pendingbookkeeping cósnapshottrước và3mocktests; checklisttracking đổiPREPARED→PARTIAL6local cóbefore/afterhashriêng. Kiểm 1.157 liênkếtlocal/0broken,diff/whitespacePASS. Full652PASS/5,98s;Notebook18 clean7code/0errors/10tables/1PNG/2,125s vàvisual/guardPASS.6actualmodelrequests/retry0/paid0, assistantreview3correct3incorrect; rawjoin4gradeable/30,labels0assigned/30unknown. Khôngrerunmodel, khôngstage/commit/push/merge. [Report](../2026-12-03/reports/110517-348223-local-offline-microbatch.md).

### GIT-02 — precommit checks PASS

AccountThanh-xyz ADMIN/dryrunPASS;133intendedfiles/sourceconfigreviewnotebooks/reports,0secretfindings/0forbiddenpaths. Code60files hash khớp652PASS, khôngtest/modelrerun. 1170locallinks/0broken,diffcheckPASS. Explicitgitaddđãchạy; đangfinalindexscan/commit,pushmergechưa xácnhận. Evidence:`data/processed/audits/2026-12-03/114145-154081-git-publish-merge/publish-candidates.json`. Data/.env/venv giữignore.
