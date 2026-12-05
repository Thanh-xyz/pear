> **SNAPSHOT ĐÃ ĐÓNG** — nội dung trước DOCS-04; số liệu/checkpoint là lịch sử. Trạng thái hiện hành: [progress](../progress.md), [tasks](../next-steps.md). Chỉ đổi đường dẫn khi gom thư mục.

# Trung tâm kế hoạch và tiến độ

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

**Bàn giao kiểm chứng PASS:** 1.909 baseline files:1.907 giữ hash, chỉ2filecode sửa có chủ đích; dataset/raw/ledger/config cũ không drift.775testsPASS tái dùng; Notebook23–24 clean/visualPASS;1.351 local links/0broken,442files secret scan/0leak,`.env`ignored0600,`git diff --check`PASS. [Verification](../../../data/processed/audits/2026-12-05/101031-246292-local-review-multisource-completion/verification.json). Chỉlocal,khôngstage/commit/push/merge.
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

<!-- LOCAL30-REVIEWED-BEGIN -->
**LABEL-01-LOCAL24-REVIEW / MULTISOURCE đãhoàn tất**: xem checkpointLOCAL24-REVIEW mới;run03/12làbàn giaodởđãđượctiếp,khôngrerunquestions-first.
<!-- LOCAL30-REVIEWED-END -->

<!-- LOCAL-COVERAGE-RUN-BEGIN -->
**PILOT-01-LOCAL-COVERAGE-RUN DONE — execution24, chưa manual review24.** Run `141236-106686-local-coverage-execution`: **24/24 response /24 attempts/retry0/error0/allSTOP/pending0**, native359.562s; input3759/output3587tokens, reserved24576, APIfee logged0USD (điện/phần cứngunknown). Local raw6+24 phủ30/30, raw aggregate gradeable24/30; Flash/Pro0/30, **labels0assigned/30unknown**. Notebook21 clean6code/0errors/11tables/1PNG/visual PASS, 352 immutable hashes khớp; tái dùng731testsPASS vì code không đổi. Không paid API/Git write. [Plan](../plans/local-coverage-run.md) · [Report](../../2026-12-03/reports/141236-106686-local-coverage-execution.md) · [Notebook21](../../../notebooks/21_local_coverage_execution.ipynb).
<!-- LOCAL-COVERAGE-RUN-END -->

<!-- LOCAL-COVERAGE-BEGIN -->
**PILOT-01-LOCAL-COVERAGE-PREP DONE — preparation24, chưa generation.** Run `134104-690724-local-coverage-preparation`: parent30−completed6=remaining24, overlap0/union30, train24 và mỗi nguồn6. Model metadata loopback2GET/digest khớp, native dry-run đúng24, namespace/claim chưa tạo. Caps24requests/1920s/24576reserved tokens/1024percall/retry0/timeout90s/APIfee cap0USD; chi phí phần cứng chưa đo. **731 tests PASS**, Notebook20 clean6code/0errors/9tables/1PNG, visual/guard/hash PASS; 319 inputs bất biến khớp. [Plan](../plans/local-coverage.md) · [Report](../../2026-12-03/reports/134104-690724-local-coverage-preparation.md) · [Notebook20](../../../notebooks/20_local_coverage_preparation.ipynb).
<!-- LOCAL-COVERAGE-END -->

<!-- MANUAL-OVERLAY-BEGIN -->
**LABEL-01-MANUAL-OVERLAY DONE — phạm vi offline 6 response / 30 pinned train IDs.** Run `120233-491341-manual-adjudication-overlay`: raw gradeable local **4/30**, opt-in reviewed view **6/30**; automatic **2 đúng / 2 sai / 2 unknown**, assistant self-review **3 đúng / 3 sai**. Flash/Pro vẫn 0/30, labels **0 assigned / 30 unknown**. **703 tests PASS**, Notebook19 clean Run All **6 code cells / 0 lỗi / 7 bảng / 1 hình**, network probe/visual QA PASS; 285 hash input bất biến khớp. Không generation/API trả phí hoặc Git write. [Plan](../plans/manual-adjudication.md) · [Report](../../2026-12-03/reports/120233-491341-manual-adjudication-overlay.md) · [Notebook19](../../../notebooks/19_manual_adjudication_overlay.ipynb).
<!-- MANUAL-OVERLAY-END -->

<!-- GIT-PUBLICATION-BEGIN -->
**GIT-02 DONE — đã push và merge vào `main` bằng Thanh-xyz.** PR #4, merge commit `e009dce`; local `main` đã đồng bộ với GitHub sau merge. Secret/diff/link checks đạt; 60 hash code/config/tests và 222 file bất biến đối chiếu read-only không lệch. Dùng lại kết quả 652 tests PASS vì code không đổi; PR không có status checks được báo cáo. Không gọi model/API trả phí. [Plan](../plans/git-publication.md) · [Report](../../2026-12-03/reports/114145-154081-git-publish-merge.md).
GIT-02 là checkpoint Git đã đóng; trạng thái hiện hành theo checkpoint mới nhất ở trên.
<!-- GIT-PUBLICATION-END -->

