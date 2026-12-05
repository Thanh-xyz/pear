> **SNAPSHOT ĐÃ ĐÓNG** — nội dung trước DOCS-04; số liệu/checkpoint là lịch sử. Trạng thái hiện hành: [progress](../progress.md), [tasks](../next-steps.md). Chỉ đổi đường dẫn khi gom thư mục.

# Nhiệm vụ hiện hành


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

Cập nhật theo bằng chứng sau mỗi kết quả mới. **Checkpoint mới nhất:** [141236-106686-local-coverage-execution](../../2026-12-03/reports/141236-106686-local-coverage-execution.md). [Progress](../progress.md).

## Trạng thái task

| Task ID | Tuần | Phạm vi | Trạng thái | Kết quả hoặc điều kiện còn thiếu |
|---|---|---|---|---|
| DOCS-01/02/03 | 01 | Tổ chức templates và quy ước | DONE | Dashboard, progress, weekly và policy đã chuyển về templates |
| GIT-02 | 02 | Push và merge main theo yêu cầu | DONE | Thanh-xyz; PR #4, merge e009dce; code/data hashes không đổi. Bước nghiên cứu tiếp: LABEL-01-MANUAL-OVERLAY, chỉ offline |
| GIT-01 | 01 | PR phần trước batch02 vào main | DONE | PR#3 MERGED ở mốc trước; không lặp tạo/push/merge |
| DATA-01 | 01 | Dịch MATH pool | DONE | Replacement riêng đã được giải/dịch trước gold; release hiện hành có 900 MATH |
| DATA-02 | 01 | QA dữ liệu VN và bản dịch | PARTIAL |171decisions đã tích hợp V2;replacement pending0;human review được người dùng xác nhận;coverage chưa được ghi theoID/hash;caveat còn mở |
| DATA-02-IR | 01 | Pin review coverage trên V2 | PARTIAL |Human review được người dùng xác nhận;scope/ID/hash/disposition chưa có artifact.8targetedMATH thiếuID;không tự thống kê coverage/không yêu cầu review lại toàn bộ |
| DATA-02-ADJUDICATE-18 | 01 | 19 findings/18 ViMathQA IDs cuối | DONE — proposal/preview | 11fix/7quarantine,6gold changes; không phải release hoặc independent certification |
| DATA-02-RECONCILE | 01 | Flags continuation cũ | DONE — disposition/preview | 72/72ID:26fix/24quarantine/22review,13goldchanges;0chưa códisposition,không chứng nhận24quarantine |
| DATA-REGISTRY-V2 | 01 | Tích hợp DATA V2 | DONE — local technical scope | V22.995/MATH900,registry1.439,nativeverify/Notebook12/379tests/visual/hash/link PASS;replacement pending0 |
| DATA-03 | 01 | Các ca đơn vị/thiếu căn cứ | PARTIAL | Ca chưa đủ bằng chứng giữ ngoài release; chỉ mở lại khi có nguồn mới |
| DATA-04 | 01 | Dataset theo quota | DONE |V2 150506-226498-data-registry-v2:MATH900,VG1000,VM900,VNH195(targetnull),verifyPASS |
| DATA-05 | 01 | Rà gold pool MATH | DONE — self-review | 900/900 MATH self-reviewed; không phải independent/human review |
| DATA-05-FOLLOWUP | 01 | Quarantine và caveat sau census | PARTIAL | `math-intermediate_algebra-1026` và `math-precalculus-627` còn unresolved, giữ ngoài release |
| DATA-COMPLETION | 01 | Chốt DATA và notebook | PARTIAL |LocalV2/Notebook12 nghiệm thu kỹ thuật xong;human review được xác nhận;scope chưa pin,8MATHID vàunresolved cases còn mở;tiếp tục model preparation |
| MODEL-01-PROVIDER-AUDIT | 01/02 | Kiểm key/credit/model alternatives | DONE — operational scope | Auth3/3;8smokes/4PASS;OR0USD/49free;Groq-Gemini USDunknown;report mới đầu trang |
| MODEL-01-PROVIDER-INTEGRATION | 01/02 | Groq default/free-only OpenRouter profile và bounded admission | DONE — technical | FreeBilling verified; context-bound reserve; 4cloudmodels setupPASS;759tests/Notebook22/dryrun30;datasetpilot chưa chạy |
| MODEL-01-FREE-INTEGRATION | 01/02 | Thay model theo tài khoản free đã kiểm | DONE — config/client/setup | Groq20B/120B default; OpenRouterfreeopt-in; GPTkeygiữnguyên nhưngvendor403;no datasetgeneration/labels |
| MODEL-01-MIGRATE | 01 | Profile thay Gemini2.5 và kiểm tương thích | DONE — preparation only | Candidate/config/client fix/487 tests/Notebook15/contract/dry-run/metadata/count PASS; inference0; chờ chọn candidate +USDcap |
| MODEL-01-GUARDS | 01 | Run limits, telemetry, resume identity | DONE — local technical scope | 410 tests PASS; Notebook13 clean RunAll/visual PASS; local smoke có guard đạt; chưa chứng nhận paid client/migration |
| MODEL-01 | 01 | Smoke ba vai trò hiện hành | DONE setup scope; pilot PARTIAL | Local reuse/hashmatch +Groq20B/120B setupPASS;V1cloud30/tierđãthu,cònincomplete;khôngsuyfullaccuracy |
| PILOT-01 | 01/02 | Cùng30trainIDs cho ba tầng | DONE — pilot30 development only | Effective90outputs/90valid;local16/14,cloud counts theo checkpointV2;khôngfull2995benchmark |
| RESEARCH-01 | 01 | RouteLLM/FrugalGPT | DONE | [Related work note](../notes/related_work.md), nguồn sơ cấp và mapping sang project |
| EDA-01-STRUCTURE | 02 | EDA cấu trúc V2 offline | DONE — offline | 2.995 rows/2.932 groups, leakage0; Notebook01 7cells/8tables/3figures; 504tests/visual/hash/link PASS |
| METRIC-01 | 02 | Shared offline metrics | DONE — code/contract | Accuracy/cost/latency/PGR/APGR/CPT/bootstrap cócoverage vàtests;chưa có benchmarkmodel |
| LABEL-01-PREP | 02 | Strict label join/CLI/Notebook14 | DONE — offline | Dataset/model/confighash/regrade/missing guards;readiness0assigned/30unknown,không ghi labels |
| BASELINE-01-PREP | 02 | Chuẩn bị baseline/simulation offline | DONE — offline | B0–B3/twooracles; strict sharedjoin/537tests/Notebook16/visualQA PASS; synthetic only; actualresults0 |
| LABEL-01-GRADER-PREP | 02 | Audit bộ chấm offline | DONE — offline | strict-output-v2;93/93syntheticcases;649tests/Notebook17/visualQA PASS; không chứng nhận grader toàn dữ liệu |
| PILOT-01-LOCAL-OFFLINE | 02 | Thu/review6response local thật | DONE — scope6 | 6/6stop/noerror/retry0; selfreview3correct3incorrect; rawjoin4valid,2ungraded; Notebook18/652tests PASS |
| LABEL-01-GRADER-MANUAL | 02 | Kiểm final/grader trên pilot logs | DONE — V2effective90 | Assistantcontext-aware90acceptedverdicts;cloud findings theo report;khônghuman/independent |
| LABEL-01-MANUAL-OVERLAY | 02 | Tích hợp manual adjudication offline | DONE — scope6/view30 | Optional hash-bound shared join/CLI, source provenance và revocation guards; raw4/reviewed6 gradeable, labels0/unknown30;703tests/Notebook19 PASS |
| PILOT-01-LOCAL-COVERAGE-PREP | 02 | Chuẩn bị scope local còn lại | DONE — preparation only |24IDs disjoint/namespace riêng/native dry-run/caps/one-time launcher;731tests/Notebook20 PASS;generation0 |
| PILOT-01-LOCAL-COVERAGE-RUN | 02 | Thu24 local IDs còn lại | DONE — generation/log scope24 | Native24/24attempts/retry0/error0/allSTOP/pending0;input3759/out3587;newnot_reviewed24;Notebook21/hash/receipt PASS |
| LABEL-01-LOCAL24-REVIEW | 02 | Review24local mới | DONE — assistant self-review | 13correct11wrong,18findings/13IDs,goldmatches24;khônghuman/independent |
| LABEL-01-MULTISOURCE-OVERLAY | 02 | Hash-bound view từnhiềunguồnphysical | DONE — local30 | raw24→reviewed30gradeable,16correct14wrong;source6+24/ledger/hash/recordguards;775tests/Notebook23PASS |
| LABEL-01 | 02 | Nhãn thực/EDA/baseline | PARTIAL — pilot audit READY | Reviewed30assigned/0unknown,labels0:16/1:14;chưa productionlabels2995 hoặcval/testbaseline |
| PILOT-01-GROQ-CALIBRATION | 02 | Output-budget3case×2 | DONE — calibration only | Caps3072/6144;6completed/4correct2wrong;Pro1semanticgap;khôngmergeV1 |
| PILOT-01-GROQ-V2-PREP | 02 | Pin3+27 per tier/contract/native dry-run | DONE — offline | Overlap0/union30,fingerprintmatch;0API/rootchưatạo;harnessfailure/recoverycótrace |
| PILOT-01-GROQ-V2-RUN | 02 | Qualificationremaining27/tier | DONE — 54new, reuse6 | Cloud60/60completed;defaultcaps3072/6144/1RPM;source/hash/review/CLI/notebook/testsPASS |

