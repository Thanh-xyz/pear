# Checklist kiểm tay grader khi có pilot

**Trạng thái: PARTIAL — assistant self-review 6/6 response local trong microbatch; chưa đủ30×3tầng.** Bộ93ca synthetic và tests không thay review trên response thật. Các checkbox[x] dưới đây chỉ áp dụng6localresponses của microbatch, không xác nhận human/independent review hoặc toàn bộ30×3tầng. Không gọi model/API từ checklist; mọi request/retry phải theo quyết định/model/cap riêng.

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

Xem [plan grader](grader-audit.md), [progress](progress.md), [next-steps](next-steps.md). Các checkbox[x] chỉ xác nhận scope6local assistant self-review. Những mục khác và toàn bộ scope30×3tầng chưa hoàn tất; không nhận đây là human/independent review.

## Scope đã thực hiện — 110517-348223-local-offline-microbatch

6localresponses/6attempts/0retry, allstop/noerror; assistantself-review3correct/3incorrect, auto2correct/2incorrect/2unknown. Hai unknown là MATH252 (model trảThứSáu thayvìChủnhật) vàViGSM889 (kếtquả15đúngnhưngfinalquotedinstruction). Raw logs/gold khôngsửa; manualoverlay chưađượcsharedjoinconsumed nênrawlocalgradeable4/30, fullscope0assigned/30unknown.

[Manualledger](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/manual-grader-review.jsonl) · [Questions-firstderivations](../../data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/questions-first-solutions.jsonl) · [Report](../2026-12-03/reports/110517-348223-local-offline-microbatch.md). Các dạngUnicode/scientific/locale/rounding vàsymbolic chung khôngđều xuất hiện trongmicrobatch; khôngtíchhoànthànhngầm từsyntheticcases. Không phát sinh yêu cầu sửa gold trong6ca này.
