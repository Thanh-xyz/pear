# Nhiệm vụ hiện hành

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

Cập nhật theo bằng chứng sau mỗi kết quả mới. **Checkpoint mới nhất:** [114145-154081-git-publish-merge](../2026-12-03/reports/114145-154081-git-publish-merge.md). [Progress](progress.md).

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
| MODEL-01-MIGRATE | 01 | Profile thay Gemini2.5 và kiểm tương thích | DONE — preparation only | Candidate/config/client fix/487 tests/Notebook15/contract/dry-run/metadata/count PASS; inference0; chờ chọn candidate +USDcap |
| MODEL-01-GUARDS | 01 | Run limits, telemetry, resume identity | DONE — local technical scope | 410 tests PASS; Notebook13 clean RunAll/visual PASS; local smoke có guard đạt; chưa chứng nhận paid client/migration |
| MODEL-01 | 01 | Smoke đúng ba tầng | PARTIAL — local PASS, Gemini BLOCKED | Local probe39 đúng,128in/77out,11,70s;1/3tầng. Candidate migration đã sẵn sàng; metadata/count PASS, chưa inference; chờ chốt candidate + USD cap |
| PILOT-01 | 01 | Cùng30trainIDs cho ba tầng | PARTIAL — local evidence6, fullgateBLOCKED | Local6/30raw trongnamespace riêng; flash/pro0/30, rawjoinlocal4/30,0assigned/30unknown; chưafull3-tierpilot |
| RESEARCH-01 | 01 | RouteLLM/FrugalGPT | DONE | [Related work note](notes/related_work.md), nguồn sơ cấp và mapping sang project |
| EDA-01-STRUCTURE | 02 | EDA cấu trúc V2 offline | DONE — offline | 2.995 rows/2.932 groups, leakage0; Notebook01 7cells/8tables/3figures; 504tests/visual/hash/link PASS |
| METRIC-01 | 02 | Shared offline metrics | DONE — code/contract | Accuracy/cost/latency/PGR/APGR/CPT/bootstrap cócoverage vàtests;chưa có benchmarkmodel |
| LABEL-01-PREP | 02 | Strict label join/CLI/Notebook14 | DONE — offline | Dataset/model/confighash/regrade/missing guards;readiness0assigned/30unknown,không ghi labels |
| BASELINE-01-PREP | 02 | Chuẩn bị baseline/simulation offline | DONE — offline | B0–B3/twooracles; strict sharedjoin/537tests/Notebook16/visualQA PASS; synthetic only; actualresults0 |
| LABEL-01-GRADER-PREP | 02 | Audit bộ chấm offline | DONE — offline | strict-output-v2;93/93syntheticcases;649tests/Notebook17/visualQA PASS; không chứng nhận grader toàn dữ liệu |
| PILOT-01-LOCAL-OFFLINE | 02 | Thu/review6response local thật | DONE — scope6 | 6/6stop/noerror/retry0; selfreview3correct3incorrect; rawjoin4valid,2ungraded; Notebook18/652tests PASS |
| LABEL-01-GRADER-MANUAL | 02 | Kiểm tay grader trên pilot logs | PARTIAL — localmicrobatch6/6 | Assistantself-review6local vớiID/hash/derivedanswers; khônghuman/independent; 2unknown đãreviewnhưngchưaoverlay; full30×3 chưađủ |
| LABEL-01-MANUAL-OVERLAY | 02 | Tích hợp manual adjudication offline | TODO | Optionalledger exactID/questionhash/responsetext+filehash/dataset/model/config/provenance; newview giữraw; kiểmmissing/duplicate/drift/revocation, khôngsilentoverride |
| LABEL-01 | 02 | Nhãn thực/EDA/baseline | BLOCKED — missing responses | Pilot30:thiếu30validresponses/tier;assigned0/unknown30;không suy label3 hoặc accuracy/cost |

## Ưu tiên tiếp và DATA follow-up riêng

**DATA-REGISTRY-V2 đã xong phạm vi local:**150506-226498-data-registry-v2,2.995câu,split2.008/493/494,registry1.439,0replacementpending. Không giao lại supersession/queue72/replacement review hoặc giữsplit cũ. [Release summary](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/release-summary.json) · [Notebook12](../../notebooks/12_data_registry_v2_release.ipynb).

