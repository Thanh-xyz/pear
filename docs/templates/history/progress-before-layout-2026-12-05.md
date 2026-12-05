> **SNAPSHOT ĐÃ ĐÓNG** — nội dung trước DOCS-04; số liệu/checkpoint là lịch sử. Trạng thái hiện hành: [progress](../progress.md), [tasks](../next-steps.md). Chỉ đổi đường dẫn khi gom thư mục.

# Tiến độ project — cập nhật liên tục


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

**Cập nhật ngay khi có kết quả mới**, gồm PARTIAL/FAIL/BLOCKED; coordinator là writer của bảng chung. Đây là tiến độ hiện hành, không chuyển sang thư mục ngày.

**Báo cáo checkpoint mới nhất:** [094318-106472-free-model-plan-integration](../../2026-12-05/reports/094318-106472-free-model-plan-integration.md).

## Trạng thái tuần

| Tuần | Lịch dự kiến | Trạng thái thực tế | Còn thiếu chính |
|---|---|---|---|
| [01](../weeks/week01.md) | 23/11–29/11/2026 | PARTIAL — DATA V2 verified;active Free profile/setup technical DONE | Review/data followup và datasetpilot; local reused +Groq2cloudPASS;759tests/Notebook22 |
| [02](../weeks/week02.md) | 30/11–06/12/2026 | PARTIAL — pilotV2 train30 DONE, full2995 TODO | Reviewed30assigned/0unknown; config3072/6144/1RPM; fullresponses/labels/heldoutbaseline chưa chạy |
| [03](../weeks/week03.md) | 07/12–13/12/2026 | TODO | Khung metric/simulation và router cổ điển |
| [04](../weeks/week04.md) | 14/12–20/12/2026 | TODO | Router nâng cao |
| [05](../weeks/week05.md) | 21/12–27/12/2026 | TODO | Prompt chaining và cache |
| [06](../weeks/week06.md) | 28/12/2026–03/01/2027 | TODO | Proxy/demo/benchmark |
| [07](../weeks/week07.md) | 04/01–10/01/2027 | TODO | Phân tích lỗi, ablation, báo cáo |
| [08](../weeks/week08.md) | 11/01–17/01/2027 | TODO | Buffer và hoàn thiện |

## Số liệu đã xác minh gần nhất

- **PILOT-01-LOCAL-OFFLINE mới:**6localrawresponses/6attempts/retry0/allstop/noerror/52,321s; input814/output470tokens, knownAPIfee0USD, hardware/energyunknown. Selfreview6/6:3correct3incorrect; auto2correct2incorrect2unknown. Findings4records/4IDs, gradinggap2IDs overlap. Rawjoinlocal4/30gradeable và26missing-or-invalid; fullscope0assigned/30unknown. Full652PASS/5,98s (3newmocktests); Notebook18 clean7code/0errors/10tables/1realPNG/2.125s, guard/visualQA PASS. [Report](../../2026-12-03/reports/110517-348223-local-offline-microbatch.md). Đây là6prefixtrainIDs, khôngphải representative model/fullthree-tierbenchmark. Các mốc pilot0responses bên dưới là lịch sử trướcđợtnày.

- **LABEL-01-GRADER-PREP mới:**649tests PASS/5,91s,112cases mới; fixture93cases=number39/MCQ24/expr30, expected31correct/11incorrect/51unknown và93contractsPASS. Beforeverdictdeviations64 không phải64lỗi dataset/model;58prediction-format deviations báo riêng/có thểtrùng. Notebook17 clean7code/0errors/8tables/1syntheticPNG/2.102s, guard/visualQA PASS. [Report](../../2026-12-03/reports/095045-696061-grader-offline-audit.md). Legacy source-parser AST giữ nguyên; realpilot30 vẫn0assigned/30unknown/results0. Các mốc test bên dưới là lịch sử.

- **BASELINE-01-PREP:** full537PASS/5,71s;33cases mới. Notebook16 externalclean7code/0errors/7tables/1syntheticPNG/2.488s; guard/visualQA PASS. Synthetic8rows chia4val/4test; realpilot30check-only assigned0/unknown30, results0. [Report](../../2026-12-03/reports/092427-062762-baseline-offline-preparation.md). Các mốc tests bên dưới là lịch sử, không phải lượt chạy mới.

- **EDA-01-STRUCTURE mới:** shared `src/eda.py`/CLI/Notebook01, 2.995rows/2.932groups, leakage0; train-length rows2008. Notebook7code/0errors/8tables/3figures/2.329s; full504PASS/4,15s. [Report](../../2026-12-03/reports/090305-319356-eda-structure-offline.md). Các mốc tests bên dưới là lịch sử, không phải lượt test mới.

- **METRIC-01/LABEL-01-PREP mới:**469tests PASS/3,99s;59cases mới gồm ví dụtínhtay/APGRtrapezoid/CPTobserved/missingness/strictJSONL/hash/modelcontract/regrade/CLIexport. Readiness scope30:0assigned/30unknown;missing30/tier,responsefindings0 vìlogs0. [Tests](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/tests-full.json) · [Readiness](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/label-readiness.json).
- **Notebook14:** cleanprocess/in-processIPython4code/0errors/1,347s,visualQA PASS;RunAllkhôngmodelcall/khônglabelwrite;toyfigure làsynthetic,không phải benchmark. [Notebook](../../../notebooks/14_metrics_and_label_readiness.ipynb) · [Execution](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/notebook14-execution.json).


- **Đợt MODEL-01-GUARDS:** 410tests PASS/3,36s;local smoke39 đúng,128in/77out,11,70s,1attempt/retry0/0USD API fee. Không đo điện/phần cứng. PaidGemini0,pilot0,labels0. Notebook13 clean-process/in-processIPython4cells/0errors/0,927s vàvisualQA PASS. [Tests](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/tests-full-final.json) · [Smoke](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/smoke-local-accounting.json) · [Notebook execution](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/notebook13-execution.json).
- **Lifecycle:** từ2026-12-01,Pro2.5→Flash3.8 vàFlash2.5→Flash-Lite3.5,giá modelthaythế. Chưa thayconfig;Gemini smoke/pilot chờmodel + USDcap. [Nguồn/decision](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/model-lifecycle-check.json).


