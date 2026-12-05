# PILOT-01-LOCAL-OFFLINE — 6 response thật và manual grader review

- Ngày **03/12/2026**, Asia/Ho_Chi_Minh; run `110517-348223-local-offline-microbatch`, sinh bằng `src.reporting.new_report_run("local-offline-microbatch")`.
- **DONE phạm vi6localresponses vàself-review; tuần02 vẫnPARTIAL.** Đây là nhánh local độc lập, giữ giới hạn chỉoffline/chưaAPItrảphí; không mở gatefullthree-tierpilot.
- [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Plan](../../templates/plans/local-offline-pilot.md).

## Tiếp nối và quyết định scope

Đã đọc AGENTS/WORKFLOW/docs index, dashboard/progress/next-steps, tuần02, report grader cuối; kiểm Git và inventory log. Không có saved datasetresponses để manualreview. LocalOllama đãcó qwen2.5:3b, vì vậy coordinator chọn scope hẹp6prefixIDs thuộc30trainIDs/seed42 đãpin theo yêu cầu tiếp tục tronggiới hạn offline. Không nhận đây là user approval cho paidAPI hoặc candidateGemini profile. Không chạy lại localprobe39 đãPASS hoặc làm lại syntheticprep.

Mở taskPILOT-01-LOCAL-OFFLINE và plan/checkpoints trước generation. Nguồn6ID=MATH2/ViGSM8K2/ViMathQA1/VNHSGE1, answer_typesexpr2/number2/MCQ2. Không chọn lại sau kết quả. IDvigsm8k-test-889 giữ tên split gốc nhưng split hiện hành trong release làtrain; không suy từ tênID thành frozen test.

[Preflight](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/preflight.json) · [Questions-first packet](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/questions-first-packet.jsonl) · [Derivations pin trước gold/modeldisplay](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/questions-first-solutions.jsonl).

## Model, giới hạn và thực chạy

Model local `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b` trước/sau khớp. Không pull/installmodel. Endpointloopback11434; worker chặn Python sockets ra ngoài loopback/port11434 và bỏ proxy chỉ trong process đó; guardprobe deny/allowPASS. Đây không phải OSnetwork sandbox hoặc đảm bảo hủy server generation sau timeout.

Giữmodel/prompt/outputcap1024 và generation fingerprint `f9d360d3852b46c841bebea039a48d792e2c1fc3a4fc77d46bb15bef03fffcda` theo contract cũ. Seed42 dùng selection, không truyền explicit inference seed hoặc hứa bitwise determinism.

Caps **6generationrequests / 480s admission / 6144reservedoutputtokens / requesttimeout90s / retry0 / APIfee0USD**. NativeCLI chạy một invocation thànhcông: **6requests/6responses, allstop, noerror, retry0, driver52,321s**. Serverreported814input/470outputtokens; APIfee theo localconfig0USD, điện/phầncứng chưađo. Latency end-to-end perrequestsum51,553s, mean8,592s, p50=8,6425s, p95=17,381s; đây chỉ là6case trênmáylocal, không so sánh3tầng.

Rawresponse root riêng `data/responses/local-offline-110517-348223-local-offline-microbatch`; candidatepaidroot không tạo. [Raw response](../../../data/responses/local-offline-110517-348223-local-offline-microbatch/150506-226498-data-registry-v2-4fc89fd8af68/local.jsonl) · [Execution](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/local-execution.json) · [Networkguardprobe](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/network-guard-probe.json) · [Postflight](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/postflight-metadata.json).

## Questions-first và kiểm tay sau đó

Đã lưu derivedanswers/crosschecks6câu trước khi hiển thị gold hoặc modeloutput trong phiên này; không nhận blind/independent review. Sau đó kiểm sourcegold/modeltext và lưu ledger ràngbuộc ID/questionhash/responsetexthash/rawfilehash. Kết luận là assistantself-review, **humanreviewers0/independentreviewers0**, không sửa gold/registry.

| ID ngắn | Derived/source answer | Model final | Auto | Manual |
|---|---|---|---|---|
| MATH94 |3542|6532|incorrect|incorrect|
| ViGSM747 |1500|1500|correct|correct|
| ViMathQA2273 |C=25m²|D=400m², dù phần tính25|incorrect|incorrect|
| VNHSGE2020-12 |C=sqrt5|C|correct|correct|
| MATH252 |Sunday/Chủnhật|ThứSáu|unknown|incorrect|
| ViGSM889 |15|15 trong dòng quotedinstruction|unknown|correct|

**Manual6/6:3correct/3incorrect. Auto2correct/2incorrect/2unknown.** Đây là mô tả6prefixtrainIDs, không ước lượng chấtlượng toànmodel hoặc đầyđủpilot. Findings **4records/4uniqueIDs**:3modelanswersincorrect và1correctnhưngformatnoncanonical; gradinggap2IDs chồnglấp cácfindings, không cộng thành6uniqueissues. Không đềxuất sửa gold.

MATH94: a+d=5,a-d=1 -> a3,d2; b+c=9 và chia11 -> b5,c4, số3542=11×322. Model6532 có tổngchữsố16, giữachỉ8,6-2=4 nên sai. ViMathQA tính25 đúng nhưng finalD trái nhãnC; giữ nguyên optionorderA/B/D/C. MATH252:40 mod7=5,Tuesday+5=Sunday; Friday sai. ViGSM889:40-25=15 đúng, nhưng extractor theo finalprotocol không nhận câuquoted“Ở dòng 'Đáp án:' chỉ ghi:15”.

[Manualledger](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/manual-grader-review.jsonl) · [Findings](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/review-findings.jsonl) · [Analysis summary](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/analysis-summary.json).