1. **LABEL-01-MANUAL-OVERLAY — ưu tiên tiếp, chỉ offline:** tích hợp optionalmanualledger đã có từ6response thật, kiểm exactID/questionhash/response text vàfilehash/dataset/model/config/reviewer/disposition. Giữautomaticverdict/rawlog, xuấtview mới cóattribution/trace; khôngsilentoverride hoặc chấpnhậnledger sai scope/hash/duplicate/revoked. Sauoverlay, hai case đãreview có thểgradeable trongview mới nhưng thiếuGemini vẫn0fulltriples; khôngtựgánlabel3. Task mớiTODO, chưatriểnkhai sharedjoinđợt này.
2. **PILOT-01-LOCAL-OFFLINE đã thu vàreview6/6:** scope6prefixIDs, khôngrergeneration hoặcresetcap để sửaparse/bookkeeping. Native receiptpending6làinitialsnapshot, derivedpendingmicrobatch0; còn24localchưathu trongpilot30. Đã fixfuturependingreceipt và3mocktests. Trước lượt local khác phải đốisoát receipts/caps; không mởrunngầm hoặc tựnới cap đợt cũ.
3. **LABEL-01-GRADER-MANUAL PARTIAL:** assistantself-review6local đãpin ID/hash/derivations/modeltext/verdictions,3correct3incorrect. Khônghuman/independent hoặc toàn30×3tier. Thực hiện [checklist](grader-pilot-checklist.md) theo scope khi cólog mới; khôngsửa gold hoặc gọi unknown làmodelsai. Rawjoinhiệnlocal4valid/26missing-or-invalid, flash/promissing30mỗi tầng.
4. **MODEL-01/full PILOT-01 live — vẫnBLOCKED theo quyết định offline:** khôngAPItrảphí, khôngchạylại localprobe39. Nhánh6localevidence riêng khôngmởgate smoke3/3 chofullthree-tierpilot. Candidate/contract/rundry đãchuẩnbị,2USD chưađượcduyệt; khônghỏi lại trongscopeoffline. Chỉ mởpaidgeneration khiuserđổi quyếtđịnhvàchốtprofile/cap; kiểmgiá/model/receipts lúcđó.
5. **LABEL-01/EDA routing/baseline thực:** vẫn0assigned/30unknown, chưa cómetric so sánh đủ3tầng. Offlinecode/EDA/metric/label/baseline/graderprep đãxong, khônglặpsynthetic hoặcRunAll/fulltests chỉvìprose. DATAfollow-up giữriêng: humanreview đãxácnhận,8targetedMATHIDs/scope/hash bổsung khi có; MATH1026/627/quarantine chỉmởlại khi cóevidence mới. Không tự chọnIDs thay hoặc sửa gold. Chỉlocal, khôngstage/commit/push/merge.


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

Đã đọc lại report/notebook/templates. Giữ hash **201/201** tệp bảo vệ; source hashes khớp, dataset/manifest không đổi. **1.024 liên kết local / 0 broken**, `git diff --check` và whitespace file mới PASS. Notebook01 7cells/0errors/8tables/3figures; full504PASS/4,15s; visualQA PASS. Candidate response root chưa tạo, không model/API call mới, không stage/commit/push/merge. [Report](../2026-12-03/reports/090305-319356-eda-structure-offline.md). Chỉ làm offline; BASELINE-01-PREP TODO, routing EDA/baseline thực vẫn thiếu responses.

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

Giữ hash 207/207 tệp được bảo vệ; source/fixture/notebook output khớp, dataset/manifest/config/registry/notebook cũ không đổi. Kiểm 1.057 liên kết local/0broken và `git diff --check` PASS. Full537PASS/5,71s; Notebook16 7code/0errors/7tables/1syntheticfigure,visualQA PASS. Real30train assigned0/unknown30/results0; không model/API call/labels/response export, không stage/commit/push/merge. [Report](../2026-12-03/reports/092427-062762-baseline-offline-preparation.md). Tuần02 vẫnPARTIAL; chỉ code/offline preparation DONE.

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

CLI saugraderfix trênđúng30trainIDs:exit2INCOMPLETE/assigned0/unknown30/results0; khôngresponse hoặclabelwrite. Checklist kiểm tay pilot đãsoạn, mọicheckboxmanual vẫnchưađánh dấu, khôngnhậnreviewđãlàm. Evidence:`data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/real-pilot-readiness.json`, [checklist](grader-pilot-checklist.md). Notebook/fullsuite đang tiếp tục.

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

Giữ hash 211/211 tệp được bảo vệ; parse_number/_latex_to_plain/numbers_equal legacy và model fingerprint/selection/resume functions giữ AST. Chỉ ba codefiles có sẵn được sửa cục bộ, đã lưu bản trước. Kiểm 1.112 liên kết local/0broken, `git diff --check`/whitespace PASS. Fixture93/93, full649PASS/5,91s; Notebook17 7code/0errors/8tables/1hình/guard/visualQA PASS. Real30train assigned0/unknown30/results0, manualgraderreview chưa làm; không model/API/labels/response export, không stage/commit/push/merge. [Report](../2026-12-03/reports/095045-696061-grader-offline-audit.md). Tuần02 vẫnPARTIAL.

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

Giữhash 220/220 tệp immutable; raw6response/receipt/questions-firstderivations giữhash, modeldigest/config/dataset/gold/grader khôngđổi. Mộtcodefile sửa pendingbookkeeping cósnapshottrước và3mocktests; checklisttracking đổiPREPARED→PARTIAL6local cóbefore/afterhashriêng. Kiểm 1.157 liênkếtlocal/0broken,diff/whitespacePASS. Full652PASS/5,98s;Notebook18 clean7code/0errors/10tables/1PNG/2,125s vàvisual/guardPASS.6actualmodelrequests/retry0/paid0, assistantreview3correct3incorrect; rawjoin4gradeable/30,labels0assigned/30unknown. Khôngrerunmodel, khôngstage/commit/push/merge. [Report](../2026-12-03/reports/110517-348223-local-offline-microbatch.md).

### GIT-02 — precommit checks PASS

AccountThanh-xyz ADMIN/dryrunPASS;133intendedfiles/sourceconfigreviewnotebooks/reports,0secretfindings/0forbiddenpaths. Code60files hash khớp652PASS, khôngtest/modelrerun. 1170locallinks/0broken,diffcheckPASS. Explicitgitaddđãchạy; đangfinalindexscan/commit,pushmergechưa xácnhận. Evidence:`data/processed/audits/2026-12-03/114145-154081-git-publish-merge/publish-candidates.json`. Data/.env/venv giữignore.