- **V2 hiện hành:** 150506-226498-data-registry-v2;2.995câu,MATH900(225/level),ViGSM8K1.000,ViMathQA900,VNHSGE195. Split train/val/test2.008/493/494;VNHSGE target=null,không phải quota thiếu. [Release summary](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/release-summary.json).
- **Native verification PASS:**10files/24.753staging rows;10.091finding records/8.392unique flagged rows;quarantine vàINFO không đồng nghĩa gold sai. Group leakage0. Dataset SHA 4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128;manifest SHA f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359. [Native verify](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/native-verification.json).
- **Registry1.168→1.439:**171decisions với5priorreview supersede và1priorfix bảo toàn;106replacement decisions mới(95review/5fix/6quarantine).101 selected ID mới đã hash-bound review/correction,0pending;V1 giữ nguyên. [Current registry](../../../configs/data_corrections.jsonl).
- **So V1:**101IDvào/102IDra,2.894IDchung;27gold,13question,33explanation,4choices,46content-hash,12group-ID,497split,73review-status changes trong cácIDchung. Các cột có thể trùngID. [Deltas](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/common-field-deltas.json).
- **Kiểm chứng mới:**Notebook12 clean process/in-process IPython kernel,5/5cells,0errors,10,110s;1embedded figure,visualQA PASS. Fullpytest379PASS/2,92s. Lượt kernel ngoài trước đó bị ngắt,không được coiPASS. [Notebook](../../../notebooks/12_data_registry_v2_release.ipynb) · [Execution](../../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/notebook-execution.json) · [Tests](../../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/tests-full.json) · [Visual](../../../data/processed/audits/2026-12-02/151441-900989-data-registry-v2-handoff/visual-qa.json).
- **Provenance:**160prior artifacts và35source/test hashes giữ nguyên;V1/packet/raw snapshot không sửa. Các source pins/translations và trace trước/sau đều giữ trong manifest/audit.
- **Giới hạn/việc còn:**DATA-02/03 vàDATA-COMPLETION giữ PARTIAL cho phần hồ sơ/case còn mở;human đã review theo xác nhận của người dùng. Không tự tạo coverage hay yêu cầu rà lại toàn bộ.8targetedMATH chưa cóIDlist;1026/627 vàquarantine/caveat giữ ngoài release/chỉ mở lại khi cóevidence mới. V1VNcoverage2.096/2.096 không tự kế thừa qua changedhash. Local probe1câu đã chạy ởđợtguards;paidGemini/pilot/labels0. Không suy probe thànhcoverage toànrelease.
- **Preflight ở đợt trước:** Python 3.10.12 đúng venv; key-present=true (chỉ boolean); Ollama `/api/tags` reachable và có `qwen2.5:3b`. Ba CLI dry-run PASS, cùng 30 train IDs/seed 42, nguồn MATH 8 / VG 8 / VM 7 / VNH 7. [Preflight](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/model-preflight.json) · [Pilot ID/hash manifest](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/pilot-selection.json).
- **RESEARCH-01 DONE:** [Notes](../notes/related_work.md) từ RouteLLM/FrugalGPT; đã sửa mô tả metric tuần 2. APGR cần cả curve; CPT là strong-call share để đạt PGR, không phải accuracy tuyệt đối hay USD.

- **Code inspection đợt trước (đã xử lý ở guards):** các thiếu sót cap/latency trước đây đã sửa và có tests. Paid migration vẫn chưa được kiểm inference. [Kế hoạch hiện hành](../plans/model-pilot.md).

- **Bàn giao preparation PASS:** 62/62 file bảo vệ giữ hash; 224 local links/0 broken; `git diff --check` PASS. Ba tầng còn 30/30 pilot IDs pending mỗi tầng. Không pytest/Run All mới, không generation; local branch `data/math-gold-batch02`, không stage/commit/push/merge. [Checks](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/handoff-checks.json).

### Baseline trước DATA completion

- **DATA-05 census DONE:** rà đủ816/816 còn lại +84 trước =900 ID input có quyết định. Đợt mới812 giữ gold/3 sửa gold/1 quarantine;11 findings/11 ID (7 NOTE,3 ERROR,1 WARNING). Không còn lịch sampling hoặc hàng đợi MATH selected chưa rà. [Ledger816](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/gold-reviews.jsonl).
- Version **`145009-472695-math-gold-full-pass`**:2.995 câu = MATH899 +ViMathQA900 +ViGSM8K1.000 +VNHSGE196;train/val/test2.007/493/495. **899 MATH reviewed/0 not_reviewed**, level2/3/4/5=225/225/224/225. Toàn selected993 reviewed/2.002 not_reviewed. [Verify](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/version-verification.json).
- Ba gold sửa: probability582 `0.20`→`C`; algebra612 `9`→`1,9`; number_theory35 bỏp.m.,đúng `04:51:06`. Giữgold_raw/question/explanation/choices.1ID1026 thiếu giả thiết nguyên→quarantine,0IDthêm,0IDchungđổi split. Hai MATH đã review vẫn unresolved ngoài selected:1026 mới và627 cũ.
- Tại baseline `145009-472695-math-gold-full-pass`, DATA-04 còn thiếu1 MATH do quarantine;DATA completion sau đó đã bổ sung replacement được giải/dịch/review riêng và đưa quota lên900. Các số baseline dưới đây không mô tả version hiện hành.
- Registry1.036 (append816,prefix220 byte-identical):review987/fix39/fix_and_revalidate2/quarantine8. Staging24.753:eligible17.822/quarantine840/duplicate205/deferred5.886/excluded0. Pipeline9.649 findings/7.958 ID gồm INFO,không phải số gold lỗi.
- [Notebook09](../../../notebooks/09_math_source_gold_full_pass.ipynb) clean RunAll **9.471giây/12cell/7code/0lỗi**, visualQA PASS. Native build/verify và4 issue checks PASS;203/204 protected hash giữ nguyên,chỉ registry append.354test là kết quả batch02 được reuse với core/test hash không đổi,không phải pytest mới.
- DatasetSHA `c69450ac98a943e40c8fa9232a184e98c77f76d672862db5416cef16bb270ae2`;manifestSHA `458a1c0880adf43427eee3cc97029b6afa325380348834379f2ae80db40a8e95`. [Review summary](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/review-summary.json) · [Plan](../plans/math-gold-full-pass.md). Self-review,1context-aware,independent/human0;semantic_quality not_certified;API/Ollama/routing0,usage/cost null.
- **Bàn giao full-pass PASS**:537 local links/0broken,hash/prefix/Git/read-back đạt. Local `data/math-gold-batch02`,không stage/commit/push/merge. [Evidence](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/handoff-checks.json).

## Lịch sử các đợt trước full-pass

Các mục dưới ghi kết quả tại thời điểm từng đợt; số liệu hiện hành là phần trên. Lịch strata/sampling trước đây đã được thay bằng census hoàn tất, không còn là việc phải làm.

## Checkpoint kết quả mới

| Task ID | Kết quả | Trạng thái | Bằng chứng |
|---|---|---|---|
| DOCS-01 | Chuyển19tài liệu plan/progress/notes ra khỏi thư mục ngày; weekly đủ8 file | DONE | Report di chuyển + migration.json |
| DOCS-02 | Dashboard, WORKFLOW v2, AGENTS,8 role và mẫu task/result đã ghi quy tắc cập nhật ngay | DONE | Hướng dẫn/8 role đã kiểm tĩnh PASS và có 61 test đạt |
| DOCS-03 | Kiểm link, policy, Git và hash dữ liệu | DONE | 61 test pass; 8 role static PASS; link/hash/lịch sử/Git đạt |

## Giới hạn và nơi cập nhật

Mục tiêu tám tuần ở [project](../project.md), việc cần làm ở [next-steps](../next-steps.md). Không tự kế thừa trạng thái review qua hash khác; không gán response thiếu thành sai/nhãn 3. Không commit/push/merge khi chưa có yêu cầu. Các snapshot tiến độ cũ chỉ lưu trong [history](.).

