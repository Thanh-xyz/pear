# Hoàn tất các task DATA còn mở

**Đối soát hiện hành 07/12/2026:** V2 kỹ thuật đã đóng. `math-intermediate_algebra-1026` và `math-precalculus-627` thực tế thuộc `excluded.jsonl`, vắng dataset/quarantine; release handling DONE, source ambiguity chưa có evidence mới. Scope8MATHIDs còn thiếu, hồ sơ human review scope/ID/hash chưa pin; không yêu cầu rà lại toàn bộ và không lặp queue/replacement đã đóng. Các checkpoint modelpilot0/VNremaining phía dưới là lịch sử đã bị các bàn giao sau supersede. [Đối soát](../../2026-12-07/reports/084327-005290-data-open-items-reconciliation.md).

<!-- CURRENT-ADJUDICATION-BEGIN -->
**MODEL-01-GUARDS DONE phạm vi local — `160510-610925-model-run-guards`:** giới hạn request/retry/output-token/USD reservation và admission deadline, latency end-to-end, SDK retry=1 attempt, resume pin model/prompt/config đã triển khai. **410 tests PASS/3,36s**. **MODEL-01 PARTIAL:** smoke local PASS với đáp án39,128input/77output tokens,11,70s,1attempt; mới1/3tầng. Gemini paid smoke/pilot **BLOCKED chờ model thật + ngân sách USD**: Google đổi đích alias từ2026-12-01; không tự thay config. Pilot dataset0,labels0. [Notebook13](../../../notebooks/13_model_preflight_and_smoke.ipynb) clean-process IPython RunAll4code/0errors/0,927s,visualQA PASS;RunAll không gọi model. [Report](../../2026-12-02/reports/160510-610925-model-run-guards.md) · [Kế hoạch](model-pilot.md).

**DATA V2 giữ nguyên:** `150506-226498-data-registry-v2`,2.995câu,MATH900/VG1000/VM900/VNH195;split2008/493/494. Humanreview được người dùng xác nhận;không tự gán coverage hoặc sửa metadata dữ liệu. Các ca quarantine thiếu evidence giữ riêng.
<!-- CURRENT-ADJUDICATION-END -->

DATA-02/03/04/05-FOLLOWUP và DATA-COMPLETION,tuần1. Đây làview sống;V1 làbaseline bất biến,V2 làrelease local hiện hành.

**V2 150506-226498-data-registry-v2:**2.995câu,MATH900(225mỗi level),VG1000/VM900/VNH195;split2008/493/494. Dataset SHA 4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128;manifest SHA f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359. NativeverifyPASS;0replacementpending;group leakage0.

| Hạng mục | Trạng thái | Bằng chứng/phần còn |
|---|---|---|
| Review/adjudicationV1/queue18/72 | DONE phạm vi cũ |Không lặp review;coverage không phải chứng nhận chất lượng |
| Compose171 /supersession | DONE |5priorreview superseded;1priorfix giữ với reviewtrace mới |
| Replacement review | DONE phạm vi local |106decision mới;101IDvào selected đều hash-bound;0pending |
| Registry /regroup /dedup /splitV2 | DONE |1.439uniqueIDs;101vào/102ra;497commonsplitchanges;leakage0 |
| MATH quota/self-review | DONE |900selected,225/level;không phải human/independent certification |
| Notebook12 /nativeverify /tests /visual | DONE |CleanIPythonKernel5/5cells,0errors;379testsPASS;visualQA PASS |
|8targetedMATH | BLOCKED_MISSING_IDS |8requested/0identified/0reviewed; không tự chọn thay |
| DATA-03/MATH1026/627 | Release handling DONE; source ambiguity UNRESOLVED |V2 excluded, không thuộc selected/quarantine; chỉ mở lại khi có evidence mới |
| DATA-COMPLETION tổng thể | PARTIAL — hồ sơ/case mở |Kỹ thuật V2 đã đóng;human review được người dùng xác nhận;scope chưa pin,8MATHID vàunresolved cases giữriêng.Không yêu cầu review lại toàn bộ |

[Final report](../../2026-12-02/reports/151441-900989-data-registry-v2-handoff.md) · [Build](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/release-summary.json) · [Notebook12](../../../notebooks/12_data_registry_v2_release.ipynb) · [Tests](../../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/tests-full.json) · [Next work](../next-steps.md).

Tuần1 vẫnPARTIAL;tuần2 chưa inference/labels. Không API/Ollama/pilot/labels/commit/push/merge;usage/costnull.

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
