# Tuần 2 (30/11 – 06/12): Chạy 3 tầng → Tạo nhãn → Baseline

**GIT-04 IN_PROGRESS:** publication train40/tracking trước task guard theo yêu cầu mới; checklist model/dữ liệu giữ nguyên. [Report](../../2026-12-06/reports/101509-795851-git-train40-publish-merge.md).

<!-- STATUS-CHECK-BEGIN -->
**Đối soát 06/12/2026 — tuần02 vẫn PARTIAL:** pilot30 + batch40 = 70 train IDs có đủ ba tầng; audit 70 assigned / 0 unknown, chưa production labels. Còn 1.938 train / 493 val / 494 test. Đã sửa dòng task hiện hành từ RUN sang `FULL-RESPONSE-AUX-GUARD/PREP`; task guard vẫn TODO, budget train40 giữ FAIL1 HTTP. Kiểm read-only 373 SHA256/365 file không lệch; không inference, pytest hay notebook Run All mới. [Report](../../2026-12-06/reports/100516-850331-progress-next-task-check.md) · [Verification](../../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json).
<!-- STATUS-CHECK-END -->

<!-- TRAIN40-HANDOFF-BEGIN -->
## Checkpoint train40 hiện hành

Collection/review/audit DONE40IDs/39groups,seed42:local19correct/21incorrect,flash39/1,pro40/0;unknown0.120completed/error0/retry0/pending0. Union70trainIDs READY,nhãn0:35/1:34/2:1;non-monotonic localđúng/Prosai2/70,không phải heldoutmetric.

Native120generations/200HTTP đúng cap;auxiliary4/cap3 **FAIL1**,total204/cap203 doOllamaCLI HEAD+GET. Không đánh dấu ngân sách tổng PASS. RAMmin8852.8MiB/0stop;Notebook27 clean7code/0error/8tables/2PNG/visualPASS,346protectedhasheskhớp;795testsPREPđược tái dùng vìcodekhôngđổi. Full2.995/productionlabels/heldoutbaseline vẫnTODO.

[Report](../../2026-12-05/reports/150838-633639-full-response-train40.md) · [Notebook27](../../../notebooks/27_full_response_train40.ipynb) · [Verification](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json). Ưu tiên kế tiếp: `FULL-RESPONSE-AUX-GUARD/PREP`.
<!-- TRAIN40-HANDOFF-END -->

**GIT-03 DONE:** PR [#5](https://github.com/Thanh-xyz/pear/pull/5) đã merge bằng Thanh-xyz vào `main` (`afc3412`) trước PREP. **FULL-RESPONSE-BUDGET/PREP DONE offline:** batch40 train IDs/39 nhóm,10 câu mỗi nguồn; native dry-run3/3, synthetic budget probes3/3, full795tests và Notebook26 PASS. Generation/API0; execution vẫn cần live gates. [Report](../../2026-12-05/reports/144727-716013-full-response-budget-prep.md).

**Trạng thái hiện hành tuần02:** pilot30 + batch40 đã collection/review/audit, union70 train IDs READY; full response coverage, production labels, routing EDA và baseline val/test còn TODO. Task tiếp là `FULL-RESPONSE-AUX-GUARD/PREP` (offline), sau đó `FULL-RESPONSE-BUDGET/NEXT` theo [next-steps](../next-steps.md). Không restart packet train40 đã đóng.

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
- [ ] `FULL-RESPONSE-AUX-GUARD/PREP`:nativecapsPASS nhưngauxiliary4/cap3FAIL1;đưaHEAD/metadata/CLI qua dispatchguard trước batch mới.

## Ngày 2 (T3 01/12): Bộ metric

- [x] Viết `src/metrics.py` (code đã kiểm;không phải metricbenchmark thực):
  - `accuracy`, `total_cost`, `latency_p50/p95`
  - `pgr(acc_router, acc_weak, acc_strong) = (acc_router - acc_weak) / (acc_strong - acc_weak)`; gap không dương thì undefined theo convention project. Không clip giá trị âm/>1.
  - `apgr(curve, acc_weak, acc_strong)`: diện tích PGR theo strong-model call share [0,1], cần cả curve; ghi rõ grid/interpolation. Đối chiếu paper trong [related_work.md](../notes/related_work.md).
  - `cpt(curve, target_pgr, acc_weak, acc_strong)`: share nhỏ nhất trong các điểm đã quan sát đạt target fraction0.5/0.8; không nội suy, không đạt thì trảNone. CPT(80%) không phải accuracy80%; USD vàlatency tính riêng.
  - `bootstrap_ci(values, n=1000)`
- [x] Unit tests metric bằng ví dụ tính tay,coverage/missing/invalidcurve/seed;fullsuite469PASS.

## Ngày 3 (T4 02/12): Tạo nhãn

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
- [ ] Accuracy, chi phí và latency trung bình của từng tầng theo từng nguồn (bảng + bar chart).
- [ ] Phân bố nhãn 0/1/2/3 theo nguồn (stacked bar). Kỳ vọng: ViMathQA chủ yếu nhãn 0, MATH L5 chủ yếu nhãn 2–3.
- [ ] Quan hệ độ dài câu hỏi với nhãn; quan hệ MATH level với nhãn.
- [ ] Phân bố số output token theo tầng (Pro có thinking nên tốn hơn nhiều?).
- [ ] Xem tay 10 câu mỗi nhãn để hiểu cảm tính "câu khó" trông như thế nào. Ý tưởng feature cho R1.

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