## Kết quả kiểm chứng đợt tổ chức templates

- 61 test policy/agent/reporting pass trong 0,15 giây; kiểm tĩnh đủ 8 role PASS, runtime_verified=false. Không chạy workload subagent, API hoặc pipeline dữ liệu.
- Đã chuyển 19 tài liệu, giữ đủ 8 tuần; 9 snapshot kế hoạch/tiến độ cũ giữ nội dung trong history. Thư mục ngày chỉ README/report.
- Báo cáo lịch sử chỉ đổi local link theo di chuyển, không sửa số liệu/kết luận. Bốn notebook chỉ đổi link markdown; toàn bộ code cell/output/metadata giữ nguyên, không rerun. Hash notebook sau đổi link ghi trong report di chuyển.
- Tại mốc tổ chức templates trước đó, version khi ấy có2.116 câu/MATH20; đây là số lịch sử. Version hiện hành đã2.996/MATH900 như bảng trên.
- DOCS-01/02/03 hoàn tất. Tại mốc tổ chức templates, DATA-01 còn dở; hiện DATA-01/04 đã DONE; ưu tiên người dùng mới nhất là tiếp tục data trước model. Phải cập nhật templates ngay mỗi kết quả mới, gồm partial/fail/blocked.


## Mốc dịch MATH trước DATA-05

- DATA-01:900/900 bản dịch,880 mới; hash/LaTeX/số đạt. [EN/VI đầy đủ](../../../data/interim/math-translations/110020-728050-math-translation-continuation/assistant900/translation-pairs.jsonl).
- DATA-02: mẫu ngẫu nhiên30/880 mới, seed42; second-pass bằng trợ lý:0 lỗi ngữ nghĩa,2 lỗi dấu câu đã sửa có before/after/hash; chưa có review độc lập, QA mở rộng toàn nguồn còn dở. [Kết quả](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/translation-qa30-results.jsonl).
- DATA-04: build/verify PASS2.996 câu;900 MATH,0 group leakage theo khóa hiện tại. Raw MATH vẫn còn5.887 deferred và713 quarantine; mục tiêu pool900 đã đủ, không tuyên bố dịch toàn bộ7.500 raw.
- API calls0; model phiên/usage/cost không đo được, giữ unknown/null. Notebook04 Run All12,307 giây/0 lỗi, hình PNG đã xem; 322 test đã pass; hash/link/Git kiểm cuối, chưa chuyển sang Ollama.
- Các checkpoint trung gian/batch bị chặn literal12/3 đã sửa trước nhập; dấu vết trong [artifact](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/progress-checkpoints-before-consolidation.md).

DATA-01 và DATA-04 DONE theo phạm vi dịch/build/verify/notebook:900/900 và2.996 câu. [Notebook04](../../../notebooks/04_math900_translation_review.ipynb),10 cell/6 code/1 hình; Run All từ `.venv`,0 lỗi. DATA-02 vẫn PARTIAL vì chưa review độc lập/QA mở rộng các nguồn. Kiểm bàn giao cuối PASS:322 test,126 protected hash không đổi, link local và git diff --check đạt; xem [handoff-checks](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/handoff-checks.json).

**Bàn giao đợt dịch đã đóng:** DATA-01/04 DONE;322 test pass,126 file protected giữ hash; version/legacy/raw cũ không đổi, không stage/commit/push/merge. Ollama chưa test.

## Đợt QA dữ liệu trước DATA-05 — 114217-630176-data-qa-expansion

- Phạm vi đã hoàn tất: **120 mẫu phân tầng** (30 mỗi nguồn, 10 mỗi split, seed20261130), **8 ID thay thế** và **2 ID đơn vị ngoài mẫu**. Ba nhóm được thống kê riêng; 30 MATH trong mẫu120 chỉ rà EN/VI, không xác nhận gold nguồn.
- QA120: accept100, accept_with_note4, fix14, quarantine2; **21 findings/19 ID**. Rà8 thay thế: accept6/fix2, **2 findings/2 ID**. Hai ID46/46cm vẫn quarantine vì chưa có bằng chứng mới về quy ước đơn vị.
- Append98 quyết định có ID/revision/hash/before/after/evidence: review80/fix16/quarantine2; registry135. Chỉ1 đổi gold (`vnhsge-MET_Math_IE_2022_9`,D→C). 16 dòng sửa trong staging,10 có trong tập chọn cuối. Giữ byte-prefix37 và127 quyết định trước.
- Gate `gold_choice_text_nonunique`: quarantine khi nội dung lựa chọn đúng lặp nguyên văn dưới nhãn khác sau NFC/collapse whitespace; không đồng nhất số/đơn vị/ký hiệu. Scan đầu16 dòng,1 đang chọn; cả16 đều quarantine sau gate. Không tự đặt distractor thay thế.
- Build đầu `114217-630176-data-qa-expansion` PASS; rà8 ID thay thế phát hiện2 lời giải lỗi nên xuất `114217-630176-data-qa-expansion-v2` riêng. V1→V2 giữ nguyên IDs/split/question/gold, chỉ2 explanation thay đổi. So version đầu vào:8 ID ra/8 ID vào,451 ID chung đổi split,8 ID chung đổi content;hai sửa explanation bổ sung thuộc ID mới được chọn. Phải dùng đúng version/hash cho thí nghiệm tiếp.
- Notebook05 clean Run All PASS:13 cell/9 code,0 lỗi,4,506 giây; PNG đã xem, nhãn/legend đọc được. SHA notebook `17090ba7fa1caf854e624ac62c1efa8b1f56042ccb6f70451dd903d02e889337`.
- 93 test adapter/quality pass trước tích hợp; **331 test toàn suite PASS/2,09 giây**,hash/link/Git PASS. Không chạy API/Ollama, không tạo nhãn; reviewer độc lập/human0. DATA-02/03 vẫn PARTIAL ở phạm vi project; checklist đợt hữu hạn xem [plan](../plans/data-qa.md).
- [Review summary](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/review-summary.json) · [Notebook05](../../../notebooks/05_data_qa_review.ipynb) · [Visual QA](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/notebook-visual-qa.json). Các checkpoint trung gian (cả FAIL và phục hồi) giữ nguyên trong [snapshot](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/templates-before-final-summary.json).

Kiểm bàn giao QA cuối: FAIL; full suite PASS; hash/link/Git FAIL. [Bằng chứng](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks.json).

Hiệu chỉnh kiểm bàn giao:331 test PASS/2,09giây. Assertion đếm ID chung kỳ vọng10 sai vì2 sửa explanation thuộc ID mới2401/4849;thực tế8 ID chung đổi content. Đã sửa thống kê,không sửa dữ liệu;đang tiếp tục hash/link/Git.

Kiểm bàn giao tiếp nối: PASS;331 test đã PASS,không rerun;hash/link/Git PASS. [Kết quả](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks.json).

