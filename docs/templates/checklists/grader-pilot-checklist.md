# Checklist kiểm tay grader khi có pilot

**Checkpoint grader v3:** triage12/12train40gaprecords,5automatic/7explicitreview; current derived reviewed70READY/0unknown, originalledger/raw giữ nguyên. Đây là assistantreview, không human hoặc coverage toàn dataset. [Notebook30](../../../notebooks/30_train40_grader_followup.ipynb) · [Report](../../2026-12-06/reports/125942-833368-train40-grader-followup.md).

**V2 hiện hành:** effective90/90 valid verdicts sau assistant context-aware self-review;cloud60completed/0unknown,reviewedjoin30READY. Khônghuman/independent;full2995vẫnTODO. [Notebook25](../../../notebooks/25_groq_v2_qualification.ipynb).

**Mốc V1 trước qualification05/12: review tất cả90 raw pilot records đã thực hiện;80 accepted final verdicts/10 incomplete unknown.** Local30đượcselfreview16correct14wrong;Flash22correct1wrong7unknown;Pro27correct0wrong3unknown. CalibrationV2sixseparate:4correct2wrong,1Proparsergapmanual. Khônghuman/independent/blindreview. [Notebook24](../../../notebooks/24_groq_pilot_and_output_budget.ipynb) · [PlanGroq](../plans/groq-pilot.md).

Các checkbox dưới đây giữ phạm vi micro6 lịch sử; không tự tích các dạng locale/symbolic chưa có evidence mới. Full valid30×3/productionlabels vẫn chưa đạt. Dùng checkpoints mới ở progress/taskboard để tiếp công việc, không đọc scope6 dưới đây thành coverage hiện hành.

## Chuẩn bị và provenance

- [x] Pin dataset/version/manifest, danh sách30trainIDs, model/config/prompt và hash response text. Không dùng val/test thật để chỉnh prompt/grader.
- [x] Ghi grader version và source SHA đang dùng. Giữ nguyên raw logs, logged pred/correct và mọi reviewer attribution; regrade vào artifact mới để so sánh, không sửa đè.
- [x] Lập bảng theo answer_type/source và parse status; báo scope rows, valid responses, missing/error/truncated/unsupported riêng. Chưa có log thì các số chất lượng là unknown.

## Kiểm tay theo ID và hash

- [x] Xem đủ numeric/MCQ/expr có trong pilot và **tất cả** ambiguous/unsupported/no-pred/grading-mismatch trong scope; ghi rõ coverage, không giả pilot có mọi loại format.
- [x] Mỗi ca có ID, question_content_sha256, response text SHA, gold chuỗi, parsed candidate/pred, verdict trước/sau, cách tính độc lập bằng tay, kết luận accepted_correct/accepted_incorrect/needs_review và người thực kiểm. Không gọi assistant self-review là human/independent review.
- [ ] Numeric: kiểm dấu Unicode, scientific notation, phân số/zero denominator, độ chính xác và decimal/thousands locale. Strict-output-v2 dùng exact rational, không tự đặt tolerance hoặc đoán locale/unit. Nếu câu yêu cầu làm tròn thì phải ghi policy có căn cứ trước khi chấm.
- [ ] MCQ: kiểm một lựa chọn rõ ràng, phương án phủ định/alternatives, dòng final trống, boxed bị cắt hoặc nhiều đáp án. Không lấy A đầu tiên trong một đoạn mơ hồ.
- [ ] Expr: phân biệt literal normalization, exact rational, symbolic rearrangement, tuple/set thứ tự và unit context. Verifier ký hiệu tổng quát chưa pin; unsupported giữ unknown và đưa review, không coi model sai.
- [ ] Nếu nghi gold/question sai, tạo finding có ID/hash/before-after/evidence theo DATA workflow. Không sửa gold để khớp model hoặc sửa registry từ kết quả grader đơn thuần.

## Trước khi tạo nhãn hoặc baseline

- [ ] Đủ ba response hợp lệ và verdict có căn cứ trong scope mới gán label0/1/2; label3 chỉ khi cảba **đã xác minh sai**. Missing/error/ungraded luônunknown.
- [ ] Grader mới khác logged pred/correct phải adjudicate/regrade có trace; shared join hiện block mismatch, không âm thầm relabel. Canonical numeric prediction đổi định dạng cũng phải có trace dù verdict không đổi.
- [x] Giữ denominator graded riêng khi báo accuracy; cost/latency chưa biết không thành0. Runner COMPLETED nói về request execution, không chứng nhận tất cả câu đã chấm được.
- [ ] Xuất artifact/version mới, cập nhật templates/weekly/report ngay, kiểm hash/link/diff và đọc lại; không stage/commit/push/merge nếu chưa được yêu cầu.

Xem [plan grader](../plans/grader-audit.md), [progress](../progress.md), [next-steps](../next-steps.md). Các checkbox[x] chỉ xác nhận scope6local assistant self-review. Những mục khác và toàn bộ scope30×3tầng chưa hoàn tất; không nhận đây là human/independent review.

## Scope đã thực hiện — 110517-348223-local-offline-microbatch

6localresponses/6attempts/0retry, allstop/noerror; assistantself-review3correct/3incorrect, auto2correct/2incorrect/2unknown. Hai unknown là MATH252 (model trảThứSáu thayvìChủnhật) vàViGSM889 (kếtquả15đúngnhưngfinalquotedinstruction). Raw logs/gold không sửa; default raw vẫn4/30 gradeable. Optional overlay đã được shared join kiểm trong đợt manual-adjudication: reviewed local6/30, fullscope0assigned/30unknown.

[Manualledger](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/manual-grader-review.jsonl) · [Questions-firstderivations](../../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/questions-first-solutions.jsonl) · [Report](../../2026-12-03/reports/110517-348223-local-offline-microbatch.md). Các dạngUnicode/scientific/locale/rounding vàsymbolic chung khôngđều xuất hiện trongmicrobatch; khôngtíchhoànthànhngầm từsyntheticcases. Không phát sinh yêu cầu sửa gold trong6ca này.

## Checkpoint overlay 120233-491341-manual-adjudication-overlay

Optional shared join/CLI đã kiểm source review file/record + response file/text/record + dataset/model/config/scope. Ledger6 self-reviews,0human/independent; raw4/reviewed6 local gradeable,703tests và Notebook19 clean Run All/visual PASS. Không mở thêm checkbox review cho dạng câu chưa xuất hiện hoặc full90 responses. [Report](../../2026-12-03/reports/120233-491341-manual-adjudication-overlay.md).
