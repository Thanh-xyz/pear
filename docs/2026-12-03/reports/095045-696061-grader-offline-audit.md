# LABEL-01-GRADER-PREP — audit và sửa bộ chấm offline

- Ngày **03/12/2026**, Asia/Ho_Chi_Minh; run `095045-696061-grader-offline-audit`, tạo bằng `src.reporting.new_report_run("grader-offline-audit")`.
- **DONE phạm vi code/fixture/offline; tuần02 vẫn PARTIAL.** Chỉ offline theo quyết định người dùng, không delegate hoặc gọi model/API.
- [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Plan](../../templates/plans/grader-audit.md).

## Phạm vi và công việc thực chạy

Đã đọc AGENTS/WORKFLOW/docs index, dashboard/progress/next-steps, tuần02 và report baseline cuối; kiểm Git trước sửa. Tiếp tục đúng LABEL-01-GRADER-PREP. Lưu code/hash trước sửa và kết quả cũ theo case ID/hash; giữ workspace dirty trên branch `data/math-gold-batch02`.

Sửa cục bộ [answer_extract.py](../../../src/answer_extract.py), [run_models.py](../../../scripts/run_models.py), [check_setup.py](../../../scripts/check_setup.py). Tạo [audit shared](../../../src/grader_audit.py), [CLI](../../../scripts/audit_grader.py), [fixture93ca](../../../tests/fixtures/grader_cases.jsonl), [tests](../../../tests/test_grader_audit.py), [Notebook17](../../../notebooks/17_grader_offline_audit.ipynb), plan và [checklist kiểm tay](../../templates/checklists/grader-pilot-checklist.md).

Không sửa question/gold/registry/split/source snapshot hoặc raw response logs. Mọi text/gold dùng để test là synthetic do assistant soạn bằng tính tay/quy tắc; không nhận đã human/independent review.

## Lỗi tái hiện và hợp đồng strict-output-v2

Đã lưu 7 probes ban đầu: parser cũ lấy1 từ1e3, lấy2 từ2+2, nhận A trong“A hoặc B”, dùng lại boxed7 khi final trống, bỏ dấu Unicode minus, sai precedence trong1/frac(1,2), và coi symbolic equivalence chưa kiểm là sai. Audit bổ sung tái hiện tolerance làm1234568 được nhận bằng1234567 và normalize lhs“1=5”thành5.

[Initial probes](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/initial-probes.json) · [Code trước sửa](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/answer_extract-before.py) · [Before fixture results](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/before-fixture-results.json).

`grade` mới trả **(None,None)** khi chưa chấm được, không phải False. `grade_detailed` giữ candidate/reason/method/version. Numeric đọc toàn literal/phân số, exact Fraction, hỗ trợ scientific notation và Unicode minus, không lấy tiền tố/tolerance ngầm. Single separator ba chữ số có thể decimal hoặc thousands nên giữ unknown; unsupported unit/format không đoán. Canonical pred numeric có thể đổi từ decimal sang phân số.

MCQ chỉ nhận lựa chọn rõ ràng; dòng final cuối trống/boxed bị cắt hoặc nhiều phương án không được fallback đáp án cũ. Expr sửa fraction grouping và chỉ gỡ lhs biến hợp lệ; strict grade dùng exact rational hoặc normalized literal, không gọi optional symbolic backend chưa pin. Symbolic rearrangement/tuple equivalence/unit context chưa đủ căn cứ giữ unknown. Helper `exprs_equal` legacy vẫn có hợp đồng riêng; không dùng nó để ngầm chứng nhận strict grading.

**Parser nguồn legacy giữ nguyên AST:** parse_number/_latex_to_plain/numbers_equal. Không diễn giải lại gold release theo policy output mới. [Invariance evidence](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/legacy-source-parser-invariance.json).

Runner ghi grader version, count ungraded riêng và console accuracy có denominator graded; không tính unknown là sai. COMPLETED nói về request execution, không chứng nhận mọi đáp án đã chấm được. Shared label join tiếp tục chặn ungraded hoặc logged-grade mismatch; baseline block incomplete scope. Không tự đổi nhãn từ log cũ hoặc re-infer để sửa parser.

## Kết quả trên fixture tổng hợp

| Loại | Ca synthetic | Grader cũ lệch verdict so với kỳ vọng mới | Grader mới lệch verdict |
|---|---:|---:|---:|
| number |39|29|0|
| MCQ |24|15|0|
| expr |30|20|0|
| Tổng |93|64|0|