**Bàn giao đợt QA đã đóng:** checklist hữu hạn120+8+2 DONE;331 test pass,Notebook05 clean RunAll/visualQA PASS,143/148 hash baseline không đổi và5 thay đổi đúng phạm vi,hai version mới giữ nguyên hash;local links/git diff --check PASS. DATA-02/03 toàn project PARTIAL;DATA-05 là ưu tiên data tiếp,không tự chuyển MODEL/Ollama. [kiểm bàn giao](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks.json).

## DATA-05 — batch01 đã đóng

Batch28 hữu hạn DONE;task toàn pool **PARTIAL:28/900**,còn872. [Plan](../plans/math-gold-review.md) · [Kết quả](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/review-summary.json) · [28 lời giải trước gold](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/blind-solutions.jsonl) · [3 ghi chú](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/followup-review-queue.jsonl). Seed2026113005,loại math-algebra-1161 vì đã thấy gold trong setup preview;không loại theo gold đúng/sai. So khớp biểu thức/đơn vị thủ công,không xóa đơn vị bằng normalizer.

Đã bổ sung module/CLI dùng chung với notebook và16 test về lấy mẫu,che gold,hash stale,scope review,không ghi đè. Các lần lỗi import/assertion/NaN và phục hồi giữ trong artifact;checkpoint trung gian ở [snapshot](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/templates-checkpoints-before-consolidation.json). Build đã xuất một lần,không re-export khi sửa assertion. Không thay nội dung nguồn/translation/gold hoặc loại câu nào.

**Kiểm bàn giao DATA-05: PASS**;347 test/Notebook06/visualQA/hash/link/Git đạt;161/162 baseline file giữ hash,chỉ registry append135→163. [Bàn giao](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json). Batch28 DONE;DATA-05 PARTIAL28/900,còn872;không stage/commit/push/merge.

## DATA-05 — batch02 đã đóng và PR

Batch02 hữu hạn DONE; DATA-05 project **PARTIAL56/900**, còn844. [Plan batch02](../plans/math-gold-review-batch02.md) · [Report](../../2026-11-30/reports/135849-968031-math-gold-batch02.md) · [Review28](../../../data/processed/audits/2026-11-30/135849-968031-math-gold-batch02/gold-reviews.jsonl) · [2 notes](../../../data/processed/audits/2026-11-30/135849-968031-math-gold-batch02/followup-review-queue.jsonl).

GIT-01 đã hoàn tất theo yêu cầu:commit/push phần trước batch02 vàmởPR#3 vào main. Staged-diff ban đầu phát hiện1newlineEOF thừa trongreport095108, chỉ trim newline không đổi nội dung lịch sử;push403 do chọnaccountCLI thiếu quyền được phục hồi bằngaccount chủrepo đãđăngnhập,giữcùngcommit. Batch02 guard mặcđịnh dừng đúng ở4/geometry/val hếtmẫu;offset1 được chọn explicit trước xemđề/gold vàcó7test mới,khôngfallbackngầm. CheckpointFAIL/phụchồi ở[snapshot](../../../data/processed/audits/2026-11-30/135849-968031-math-gold-batch02/templates-checkpoints-before-consolidation.json).

**Kiểm bàn giao batch02 PASS** ([evidence](../../../data/processed/audits/2026-11-30/135849-968031-math-gold-batch02/handoff-checks.json));354test/Notebook07/visualQA/hash/link/Git PASS;173/177baselinegiữhash,4đổiđúngphạmvi.

GIT-01 kiểm lại PRkhôngkhớp giảđịnhOPEN;metadata đãđọc:state=MERGED,head=46f2f0c,base=main. Giữbằngchứng,không lặptạo/push/merge;đangđốichiếu trạngtháithựctếtrướcbàngiao.

GIT-01 checkpoint cuối:GitHub xác nhận PR#3 MERGED lúc`2026-11-30T14:04:45+07:00`,mergecommit`4510619`,headvẫn`46f2f0c`. Phiênnày không thực hiện lệnhmerge;batch02vẫnlocal,chưacommit/push. Đây làthayđổitrạngtháitừlúc tạoOPEN,khônglặptạoPR.

## DATA-05 — batch03 hiện hành

Batch28+targeted1 đã hoàn tất;project **PARTIAL84/900 selected,còn816**,cùng1 case unresolved ngoài selected. [Plan](../plans/math-gold-review-batch03.md) · [Report](../../2026-11-30/reports/142549-300382-math-gold-batch03.md) · [Review28](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/gold-reviews.jsonl) · [Follow-up queue](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/followup-review-queue.jsonl).

Không tự sửa gold92 hoặc thêm ràng buộc canonical vào nguồn để hợp thức hóa đáp án. Phản ví dụ và cận tồn tại được lưu trước mở gold;chờ review độc lập/bằng chứng quy ước mới trước release. Câu replacement thuộc cohort targeted riêng,tổng901 bản dịch không được báo là901 câu selected. Mẫu28 theo split input;37 split đổi thuộc version output.

**Kiểm bàn giao batch03 PASS** ([evidence](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/handoff-checks.json));Notebook08/visualQA/native version và29 phép kiểm đã PASS. [Checkpoint trước hợp nhất](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/templates-checkpoints-before-consolidation.json).

Checkpoint strata tiếp theo:đã kiểm metadata versionmới,cả3cyclicoffset đều thiếu ít nhất1stratum. Batch03khôngbịchặn;batch04phảicólịchexplicit theotừnglevel/topic hoặc mởrộngsampler cótest trước chọnmẫu,khôngretrychỉđổiseed. [Bằng chứng](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/next-batch-split-availability.json).

## DATA-05 full-pass đã hoàn tất rà và kiểm notebook

816/816 đã rà,812 giữ gold,3fixgold,1quarantine;899/899 MATH selected đã self-review. Chi tiết ở số liệu hiện hành;checkpoint từng đoạn và cả lỗi người rà giữ trong [snapshot](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/templates-checkpoints-before-consolidation.json). Không tiếp tục lịch sampling;follow-up và quota xem next-steps.

DATA completion IN_PROGRESS:`153245-747204-data-task-completion`;người dùng giao nốt các task DATA. Bổ sung1 MATH,sửa/đóng mọi hồ sơ followup,QA mở rộng/build/notebook. Không tự nhận reviewer độc lập. [Plan](../plans/data-completion.md).

DATA completion checkpoint:19hồ sơ đã có disposition (7fix,4exclude giữraw,8caveat);phát hiện thêm hệsốdiscriminant3→6ở763,đãsửa cùngsignnote. Replacement210 giải/dịchtrướcgold=2khớp,nativebundleaccept. Registry1036→1037,supersede11cótraceriêng;pin120VNQA mới40/source,0đãrà. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion.

VN QA checkpoint:40/120đãrà,cohort mới40/source;sourcegold kếtquảtrongdata/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-reviews-000.jsonl,không phải reviewer độc lập.

VN QA checkpoint:80/120đãrà,cohort mới40/source;sourcegold kếtquảtrongdata/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-reviews-040.jsonl,không phải reviewer độc lập.

VN QA checkpoint:120/120đãrà,cohort mới40/source;sourcegold kếtquảtrongdata/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-reviews-080.jsonl,không phải reviewer độc lập.