## Shared join và công việc còn thiếu

Rawlogs giữ nguyên automaticpred/correct. Manualledger **chưa được áp overlay** vào sharedjoin. Localrawresponses6, gradeable4 (2correct/2incorrect), rawungraded2. Trong30trainIDs, rawlocalvalid4/missing-or-invalid26; flash/pro0valid/missing30mỗi tầng. **Assignedlabels0/unknown30**, chưalabel3 cho bất kỳ câu thiếu/tựđộngungraded nào. Còn24local chưa thu; fullthree-tiergate vẫnBLOCKED. [Raw readiness](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/raw-label-readiness.json) · [Reviewed readiness, overlayfalse](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/reviewed-readiness.json).

Tiếp theo là optionalmanualoverlay hash/provenance-bound vào view mới, không silentoverride rawlog hoặc sửa grader theo một ví dụ. Task này mớiTODO; chưa nhận hoàn tất trong đợt này. [Checklist](../../templates/checklists/grader-pilot-checklist.md) cập nhậtPARTIAL cho6local, chưa toàn30×3tier/human/independent.

## Lỗi có trace và sửa receipt

1. Launcher đầu thiếu projectROOT trongsys.path, importsrcFAIL **trước client/worker/generation**. Đã verifyresponse root/workerlog/guardfile chưa tạo; consumed0requests. Giữfailure/marker trước, sửaROOT rồi chạy cùngcap; không reset request đãtiêu. [Failure](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/launch-attempt-01-failure.json).
2. Receipt gốc cópending_ids bằnginitialtodo6dùstatusCOMPLETED vàsaved6. Giữ nguyênfile/hash; derivedreconciliation choactualpendingmicrobatch0, originalpilotlocalremaining24. Sửa cục bộ scripts/run_models.py cho lượt sau: thêminitial_pending_ids vàloạiIDkhỏi pending sau requestkhônglỗi; ungraded vẫn hoànthànhgeneration nhưng chờreview. Khôngrerunmodel đểkiểmsửa. [Reconciliation](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/receipt-reconciliation.json) · [Original runner snapshot](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/run_models-before-pending-receipt-fix.py).
3. Ba mocktests mới ban đầu giảđịnh sai thứtựID vìseedshuffle:649priorPASS/3newFAIL. Đã sửaexpectation theo fixedselector, không sửa selectionalgorithm. Lượt cuối **652PASS/5,98s**, thêm3tests success/ungraded,error,limit. [Firstfailure](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/tests-full-first-failure.json) · [Finaltests](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/tests-full.json).
4. InitialPNG cólegend đè valuebar cuối. Giữ ảnh/FAILtrace, chỉ dời legend ra ngoài vàrenderlại figure từ cùnginput; khôngre-infer. [InitialvisualFAIL](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/visual-qa-initial.json) · [FinalvisualPASS](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/visual-qa.json).

## Notebook và provenance

[Notebook18](../../../notebooks/18_local_offline_microbatch.ipynb) dùng pureanalysishelper shared với artifactCLI; RunAll **không model/API call**, allPython sockets blocked/runtimeprobePASS. Externalcleankernel/nbclient: **7codecells/0errors/10HTMLtables/1embeddedPNG/2.125s**. Source/input/rawlogs/manualledger/receipt hashes được kiểm, embeddedPNG khớp; đã đọc output và xemPNGgốc, finallegend/title/axis/values khôngclipping/overlap. Không gọi đây là screenshot toànJupyter. Kernel cócảnhbáolocalTCP khôngencryption nhưngexecutionkhônglỗi. [Execution](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/notebook-execution.json).

Phân biệt execution-source hashes trước receiptfix với analysis-source hashes saufix; generation_fingerprint/select_pilot/bound_done_ids giữ nguyênAST. Rawresponse SHA `7abf88fe5d343df8e5d46e7626a44e08784d9681f01a4199649e62517cdd1cd2`, rawreceipt SHA `5cd8d8dd16426ba1c4fffca969037d2b10dcf032c6b88883b2a12a222031b879`. V2 SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`; giữ2.995rows/2.932groups, split2008/493/494.

## Tracking, file và Git

Mỗi response lưu được đã checkpoint templates ngay bằngcontroller; các FAIL/PASS/partial vàmanualreview đều cótrace. Cập nhậtdashboard/progress/nextsteps/week02/checklist/plan/rootREADME/docsindex/dailyreportindex. Week01 khôngđổi; tuần02 vẫnPARTIAL. Preparation trước khônglàm lại hoặc dùng synthetic thayresponse thật.

File cósẵn chỉsửa cục bộ scripts/run_models.py vàtracking; testsreceipt mới, Notebook18/plan/report mới; rawresponse/receipt/manualartifacts nằm ởdataignored. Bản trước runner vàmọidirtychanges khác được bảo toàn. [Handoffchecks](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/handoff-checks.json) làbằngchứng cuối. Không stage/commit/push/merge; backlog chỉ ởnextstepschung.

**Bàn giao PASS:** giữhash220/220immutablefiles; rawresponse/rawreceipt/questions-firstderivations vàmodeldigest trước/sau khớp. Checklisttracking đãcậpnhật cóbefore/afterhashriêng; runner làexistingcodefile duy nhất sửa cục bộ cho bookkeeping. Generationidentity/selection/resume functions giữAST. 1.157locallinks/0broken,diff/whitespacePASS. Đã đọc lại notebookoutputs/report/templates vàđốisoátsốliệu. Giữbranch`data/math-gold-batch02`, khôngstage/commit/push/merge.