**93/93 contracts PASS**, finding records0/affected case IDs0. Kỳ vọng gồm **31 correct / 11 incorrect / 51 unknown**. 51unknown là chủ ý kiểm fail-closed, không phải tỷ lệ lỗi model thật. 64prior verdict deviations gồm37accepts trái kỳ vọng đúng/sai/unknown mới,7false rejects và20unknown bị ghiFalse; không phải64lỗi dataset/model. Có58prediction-format deviations riêng, có thể trùng với verdict changes. Một phần khác biệt là policy exact/unknown rõ hơn, không gộp mọi khác biệt thành lỗi toán học cũ.

Fixture SHA `71f2f05b45a4b959fbcc87cce125ea7660a17a0fd9b609067997f7396213db8f`; grader SHA `79a807537226a0747ed7d11e213b58527da5b7e64980016ba2307cb4dc08954d`. [Summary](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/audit/summary.json) · [Details](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/audit/details.jsonl) · [CLI execution](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/audit-cli-execution.json).

## Tests, notebook và visual QA

- First fixture check93PASS. Targeted gồm grader cũ/mới, label/baseline/runner guards: **258PASS/2,57s**. Sau đó thêm2case thiếu verdict key phải fail closed; giữ initial receipts/source hashes.
- Full suite cuối **649PASS/5,91s**, thêm112tests so với537 ở đợt trước, không warning. [Targeted](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/tests-targeted.json) · [Full](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/tests-full.json).
- Notebook17 external clean ipykernel/nbclient cuối: **7code cells/0errors/8HTMLtables/1embeddedPNG/2.102s**; runtime socket probe PASS. Initial2,267sPASS được giữ; sau input-validation hardening đã recompute bằng source hashes mới và đối chiếu cùng audit artifacts. Không ghi đè snapshot lịch sử. [Final execution](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/notebook-execution.json) · [Initial](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/notebook-execution-initial.json).
- Đã xem PNG gốc: title synthetic, prior/current counts, zero axis, legend và footer đọc được, không clipping/overlap; embedded PNG khớp byte-hash. Đã đọc output8bảng. Không gọi đây là screenshot toàn giao diện Jupyter. [VisualQA](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/visual-qa.json).
- Kernel có cảnh báo localTCP không encryption nhưng execution không lỗi; socket guard đã runtime-verify, không phải network namespace sandbox.

## Readiness thật và giới hạn

CLI check-only sau grader fix dùng đúng **30trainIDs đãpin**: exit2=INCOMPLETE, assigned0/unknown30, missing30/tier, baseline results0. Không có model/API call, export labels/responses hoặc benchmark val/test thật. [Readiness](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/real-pilot-readiness.json) · [Receipt](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/readiness-cli-execution.json).

V2 vẫn2.995rows/2.932groups, split2008/493/494. Dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Actual labels0, pilot0/90, accuracy/cost/latency model unknown; smoke1/3 là mốc local cũ.

Checklist mới **PREPARED ONLY**, chưa làm kiểm tay trên pilot. Semantic quality toàn dataset, general symbolic equivalence, locale/unit/rounding theo ngữ cảnh chưa được chứng nhận. Policy mới bảo thủ hơn có thể tăng ungraded; phải review có ID/hash/căn cứ trước khi gán nhãn. Không biến tests PASS thành model/grader production certification.

## Tracking, file và Git

Đã cập nhật templates ngay sau initial probes, scope extension cho runner, fixture/targeted, auditCLI, realreadiness/checklist, notebook, fullsuite vàvisual. Week01 không đổi; tuần02 vẫnPARTIAL, manualgraderreview BLOCKED thiếu responses. EDA/baseline preparation trước không làm lại; notebook/report cũ giữ nguyên.

Ba file code có sẵn sửa cục bộ và đã lưu bản trước; phần dirty trước được bảo toàn. File mới là audit module/CLI/tests/fixture/notebook/plan/checklist/report. Cập nhật root README, docs index, dashboard/progress/taskboard/week02 và daily report index. Chỉ mục ngày không chứa plan/progress/backlog.

Bàn giao theo [handoff-checks.json](../../../data/processed/audits/2026-12-03/095045-696061-grader-offline-audit/handoff-checks.json); chỉ kết luận theo artifact cuối. Không stage/commit/push/merge. Công việc tiếp theo chỉ ở next-steps chung.

**Bàn giao PASS:** giữ hash211/211tệp được bảo vệ; source hashes khớp. Legacy source-parser và model fingerprint/selection/resume functions (6functions) giữ nguyên AST. 1.112 liên kết local/0broken, diff/whitespace PASS. Đã đọc lại notebook outputs/report/templates, số liệu khớp. Không stage/commit/push/merge.