DATA completion:120/120 VN đã rà,106accept/3note/7fix/4exclude;thêmgate solution_trace_in_question(GSM),7regressiontests,100adapter/qualitytestPASS0.79s. Scanraw2tracerows,1selected;chưabuildbảncuối,chờreplacementVN4câu. Sourcegoldkhôngtựcoilàreviewđộclập.

DATA completion integration:120VNreviewgiữcohortriêng,14findings/14ID(7fix/4exclude/3note),0đổigold. Whole-selectedlanguagescanthêm2VGanswer-as-question→exclude;6VNselectedcầnbù. VNH2022_44khôiphụcdấutrừtừcôngthứchiệnrõtronglờigiảinguồnvàsửa2dòngđạisố,VNH2019_36sửađóngbiênCđúngm≤-3/4. Registry1159;chờpreflight/replacement/build. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-review-summary.json.

NativepreflightPASS:giữ2989/2995inputIDs,6VNexcluded,thêmMATH210vàpin6VNreplacementchưarà;gate2rawtrace(327excluded,4722quarantine). Chưaxuấtversioncuốitrướckhireview6câu. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/preflight.json.

Fullsuite thựcchạyPASS361tests/2.96s,saucoregate+7regressioncases. Khôngreuse354nhưlượtmới. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/tests-full.json.

Replacementreview6:4accept,1fixgold2690(10→12,1/7phầncònlại14),1reject4033vìkèmlờigiải. Whole-poolprosescan31rawrows,1inputselected4359→exclude;gateproseđãbổsung,chờtestmới. Pin2replacementVGtiếp theo cùngranking,khôngchọnđộdễ;registry1166. Chưabuildrelease.

DATA completion replacementđãchốt:8VNcandidateđãrà,7accepted(1goldfix2690,1explanationwording4128),1reject4033;2additional4128/5334goldkhớp. Registry1168;105adapter/qualitytestsPASS0.75s với12regressioncasesmới. Chuẩnbịfinalbuild2996/MATH900vàkiểmtoànbộrelease.

DATA finalbuild/verifyPASS:`153245-747204-data-task-completion`,2996câu/MATH900(225mỗilevel),900reviewed/0pending. Giữ2988inputIDs,7ra/8vào,0commongold/split changes;14commoncontentchanges,1goldfixởreplacement2690. HaiGSMgateskhôngcòntrongselected. Registry1168;chờNotebook10/QA/report.

DATA buildchốtPASS2996câu,quotaMATH900đủ(225/level),0MATHpending;7inputra/8mẫumớivào,0commonsplitchanges. 366testsPASS2.90s(12regressionmới). Chuẩnbịpacketreviewđộclập2996IDtáchquestions/referencecóhash;chưareviewerđộclậpđượcrun. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/independent-review-packet/manifest.json.

DATA-02 independentassistantreviewđãđượcuserchophép;3math_reviewerread-onlykhácngữcảnhđangchạyfullVN2096rows. CheckpointVG250/1000,ViMathQA300/900,VNH60/196;tạmWARNcógold/content/OCRfindingschờparentđốichiếu,khôngsuyratoànbộđãsạch. ChưađổidatasetV1. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/subagent-jobs.json vàindependent-review-progress.json.

Independentvimathqacheckpoint:525/900,lưu10findingscóhash/spanởdata/processed/audits/2026-11-30/153245-747204-data-task-completion/independent-findings/vimathqa-01.json;parentchưatíchhợp,spanvalidationlỗi0.V1giữimmutable.



## MODEL-01-MIGRATE — đang chuẩn bị (194328-259319-gemini-migration-preparation)

Người dùng yêu cầu kiểm tiến độ và tìm cách giải quyết Gemini cũ không còn hỗ trợ. Đã đọc workflow/templates/tuần1–2 và bàn giao cuối; giữ workspace dirty. Catalog read-only bằng API key hiện hành exit0, có `gemini-3.5-flash-lite` và `gemini-3.8-flash`; không inference, không kết luận quota/khả năng generation. Nguồn Google xác nhận alias2.5 tự route từ01/12/2026.

Phạm vi tiếp: profile migration opt-in riêng (không sửa default), cấu hình thinking/giá có nguồn và thời hạn, hỗ trợ chọn profile nhất quán CLI/notebook, tests/mock và kiểm metadata/counting không generation nếu API cho phép. Paid smoke/pilot chờ trầnUSD; không tự thay định nghĩa nhãn. Artifact: `data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/session.json`.

## Nhật ký checkpoint trước (lịch sử)

Các số coverage/trạng thái ở phần này là mốc cũ; dùng checkpoint hiện hành và task board ở đầu tài liệu để tiếp tục.

<!-- VN-REVIEW-100014-686231-vn-review-batch-next -->
DATA-02-IR IN_PROGRESS `100014-686231-vn-review-batch-next`: phạm vi ViGSM8K341–540 và ViMathQA301–500 (400ID dự kiến),questions-first/lưu hash trước reference. Kếthừa836coverage và81dispositions;V1/registry chưađổi. Core/testhash khớp lượt379PASS trước,không báolượtpytestmới. Tuần2 khôngđổi. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/session.json`.

Data-integrity checkpoint `100014-686231-vn-review-batch-next`: phát hiện batch rows741–760 ghép nhầm đáp án/ID. Dừng dùng kết quả đó;20rows giữ cờ context-aware, không tính questions-first/blind coverage. Lần audit phụ trợ đầu tiên không chạy vì `python` không có trong PATH; đã chuyển sang venv, không có thao tác nào bị thực hiện ở lần lỗi. Bằng chứng:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/context-audit-shell-failure.json`. V1/registry không đổi.

Review-integrity correction `100014-686231-vn-review-batch-next`:rows741–760,20rows mispaired đãđược giữ bảncũ và thay ledger hiệnhành bằngID/hash/question đúng. Do reference đãtruycập trước phát hiện,lần rà lại này context-aware,không tính blind/questions-first. Coverage unique không đổi1246;matches/flags cập nhật theo ledger mới. Trace:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-741-760.jsonl`;superseded ledger:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/reviews-superseded-before-correction.jsonl`. V1/registry khôngđổi.

Integrity correction rows691–730/750: post-reference arithmetic/answer-entry errors corrected by ID/hash; `data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-691-730-and-750.jsonl`. Affected records context-aware. Earlier mispaired rows741–760 and correction retained separately. Coverage IDs remain1256 unique; V1/registry unchanged.