## Ưu tiên tiếp và DATA follow-up riêng

1. **FULL-RESPONSE-BUDGET/PREP:** pilotV2 đã DONE; pin batch tiếp và cumulative quotas/deadline/reserve trước chạy dữ liệu lớn. Hiện effective30/2995 IDs; còn1978train+493val+494test chưa phủ3tiers với contractV2. Không chạy lại30đãđạt hoặc tự launch unbounded2995.
2. **LABEL-01/EDA/baseline:** pilot reviewed audit30READY nhưng label2/3 chưa xuất hiện; không train router nhiều lớp từ30câu này. Chỉ export productionlabels và benchmark khi đủ coverage/version/hash/review; missing/error vẫnunknown,khônglabel3. Các assumptions và billedunknown tách publicmodeledcost.
3. **DATA follow-up riêng:** giữ backlog8MATHIDs/1026/627/quarantine theo task cũ; không sửa gold từ model verdict. Val/test không dùng để chỉnh prompt/model/cap.
4. **Provider:** defaultGroq20B/120B với caps3072/6144/1RPM;Free quota hữu hạn và phải check lại trước launch. OpenRouterfreeopt-in ở experiment riêng; không silentfallback trong benchmark. GPTkeygiữnguyên/vendor403client_not_allowed;khôngláchpolicy.
5. **Git:** chỉlocal,khôngstage/commit/push/merge. Dùng evidence/report mới; không rerun generation/test khi chỉ đổi prose.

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