<!-- CURRENT-ADJUDICATION-BEGIN -->
**Local30 hiện hành:** raw6+24 hai namespace riêng;review6cũ+24mới đềuassistantselfreview,view30 có16correct/14incorrect và đủprovenance. Rawgradeable24/30,reviewed30/30;khôngsửaraw/gold/ledgercũ. Cloudpilotvàlabels theo checkpointmới,khônglấy localreviewlàmchứngnhậnfull3tiers.
<!-- CURRENT-ADJUDICATION-END -->

**BẮT BUỘC: cập nhật ngay khi có kết quả mới**, kể cả kết quả một phần, FAIL hoặc BLOCKED. Không đợi cuối tuần/cuối phiên. Coordinator kiểm bằng chứng và cập nhật các view liên quan; subagent trả `templates_delta`, không ghi đè bảng chung.

| Mở nhanh | Nội dung |
|---|---|
| [Tiến độ](../progress.md) | Kết quả đã xác minh, số liệu, trạng thái tám tuần và bằng chứng |
| [Nhiệm vụ tiếp theo](../next-steps.md) | Ưu tiên, task ID, điều kiện hoàn tất và phần còn dở |
| [Kế hoạch tổng thể](../project.md) | Mục tiêu và lộ trình tám tuần |
| [Kế hoạch theo tuần](../weeks) | Tám checklist cố định week01–week08 |
| [Pipeline dữ liệu](../plans/data-pipeline.md) | Luồng dữ liệu và các cổng QA |
| [Notes chung](../notes) | Nguồn/provenance và tài liệu dùng chung |
| [Lịch sử theo dõi cũ](.) | Snapshot cũ, không phải trạng thái hiện hành |
| [Báo cáo đã chạy](../../README.md) | Các đợt thực thi trong thư mục ngày |

## Quy tắc checkpoint

Sau mỗi kết quả: ghi sự kiện/bằng chứng → cập nhật `progress.md` và `next-steps.md` → cập nhật checklist tuần liên quan nếu trạng thái thay đổi → liên kết report/artifact. Chỉ tích hoàn thành khi tiêu chí đạt. Luôn tách dữ liệu đã xác minh khỏi mục tiêu/ước tính.

**Báo cáo checkpoint mới nhất:** [094318-106472-free-model-plan-integration](../../2026-12-05/reports/094318-106472-free-model-plan-integration.md).

**DATA release hiện hành:** 150506-226498-data-registry-v2,2.995câu/MATH900,split2.008/493/494. Dataset SHA 4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128;manifest SHA f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359. V1 là baseline bất biến. [Verify](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/native-verification.json) · [Notebook12](../../../notebooks/12_data_registry_v2_release.ipynb).

**DATA-02 PARTIAL:** coverage2.096/2.096VN là phạm vi V1 đã đóng,không dùng để chứng nhận toàn V2.171dispositions đã compose và106 replacement decisions mới đã áp;101 ID selected mới đều có hash-bound review/correction. Người dùng xác nhận human đã review data; chưa có artifact scope/ID/hash/disposition để thống kê coverage. Không dùng khoảng trống hồ sơ này để yêu cầu review lại toàn bộ.8targetedMATHIDlist vàquarantine/caveat giữ riêng, chỉ mở lại khi có dữ kiện mới.

**Bộ171 decisions đã tích hợp:**89fix/49quarantine/33review;5 prior reviews superseded,1 prior explanation fix được giữ và review mới có trace riêng. [Trace](../../../data/processed/audits/2026-12-02/142322-855556-data-registry-v2-proposal-preview/supersession-trace-171.jsonl). Không lặp queue72 hay replacement review đã xong.

**Notebook12 release:** [Notebook](../../../notebooks/12_data_registry_v2_release.ipynb),clean RunAll5code/0errors;[execution](../../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/notebook-execution.json),[tests](../../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/tests-full.json),[visualQA](../../../data/processed/audits/2026-12-02/151441-900989-data-registry-v2-handoff/visual-qa.json). Notebook10/11 giữ nguyên hồ sơ adjudication.8targetedMATH chưa cóID;MATH1026/627 vẫn unresolved. Không suy review coordinator thành human review theo từng dòng;không API/inference/pilot/labels.

## Nhật ký checkpoint trước (lịch sử)

Các số coverage/trạng thái ở phần này là mốc cũ; dùng checkpoint hiện hành và task board ở đầu tài liệu để tiếp tục.