Review integrity updates: all rows741–760 are post-reference context-aware;33 additional exact-ID answer/arithmetic corrections across691–730/750 saved in trace. Superseded ledger preserved. Blind/questions-first remains separate from corrected review count. Current coverage ledger unique IDs1256; current match count recomputed. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-691-730-and-750.jsonl`,`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-741-760.jsonl`.

Post-reference reconciliation checkpoint: current ledger has420 unique review IDs, including10 rows731–740 backfilled blind and20 rows741–760 corrected context-aware; previous answer-entry mismatches were preserved separately. Additional exact-ID review corrections are in `data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-all-candidates.jsonl`. Coverage remains1256. Counts updated in review-summary.json. V1/registry unchanged.

<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-BEGIN -->
**Checkpoint IN_PROGRESS `100014-686231-vn-review-batch-next`:** thêm 580 review questions-first;495 reference matches/85 mismatch hoặc unresolved. CoverageVN **1416/2096**:ViGSM8K920/1000,ViMathQA300/900,VNHSGE196/196. Còn680VN;findings mới đang đối soát,không suy mismatch thành gold sai. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/reviews.jsonl`,`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-summary.json`. Trợ lýcoordinator,không reviewerđộc lập/human mới;V1/registry và81adjudications trước không đổi;tuần2 không đổi.
<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-END -->

Correction helper FAIL before writes: expected40 but exact batch contains39IDs. No ledger/V1/registry changed. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/correction-911-950-assertion-failure.json`.

Checkpoint `100014-686231-vn-review-batch-next`: ledger hiện tại580 ID,coverage1416;39 corrections911–950 và20 misalignment741–760 đều context-aware,trace đãlưu. Current matches495,mismatch/unresolved85. V1/registry vàprior81 dispositions không đổi.


Latest checkpoint `100014-686231-vn-review-batch-next`: coverage VN1416/2096 (VG920/1000, VM300/900, VNH196/196), còn680; run ledger580 rows,495 reference matches/85 mismatch-unresolved. Rows741–760 đãcorrected sau misalignment (20 context-aware), rows911–950 có39 post-reference corrections; traces ở `../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next`. Prior81 dispositions/V1/registry giữ nguyên. Bước tiếp: ViGSM8K row921 và ViMathQA row301.

Checkpoint `111236-621759-vn-review-microbatch`: scope corrected from planned VG921–930 to actual uncovered VG791–810 + VM301–310. Blind micro-batch30 rows:29 matches,1 assistant arithmetic mismatch;post-reference correction trace saved. Coverage now1446/2096 (VG940/1000,VM310/900,VNH196/196),remaining650. V1/registry/prior81 unchanged. Evidence:`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/review-summary.json`,`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/coverage-index.jsonl`.


### Migration API đã xác minh từ Google
Nguồn mới yêu cầu bỏ sampling `temperature` và thay `thinking_budget` bằng `thinking_level`;3.8 không hỗ trợ minimal. Đã thêm profile candidate Flash-Lite3.5/minimal vàFlash3.8/medium, cùng chọn profile opt-in bằngNLP_MODELS_CONFIG;default2.5 vẫn bịchặn. Đang test serialization bằng SDK thật/mocknetwork, chưa generation. Profile dùngpublic Standard price0.30/2.50 và0.75/3.75USD/Mtokens;3.8 tănggiá01/01/2027,không phảiaccount-effectiveprice.


### MODEL-01-MIGRATE test checkpoint — 59 PASS / 2 FAIL
Lượt targeted đầu có2testpayload lỗi do mock SDK trên class dùnglambda thiếu self;không network/generation. Đã đọc lạiclient vàthửserializationThinkingConfig trongSDKthật:minimal/medium đều được hỗ trợ. Đang sửatestmock,không sửa kếtquả thực thànhPASS. Evidence:`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/tests-targeted.json`.


### MODEL-01-MIGRATE checkpoint — targeted61PASS, metadata/counting
SDKserializationtest đã sửa mock và61/61targetedPASS/0,89s. Read-only metadata2 +nativecountTokens2,khônggeneration. Kết quả từngmodel lưu trong`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/gemini-preflight.json`;chỉ metadata/counting,không chứng minh inference/quota. Đang hoàn thiệnNotebook15/contract/lệnh smoke-pilot vàfullsuite;defaultconfig/dataset không đổi.


### MODEL-01-MIGRATE phát hiện lỗi counting — đã sửa code, đang kiểm
Metadata2/2PASS. Hai lầnSDKcountTokens đều FAIL trướcHTTP vì`CountTokensConfig.system_instruction` chỉ hỗ trợVertex/Enterprise;artifact cũ cófieldtoken_count_requests=2là2lần gọiSDK,thực tế0HTTPcount. Đã kiểmsourceSDK2.33.0vàGoogleAPIproto;clientchuyểnREST`generateContentRequest`bao gồmexactsystem+prompt,keyheader,timeout vàkhôngredirect. Thêmregressiontest;chưa generation.


### MODEL-01-MIGRATE — full suite và REST count PASS

Full suite **487 PASS / 3,80s**. REST count của `gemini-3.5-flash-lite` và `gemini-3.8-flash` đều PASS,105 input tokens/model; không generation. Bằng chứng ở `data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/tests-full.json` và `count-rest-preflight.json`. Live vẫn chờ chốt profile và USD cap.

### MODEL-01-MIGRATE checkpoint contract/dry-run vàNotebook
Contract candidate đãpin vàdry-run3tầng cùng30trainIDsPASS;response rootchưa tạo,inference0. LượtNotebook15đầuFAIL vìnestedrunner thiếuprojectROOT trongsys.path;không ghioutputPASS. Đã lưufailure,đang sửa đườngimport trongnotebookvàrunchạy sạch. Full487PASS không đổi. Evidence:`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/notebook15-first-execution-failure.json`.


### MODEL-01-MIGRATE Notebook15 PASS
Clean Python process/in-processIPython RunAll5code/0errors/0,487s;5HTMLtables,network bịblock trongexecution,inference0. Contract/dry-run3tầng cùng30IDsPASS;response root chưa tạo. Bước còn lại trong scope preparation: đồngbộdashboard/plan/report/link/hash/diff/read-back. Live vẫnchờprofile+USDcap. Evidence:`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/notebook15-execution.json`.

### EDA-01-STRUCTURE — targeted 17 PASS, 1 warning
Shared pandas/CLI mới đã kiểm 17 cases; 1 cảnh báo Matplotlib `vert`, đang sửa sang `orientation`. Chưa Run All notebook/chưa kiểm EDA thật. User quyết định OFFLINE_ONLY_NO_PAID_API; smoke/pilot/labels không đổi. Evidence: `data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/tests-targeted-initial.json`.

### EDA-01-STRUCTURE — CLI V2 PASS
EDA thật: 2995 dòng/2995 ID/2932 nhóm; structural findings 0 records/0 ID, group leakage 0. Export summary+3 PNG, độ dài chỉ train; chưa có semantic QA mới/nhãn/metric model. Evidence: `data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/eda/summary.json`. Notebook đang hoàn thiện; tuần2 routing EDA/baseline vẫn BLOCKED.

### EDA-01-STRUCTURE — Notebook01 Run All PASS
External clean ipykernel/nbclient: 7 code cells, 0 errors, 8 HTML tables, 3 embedded PNG, 2,708s. CLI summary khớp. Startup socket guard được cấu hình; đang thêm runtime probe để xác minh guard trước nghiệm thu offline. Evidence: `data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/notebook-execution-initial.json`. Structural scope còn đang kiểm hình/fullsuite; model/nhãn/baseline vẫn không đổi.

### EDA-01-STRUCTURE — full suite PASS
........................................................................ [ 14%]
........................................................................ [ 28%]
........................................................................ [ 42%]
........................................................................ [ 57%]
........................................................................ [ 71%]
........................................................................ [ 85%]
........................................................................ [100%]
504 passed in 4.15s; evidence `data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/tests-full.json`. Notebook01 guard runtime probe đã thêm và chạy lại sạch, kết quả trong `notebook-execution.json`; đang đọc hình và hoàn tất report/hash/link/read-back. Model/labels/baseline giữ BLOCKED, không inference.

### EDA-01-STRUCTURE — bàn giao PASS (090305-319356-eda-structure-offline)

Đã đọc lại report/notebook/templates. Giữ hash **201/201** tệp bảo vệ; source hashes khớp, dataset/manifest không đổi. **1.024 liên kết local / 0 broken**, `git diff --check` và whitespace file mới PASS. Notebook01 7cells/0errors/8tables/3figures; full504PASS/4,15s; visualQA PASS. Candidate response root chưa tạo, không model/API call mới, không stage/commit/push/merge. [Report](../../2026-12-03/reports/090305-319356-eda-structure-offline.md). Chỉ làm offline; BASELINE-01-PREP TODO, routing EDA/baseline thực vẫn thiếu responses.

### BASELINE-01-PREP — targeted PASS

............................                                             [100%]
28 passed in 1.90s

Evidence: `data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/tests-targeted.json`. Scope chỉ fixtures/offline; chưa Run All notebook hoặc benchmark thực. Giữ mọi lỗi có trace trước khi sửa. Tuần1 không đổi, tuần2 preparation đang làm.

### BASELINE-01-PREP — synthetic demo và real readiness

Fixture8syntheticrows chia4val/4test, cảhai scope READY; B0/B1/B2 accuracy0,25/0,50/0,50 vàhaioracle0,75 (chỉ synthetic). CLI real30trainIDs trảexit2=INCOMPLETE,assigned0/unknown30,khôngresults/metric/nhãn. Evidence:`data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/synthetic-val.json`, `real-pilot-readiness.json`. Không tạo response root/Git operation. Notebook vàfullsuite chưa nghiệm thu.

### BASELINE-01-PREP — Notebook16 Run All PASS

External clean ipykernel:7codecells/0errors/7HTMLtables/1embeddedfigure/2.488s, socket guard runtimeprobePASS. Shared synthetic reports vàfixture/sourcehash khớp; realreadiness30train vẫnassigned0/unknown30,khôngmetrics/labelwrite. Evidence:`data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/notebook-execution.json`. Đang fullsuite vàvisualQA, chưa bàn giao DONE.

### BASELINE-01-PREP — full suite PASS

........................................................................ [ 13%]
........................................................................ [ 26%]
........................................................................ [ 40%]
........................................................................ [ 53%]
........................................................................ [ 67%]
........................................................................ [ 80%]
........................................................................ [ 93%]
.................................                                        [100%]
537 passed in 5.71s

Evidence:`data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/tests-full.json`. Tests/fixtures không phải modelbenchmark; đang kiểm hình vàhash/link/report/read-back. Tuần1khôngđổi; tuần2actualbaselinevẫnBLOCKED.

### BASELINE-01-PREP — visual QA PASS

Đã xem PNG synthetic, axes/legend/title đọcđược vàphânbiệt expectation/realized/twooracles; embeddedimage khớpbytehash. Đã đọc output7bảng, không phải screenshot toànJupyter. Evidence:`data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/visual-qa.json`. Full537PASS/5,71s; notebook7code/0errors. Còn report/hash/link/read-back; actualmetrics/labels0.

### BASELINE-01-PREP — bàn giao PASS (092427-062762-baseline-offline-preparation)

Giữ hash 207/207 tệp được bảo vệ; source/fixture/notebook output khớp, dataset/manifest/config/registry/notebook cũ không đổi. Kiểm 1.057 liên kết local/0broken và `git diff --check` PASS. Full537PASS/5,71s; Notebook16 7code/0errors/7tables/1syntheticfigure,visualQA PASS. Real30train assigned0/unknown30/results0; không model/API call/labels/response export, không stage/commit/push/merge. [Report](../../2026-12-03/reports/092427-062762-baseline-offline-preparation.md). Tuần02 vẫnPARTIAL; chỉ code/offline preparation DONE.

### LABEL-01-GRADER-PREP — phạm vi sửa đã pin

Thêm exactnumeric/nullablegrading diagnostics; legacyparse_number dùng adapter giữ nguyên. Lưu bảntrước của run_models/check_setup trước sửa: summary hiện tính ungraded trong mẫu số accuracy, cần propagateunknown thay vìmodelwrong. Cho phép3codefiles nêu trongsession; 211tệp còn lại giữhash. Không dataset/gold/modelcall. Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/additional-authorized-code-before-hashes.json`.

