# Báo cáo: tiếp tục rà ViGSM8K và hiệu chỉnh review integrity

- Run `100014-686231-vn-review-batch-next` / 2026-12-01; DATA-02-IR, tuần1. Đợt này **PARTIAL**, chưa chốt DATA toàn nguồn.
- Input release V1 `153245-747204-data-task-completion`; packet hash giữ nguyên. V1/registry không đổi.

## Kết quả

- Rà questions-first thêm theo thứ tự ViGSM8K row341–920, tổng ledger hiện **580 review rows** trong run này; coverage unique toàn packet **1.416/2.096 VN**: ViGSM8K920/1000, ViMathQA300/900, VNHSGE196/196. Còn **680 VN ID**.
- Các kết quả bị ghép sai ở rows741–760 được giữ nguyên bản cũ và thay bằng ledger theo ID/question/hash đúng; toàn bộ20 dòng được đánh dấu context-aware.
- Phát hiện và lưu thêm **39 hiệu chỉnh post-reference** ở rows911–950; các hiệu chỉnh này cũng context-aware và không tính là blind/questions-first. Current ledger có **495 reference matches,85 mismatch/unresolved**; mismatch không đồng nghĩa gold sai.
- Prior 81 dispositions không đổi; không build V2, không sửa source/registry/release.

## Artifact và provenance

- [Review ledger](../../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/reviews.jsonl) · [Coverage](../../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/coverage-index.jsonl) · [Summary](../../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-summary.json)
- [Rows741–760 superseded ledger](../../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/misaligned-review-records-741-760.jsonl) · [Correction trace](../../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-741-760.jsonl)
- [Rows911–950 trace](../../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-911-950.jsonl) · [All prior correction trace](../../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-all-candidates.jsonl)
- Questions/reference được đối chiếu theo content hash; coverage ID không trùng. Human reviewer0, new independent reviewer0, API0, usage/cost unknown/null.

## Kiểm chứng và giới hạn

- Pytest **379 PASS/2,74 giây** là lượt thực chạy trước đợt review này; core/test hashes được kiểm để tái sử dụng, không chạy lại vì phiên này chỉ thay artifact/docs.
- V1/registry protected hashes giữ nguyên theo session baseline; không stage/commit/push/merge.
- Còn680 VN ID,8 targeted MATH chưa có ID list, adjudication tích lũy81 chưa tích hợp, Notebook10/final DATA report chưa hoàn tất. Tiếp tục ở task board: ViGSM8K row921 và ViMathQA row301.

Đã cập nhật progress/next-steps/data-completion/week01/dashboard và index. Review này là assistant coordinator review, không phải human/statistical certification.
