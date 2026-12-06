# LABEL-01-GRADER-FOLLOWUP — train40 offline

- Task / tuần: LABEL-01-GRADER-FOLLOWUP / 02; run `125942-833368-train40-grader-followup`, 06/12/2026 Asia/Ho_Chi_Minh.
- Trạng thái: DONE phạm vi triage/sửa hỗ trợ offline; 7case unsupported được giữ review_required. [Progress](../progress.md) · [Next steps](../next-steps.md).
- Tiếp nối: [bàn giao packet32](../../2026-12-06/reports/104731-916406-next-response-budget-prep.md).
- Dataset V2 SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; train40 source/review manifests pin theo raw hash. 12 gap records / 120 responses; không suy chất lượng toàn bộ.

## Ownership và phạm vi

`grader_fix` ghi src/answer_extract.py, tests/test_answer_extract.py, tests/fixtures/train40_grader_followup.jsonl. `math_gap_review` chỉ đọc 12 cases/đề/final; `grader_qa` chỉ đọc compatibility và diff. Không spawn tầng con. Coordinator ghi audit module/CLI/tests, Notebook30, report và tracking. Không API/model, không sửa raw/gold/ledger, không production labels, không Git ghi.

## Các bước và nghiệm thu

1. Pin dữ liệu/notebook trước sửa, fixture 12 cases theo ID/raw/text/ledger hash và review verdict; bắt buộc giữ 44.99 khác45.
2. Sửa parser bảo thủ cho final rõ; ambiguous/unsupported vẫn unknown. Thêm negative regression tests; không nới numeric tolerance.
3. Audit mới tách historical logged grades khỏi current regrade; replay đủ120responses và báo số records/IDs, trước/sau/unknown. Không ghi đè review snapshot cũ hoặc tự bỏ validation.
4. Kiểm packet32 stale pins; lưu chẩn đoán read-only, cần packet/admission mới trước live.
5. Full tests, CLI và Notebook30 clean Run All tuần tự, output/seed/hash/pandas tables/visual QA. Kiểm protected hash, links, diff, đọc lại và đồng bộ tracking/report.

## Checkpoint

Đã pin 2.587 file dữ liệu/notebook vào protected-before.json trong artifact run. Ba agent đã nhận hợp đồng; chưa nghiệm thu parser hoặc tuyên bố gap resolved.

Checkpoint CODE: strict-output-v3, 5/12 gap verdict tự động (3 MCQ đúng + 2 tuple sai), 7 review_required. Agent targeted99 tests PASS/0,08s; lỗi regex A) lần đầu đã sửa và recheck. Fixture hash không đổi; chờ tích hợp/fullsuite/CLI/notebook/QA.

## Bàn giao đã kiểm

936 tests PASS/6,79s; Notebook30 clean6code/0errors/9tables/1PNG/3,091s, sharedCLI parity/visual PASS. Current derived reviewed70READY/0unknown, labels35/34/1; train40READY40/0. Kiểm2.587protecteddata/notebookfiles giữhash,0drift; fullsuite và kernel chạy tuần tự. Task tiếp NEXT-REFRESH offline; không model/API hoặc Git ghi. Final report và verification được liên kết tại tracking.