### LABEL-01-GRADER-PREP — first fixture check PASS

93syntheticcases (number39/MCQ24/expr30), contractmismatches0. Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/first-fixture-check.json`. Đây là gradercontract trên fixture, không modelaccuracy. Đang hoàn thiện auditCLI/tests/notebook; không data/modelcall.

### LABEL-01-GRADER-PREP — targeted PASS

........................................................................ [ 27%]
........................................................................ [ 55%]
........................................................................ [ 83%]
..........................................                               [100%]
258 passed in 2.57s

Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/tests-targeted.json`. Bao gồm gradercũ/mới, strictjoin/baseline/runnerguards; khôngmodelAPIcall. Không đánh dấu DONE trướcfullsuite/notebook/hash/link.

### LABEL-01-GRADER-PREP — auditCLI PASS

93/93casecontractsPASS, findingrecords0/IDs0; oldverdictdeviations64,falseaccepts37,falserejects7,unknownaswrong20. Predictionformat changes báo riêng, không gọi modelaccuracy. AST legacyparse_number/_latex_to_plain/numbers_equal giữ nguyên. Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/audit/summary.json`, `legacy-source-parser-invariance.json`. Fullsuite/notebook còn đang làm.

### LABEL-01-GRADER-PREP — realreadiness vàchecklist

CLI saugraderfix trênđúng30trainIDs:exit2INCOMPLETE/assigned0/unknown30/results0; khôngresponse hoặclabelwrite. Checklist kiểm tay pilot đãsoạn, mọicheckboxmanual vẫnchưađánh dấu, khôngnhậnreviewđãlàm. Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/real-pilot-readiness.json`, [checklist](../checklists/grader-pilot-checklist.md). Notebook/fullsuite đang tiếp tục.

### LABEL-01-GRADER-PREP — Notebook17 initial PASS