<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-BEGIN -->
**Checkpoint IN_PROGRESS `100014-686231-vn-review-batch-next`:** thêm 580 review questions-first;495 reference matches/85 mismatch hoặc unresolved. CoverageVN **1416/2096**:ViGSM8K920/1000,ViMathQA300/900,VNHSGE196/196. Còn680VN;findings mới đang đối soát,không suy mismatch thành gold sai. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/reviews.jsonl`,`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-summary.json`. Trợ lýcoordinator,không reviewerđộc lập/human mới;V1/registry và81adjudications trước không đổi;tuần2 không đổi.
<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-END -->


Latest checkpoint `100014-686231-vn-review-batch-next`: coverage VN1416/2096 (VG920/1000, VM300/900, VNH196/196), còn680; run ledger580 rows,495 reference matches/85 mismatch-unresolved. Rows741–760 đãcorrected sau misalignment (20 context-aware), rows911–950 có39 post-reference corrections; traces ở `../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next`. Prior81 dispositions/V1/registry giữ nguyên. Bước tiếp: ViGSM8K row921 và ViMathQA row301.

Checkpoint `111236-621759-vn-review-microbatch`: scope corrected from planned VG921–930 to actual uncovered VG791–810 + VM301–310. Blind micro-batch30 rows:29 matches,1 assistant arithmetic mismatch;post-reference correction trace saved. Coverage now1446/2096 (VG940/1000,VM310/900,VNH196/196),remaining650. V1/registry/prior81 unchanged. Evidence:`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/review-summary.json`,`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/coverage-index.jsonl`.

### EDA-01-STRUCTURE — bàn giao PASS (090305-319356-eda-structure-offline)

Đã đọc lại report/notebook/templates. Giữ hash **201/201** tệp bảo vệ; source hashes khớp, dataset/manifest không đổi. **1.024 liên kết local / 0 broken**, `git diff --check` và whitespace file mới PASS. Notebook01 7cells/0errors/8tables/3figures; full504PASS/4,15s; visualQA PASS. Candidate response root chưa tạo, không model/API call mới, không stage/commit/push/merge. [Report](../../2026-12-03/reports/090305-319356-eda-structure-offline.md). Chỉ làm offline; BASELINE-01-PREP TODO, routing EDA/baseline thực vẫn thiếu responses.

### BASELINE-01-PREP — bàn giao PASS (092427-062762-baseline-offline-preparation)

Giữ hash 207/207 tệp được bảo vệ; source/fixture/notebook output khớp, dataset/manifest/config/registry/notebook cũ không đổi. Kiểm 1.057 liên kết local/0broken và `git diff --check` PASS. Full537PASS/5,71s; Notebook16 7code/0errors/7tables/1syntheticfigure,visualQA PASS. Real30train assigned0/unknown30/results0; không model/API call/labels/response export, không stage/commit/push/merge. [Report](../../2026-12-03/reports/092427-062762-baseline-offline-preparation.md). Tuần02 vẫnPARTIAL; chỉ code/offline preparation DONE.

### LABEL-01-GRADER-PREP — bàn giao PASS (095045-696061-grader-offline-audit)

Giữ hash 211/211 tệp được bảo vệ; parse_number/_latex_to_plain/numbers_equal legacy và model fingerprint/selection/resume functions giữ AST. Chỉ ba codefiles có sẵn được sửa cục bộ, đã lưu bản trước. Kiểm 1.112 liên kết local/0broken, `git diff --check`/whitespace PASS. Fixture93/93, full649PASS/5,91s; Notebook17 7code/0errors/8tables/1hình/guard/visualQA PASS. Real30train assigned0/unknown30/results0, manualgraderreview chưa làm; không model/API/labels/response export, không stage/commit/push/merge. [Report](../../2026-12-03/reports/095045-696061-grader-offline-audit.md). Tuần02 vẫnPARTIAL.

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

Giữhash 220/220 tệp immutable; raw6response/receipt/questions-firstderivations giữhash, modeldigest/config/dataset/gold/grader khôngđổi. Mộtcodefile sửa pendingbookkeeping cósnapshottrước và3mocktests; checklisttracking đổiPREPARED→PARTIAL6local cóbefore/afterhashriêng. Kiểm 1.157 liênkếtlocal/0broken,diff/whitespacePASS. Full652PASS/5,98s;Notebook18 clean7code/0errors/10tables/1PNG/2,125s vàvisual/guardPASS.6actualmodelrequests/retry0/paid0, assistantreview3correct3incorrect; rawjoin4gradeable/30,labels0assigned/30unknown. Khôngrerunmodel, khôngstage/commit/push/merge. [Report](../../2026-12-03/reports/110517-348223-local-offline-microbatch.md).

### GIT-02 — precommit checks PASS

AccountThanh-xyz ADMIN/dryrunPASS;133intendedfiles/sourceconfigreviewnotebooks/reports,0secretfindings/0forbiddenpaths. Code60files hash khớp652PASS, khôngtest/modelrerun. 1170locallinks/0broken,diffcheckPASS. Explicitgitaddđãchạy; đangfinalindexscan/commit,pushmergechưa xácnhận. Evidence:`data/processed/audits/2026-12-03/114145-154081-git-publish-merge/publish-candidates.json`. Data/.env/venv giữignore.
