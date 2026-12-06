# LABEL-01-GRADER-FOLLOWUP — DONE phạm vi offline

Run `125942-833368-train40-grader-followup` · Tuần02 · 06/12/2026, Asia/Ho_Chi_Minh.

**Đã triage đủ 12 grading-gap records / 11 train IDs: sửa tự động 5, giữ 7 unsupported dưới trạng thái review_required.** Kết quả này không hoàn tất LABEL-01 hoặc toàn bộ grader ký hiệu.

[Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Plan](../../templates/plans/train40-grader-followup.md) · [Notebook30](../../../notebooks/30_train40_grader_followup.ipynb).

## Phạm vi và bảo toàn

Dataset V2 `150506-226498-data-registry-v2`: 2.995 dòng / 2.932 nhóm, train/val/test 2.008/493/494. Dataset SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA256 `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.

Fixture12records pin raw file/record/text, manual ledger/record và finding hashes; SHA256 `26e6861bbf9cd7982f066940ac2a1b3b71eba0db27bfae2f590ba61703c69613`. Local10 + Flash2; 11uniqueIDs, không cộng findings thành số câu. Chỉ dùng train để sửa grader. Không sửa dataset/gold/split/raw/olddecisionledger hoặc outputs notebook cũ; 2.587 protected files đã đối chiếu giữ hash.

Ba subagent làm thật theo yêu cầu: `grader_fix` sửa parser/tests/fixture rồi nhận task Notebook30, `math_gap_review` kiểm toán học chỉ đọc, `grader_qa` kiểm code/provenance/pins chỉ đọc. Coordinator giữ CLI/audit, thực thi fullsuite/kernel, visual QA, report và tracking. Không delegate tầng con.

## Parser và các trường hợp còn review

`strict-output-v3` nhận response MCQ toàn bộ chỉ có một lựa chọn rõ ràng; so tuple hữu tỉ đúng thứ tự, dùng Fraction chính xác. Thêm48 parser regression cases, targeted99PASS. Không lấy số trung gian, không tự dùng symbolic backend hoặc nới tolerance.

| Nhóm trong12gaprecords | Số records | Kết quả |
|---|---:|---|
| Bare MCQ rõ ràng: local3029, local919, FlashVNH2019_19 |3|Tự động correct, khớp review |
| Ordered rational tuples: localMATH594 và96 |2|Tự động incorrect, khớp review |
| Compound assignments / symbolic line / currency / angle context / contradictory multibox |7|Giữ automatic unknown, có ID/hash/reason và semantic review gốc |

Math subagent hỗ trợ semantic4correct/8incorrect trong12records, không sửa gold hoặc loại mẫu. Đây là review của assistant đã thấy gold, không human/blind review hoặc chứng nhận mọi bước reasoning. Flash `math-precalculus-116`:44.99 =45−1/100, sai chính xác; generic grader giữ unknown khi thiếu ngữ cảnh đơn vị. Không chấp nhận44.99=45. Local `math-intermediate_algebra-612` có nhiều box và qualifier mâu thuẫn; không lấy lastbox làm toàn đáp án.

## Audit và migration có provenance

Audit mới đọc210responses/70trainIDs từ9physicalsources, tạo9derivedreviewledgers, đổi5automatic snapshots; manual verdict/evidence và original source decision hashes giữ nguyên. Derived snapshots ghi grader version/hash cùng originalledger/recordhash; đường dẫn source decision được resolve về gốc. Không có semantic review mới trong bước migration. Validator cũ tiếp tục failclosed khi currentgrader khác historicalsnapshot; không sửa hoặc bỏ kiểm drift.

| View | Assigned | Unknown | Audit label counts |
|---|---:|---:|---|
| Historical raw train40 trước sửa |29|11|0:15 /1:14 |
| Current derived reviewed train40 |40|0|0:19 /1:20 /2:1 |
| Current derived reviewed union70 |70|0|0:35 /1:34 /2:1 |

Current automatic regrade train40: local18correct/16incorrect/6unknown; Flash39/0/1; Pro40/0/0. Các số này là regrade view, khác historical logged view và reviewed join. Shared raw join vẫn chặn logged mismatch, không tự tăng coverage bằng cách ghi đè pred/correct. 7unknown gap records thuộc6uniqueIDs, vì local và Flash cùng cóMATH116. Tất cả34findingrecords/25IDs của review train40 cũ vẫn là hồ sơ lịch sử; đợt này chỉ nhắm12gradinggaps.

Final derived manifest SHA256 `fdd362bc2c4209bff3b419762a5cae58d2fdb3f01254e943579fcca27a354189`. Final nativeCLI70 và Notebook30 shared join đều dùng manifest này. QA đối chiếu210/210derived-vs-originalrecords,9/9ledgerhashes,0unexpectedmanual/sourcechanges. CLI audit PASS chỉ có nghĩa fixture contract + membership binding; shared label readiness được kiểm riêng bằng CLI check-only.

## Packet và điều kiện tiếp theo

Packet-v2 train32 có SHA256 `bc3db4f4796bbdd9c6d3400901d199d99f78d73f7c25a48780660c96b1d1d591`, giữ nguyên bytes và được ghi **SUPERSEDED_DO_NOT_LAUNCH**. QA tìm thấy thiếu grader/evaluationpins; guard mới bind grader version và4modules answer_extract/labeling/manual_adjudication/multisource_labels, từ chối packet thiếu hoặc stale pins. Generationfingerprint/modelconfig không đổi; không cần regenerate responses.

Task tiếp **FULL-RESPONSE-BUDGET/NEXT-REFRESH offline** dùng derivedmanifest và evaluationpins mới, rồi mới xét live metadata/quota/admission/claims/deadline/RAM. Coverage vẫn70train; còn1.938train/493val/494test. Không productionlabels, heldoutmetrics hoặc routertraining mới. Không reset receipts/budget; train40 vẫn204/cap203HTTP FAIL1. Generation/API0; billing/quota hiện tại unknown/null.

## Kiểm chứng đã thực chạy

| Kiểm tra | Kết quả |
|---|---|
| Full suite sau mọi code/test changes và điều hướng report |**936PASS /0FAIL /6,79s**, tăng64 so872 |
| Fixture contract + actual response membership |12/12PASS,5supported/7review_required |
| Audit CLI final |exit0;210records/70IDs/9derivedledgers |
| Native shared current joins |train40exit0 READY40/0; finalmanifest70exit0 READY70/0 |
| Notebook30 cleanRunAll |**6code /0errors /9HTMLtables /1embeddedPNG /3,091s**, .venv kernel; network/modelguards và CLI/sharedparityPASS |
| Visual QA |Đã xem3ảnh render9bảng và1chart thật từsavedoutputs; readable, khôngclipping/overlap, chartbắtđầu0 |
| RAM notebook |MemAvailable trước/sau16.717,95/16.628,40MiB; chỉ2quan sát, khôngcontinuousmonitoring; kernelshutdown |
| Bảo toàn |2.587data/notebookfiles giữhash; tested code/config/test hashes và link/diff/readback ởverification |

Các failure/recovery giữ trace: targeted đầu261PASS/3FAIL do một expectationtuplev2; tạo fixturev3riêng, giữ fixturev2nguyên. Train40CLI lần đầu thiếu selectionpath; recovery bằng scope40pin mới, exit0. Hai lượt fullsuite giữa đợt lần lượt vấp linkreportchưa tạo và3trackingviewschưa trỏreportmới; sửa điều hướng rồi fullsuitecuối936PASS. Sau QA bổ sung membershipclosure, strictbool/null và mixednullableJSONroundtrip regression; tránh count sai khi pandascoercebool thànhfloat. RunAllđầu có9bảng nhưngAggdisplay khôngembedchart; xuấtPNG rõ ràng rồi RunAlllại đạt. Không rerun model trong recovery.

## File và artifact bàn giao

Code chính: `src/answer_extract.py`, `src/grader_followup.py`, `src/grader_audit.py`, `src/response_budget_next.py`, `scripts/audit_grader_followup.py`; tests/fixtures tương ứng và Notebook30. Tracking/plan/checklist tuần/index đã cập nhật; bảo toàn mọi thay đổi có sẵn trước phiên.

- [Fullsuite](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/tests-full-handoff.json) · [Fixture](../../../tests/fixtures/train40_grader_followup.jsonl) · [Syntheticv3fixture](../../../tests/fixtures/grader_cases_v3.jsonl)
- [Finalaudit](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/audit-v2/summary.json) · [210regrade records](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/audit-v2/regrade-details.jsonl) · [12gapdetails](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/audit-v2/gap-details.jsonl)
- [Final70CLI](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/reviewed70-final-cli.json) · [40CLI recovery](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/reviewed40-cli-recovery.json) · [Derivedmanifest](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/audit-v2/derived/response-sources.json)
- [Packetprotocol](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/packet-protocol-audit.json) · [AgentQA](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/agent-qa-review.json) · [Mathreview](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/agent-math-review.json)
- [Notebookexecution](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/notebook-execution.json) · [VisualQA](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/visual-qa.json) · [Verification](../../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/verification.json)

Gitmain`d10e350`, giữ thay đổi có sẵn; **chỉ local, không stage/commit/push/merge**. Task grader follow-up DONE theo phạm vi triage/sửa hỗ trợ; tuần02 và LABEL-01 vẫnPARTIAL. Bảy unsupportedcases đã có disposition rõ, không tuyên bố tự động chấm hết.

Kiểm cuối:2.587protectedfiles/0drift,82testedcode/config/testfiles/0drift;173Markdown+33notebooks/0missinglinks;365filespatternscan/0credentialpattern. Không đọc.env/auth/header đểscan. gitdiffcheckPASS,HEADd10e350,indextrống.Đãđọc lạireport/tracking/plan/week/index;verificationPASS.