Externalclean kernel7code/0errors/8tables/1PNG/2,267s, runtimeguardPASS. Sau đó bổ sung2case strictfixture/before-evidence thiếu verdictkey phảiFAILclosed; không đổi grader hoặc93kỳvọng. Giữinitialexecution/sourcehash, đangfullsuite vàrecompute notebook với auditloaderđãhardening. Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/notebook-execution-initial.json`.

### LABEL-01-GRADER-PREP — fullsuite PASS

........................................................................ [ 11%]
........................................................................ [ 22%]
........................................................................ [ 33%]
........................................................................ [ 44%]
........................................................................ [ 55%]
........................................................................ [ 66%]
........................................................................ [ 77%]
........................................................................ [ 88%]
........................................................................ [ 99%]
.                                                                        [100%]
649 passed in 5.91s

Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/tests-full.json`. Fixtures/contracts không phải modelaccuracy. Đang finalnotebook/visual/hash/link/read-back; khôngdata/model/API/labelwrite.

### LABEL-01-GRADER-PREP — finalNotebook/visualPASS

Finalexternalcleankernel7code/0errors/8tables/1PNG/2.102s; runtimeguardPASS, embeddedPNGhashkhớp, hìnhgốcđãxem/khôngclipping. Full649PASS/5,91s;112testmới. Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/notebook-execution.json`, `visual-qa.json`. Đangreport/hash/link/read-back; realpilot30vẫnassigned0/unknown30/results0.

### LABEL-01-GRADER-PREP — bàn giao PASS (095045-696061-grader-offline-audit)

Giữ hash 211/211 tệp được bảo vệ; parse_number/_latex_to_plain/numbers_equal legacy và model fingerprint/selection/resume functions giữ AST. Chỉ ba codefiles có sẵn được sửa cục bộ, đã lưu bản trước. Kiểm 1.112 liên kết local/0broken, `git diff --check`/whitespace PASS. Fixture93/93, full649PASS/5,91s; Notebook17 7code/0errors/8tables/1hình/guard/visualQA PASS. Real30train assigned0/unknown30/results0, manualgraderreview chưa làm; không model/API/labels/response export, không stage/commit/push/merge. [Report](../../2026-12-03/reports/095045-696061-grader-offline-audit.md). Tuần02 vẫnPARTIAL.

### PILOT-01-LOCAL-OFFLINE — launcherFAIL trước request

Run`110517-348223-local-offline-microbatch`: artifactdriver thiếuROOTtrongsys.path, importsrcFAIL trước khitạoclient/worker. Đãverifyresponse root/runnerlog/worker guard đềuchưatạo, local/paidgeneration0. Giữfailurevàmarkerbanđầu; sửaimport, recovery cùngcap6khôngresetrequestđãtiêu. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/launch-attempt-01-failure.json`.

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

### PILOT-01-LOCAL-OFFLINE — execution PASS, đangmanualreview

6/6localrawresponses,allfinishstop/noerror,elapsed52,321s,requestattempt6/retry0/paid0; khôngresetcap. Sharedjoin rawlocalvalid4/30, fullscopeassigned0/unknown30. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/local-execution.json`, `raw-label-readiness.json`; manualreview chưa kết luận.

### PILOT-01-LOCAL-OFFLINE — manualreview6/6, receiptfinding

Assistantquestions-first/self-review6/6localmicrobatch:3acceptedcorrect/3incorrect; auto2correct/2incorrect/2unknown. Findings4records/4IDs (3modelincorrect,1correctbutformatnoncanonical), gradinggap2IDs; khônghuman/independentreview/khônggoldfix. Native receiptpending_ids làinitialsnapshot6dùsaved6; originalgiữnguyên, derivedreconciliation actualmicrobatchpending0/originalpilotlocalpending24. Sẽfixfuturebookkeeping với tests, khôngrerunmodel. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/manual-grader-review.jsonl`, `receipt-reconciliation.json`.

### PILOT-01-LOCAL-OFFLINE — receipt tests firstFAIL

649prior testsPASS/3newmocktestsFAIL doexpectation IDorderkhôngtínhseedshuffle. Khônggeneration/datachange; giữfailureartifact `data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/tests-full-first-failure.json`. Đãsửaexpectation theopinnedselector, khôngđổiselectionalgorithm.

### PILOT-01-LOCAL-OFFLINE — receiptfix/fullsuite PASS

652 passed in 5.98s

3newmockcases success+ungraded/error/limit; productionselection/generationkhôngđổi. Nativeinferenceđãchạy6lượt trướcpatch, rawreceipt/hashgiữnguyênvàreconciledpending0. Khôngrerunmodel. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/tests-full.json`.

### PILOT-01-LOCAL-OFFLINE — initialvisualFAIL

Hìnhlatency cólegendđèbar/valuecuốicủaViGSM889; giữPNGbanđầuvàtrace `data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/visual-qa-initial.json`. Chỉsửavịtrílegend trongartifactanalysishelper vàrenderhình; khôngrerunmodel/tests/dataanalysisđãxong. Full652PASS/5,98s, rawrequests6/paid0khôngđổi.

### PILOT-01-LOCAL-OFFLINE — Notebook18/visualPASS

Externalcleankernel7code/0errors/10tables/1hình/2.125s; notebookblockallPythonnetworkvàruntimeprobePASS, khônginference. PNGfinalđãxem/khôngoverlap/embeddedhashkhớp; initiallegendFAILgiữtrace. Full652PASS/5,98s. Real6localresponses/selfreview3correct3incorrect; rawjoin4gradable,0assigned/30unknown. Evidence:`data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/notebook-execution.json`, `visual-qa.json`; đangreport/hash/link/read-back.

### PILOT-01-LOCAL-OFFLINE — bàn giao PASS (110517-348223-local-offline-microbatch)

Giữhash 220/220 tệp immutable; raw6response/receipt/questions-firstderivations giữhash, modeldigest/config/dataset/gold/grader khôngđổi. Mộtcodefile sửa pendingbookkeeping cósnapshottrước và3mocktests; checklisttracking đổiPREPARED→PARTIAL6local cóbefore/afterhashriêng. Kiểm 1.157 liênkếtlocal/0broken,diff/whitespacePASS. Full652PASS/5,98s;Notebook18 clean7code/0errors/10tables/1PNG/2,125s vàvisual/guardPASS.6actualmodelrequests/retry0/paid0, assistantreview3correct3incorrect; rawjoin4gradeable/30,labels0assigned/30unknown. Khôngrerunmodel, khôngstage/commit/push/merge. [Report](../../2026-12-03/reports/110517-348223-local-offline-microbatch.md).

### GIT-02 — precommit checks PASS

AccountThanh-xyz ADMIN/dryrunPASS;133intendedfiles/sourceconfigreviewnotebooks/reports,0secretfindings/0forbiddenpaths. Code60files hash khớp652PASS, khôngtest/modelrerun. 1170locallinks/0broken,diffcheckPASS. Explicitgitaddđãchạy; đangfinalindexscan/commit,pushmergechưa xácnhận. Evidence:`data/processed/audits/2026-12-03/114145-154081-git-publish-merge/publish-candidates.json`. Data/.env/venv giữignore.

### LABEL-01-MANUAL-OVERLAY — targeted FAIL

Run `120233-491341-manual-adjudication-overlay`; evidence `data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/tests-targeted-first-failure.json`. 14 failed, 103 passed in 2.56s; chưa notebook/fullsuite/handoff. Không generation/API.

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
