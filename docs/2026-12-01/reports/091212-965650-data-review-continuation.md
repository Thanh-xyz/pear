# Báo cáo: tiếp tục review DATA-02 và đối soát findings

- Ngày Việt Nam/run-id: 2026-12-01/`091212-965650-data-review-continuation`; task DATA-02-IR, tuần1.
- Trạng thái: **đợt hữu hạn DONE; DATA-02/DATA-COMPLETION vẫn PARTIAL**. Đã rà VNHSGE71–196 và đối soát mọi hồ sơ đã ghi; chưa chứng nhận toàn bộ data.
- Theo dõi hiện hành: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [plan](../../templates/plans/data-completion.md).

## Phạm vi và input

Release V1 `153245-747204-data-task-completion`: 2.996 câu/MATH900, split 2.008/493/495. Dataset SHA `8ab2dccc191dd214ec3ddf2104633f5d7198e2d9bfedaf7a3117b7eec550f5c4`; manifest SHA `4a538401df7b464bc9165f03550b239f1cf510731a5f94216113bde6a99ae9e4`. Questions packet SHA `e2b9a4264f4091088d8be632454726f5a8bef711f549f1ace3653908be2edfec`.

Kế thừa 411 coverage ID/hash. Phiên này giải questions-first 126 VNHSGE, pin lời giải/hash trước reference theo 5 batch71/91/116/146/171. ID2022_44 context-aware được đánh dấu; mọi adjudication là context-aware. Không spawn reviewer mới; API/Ollama/inference/labels 0. Usage/cost unknown/null; human 0, new independent reviewer 0.

## Kết quả thực chạy

- **126/126 VNHSGE mới** có lời giải trước gold: 124 đáp án khớp reference, 2 đề lỗi ký hiệu. VNH coverage70→196/196. ViGSM8K140/1.000, ViMathQA201/900 không đổi; tổng **537/2.096 VN unique ID, còn 1.559**. Đây là review câu hỏi/đáp án bằng trợ lý kết hợp, không phải toàn nguồn đã được independent/human review hay chứng nhận chất lượng explanation.
- **6 findings VNH mới/6 ID:** 2 ERROR do đề lỗi ký hiệu, 3 NOTE định dạng, 1 WARNING vì distractor chứa biến không định nghĩa. Không phải 6 gold sai. Hai đề lỗi có lời giải nguồn hỗ trợ cách sửa; chưa verify external upstream.
- **40 ID đã adjudicate:** 32 provisional cũ + 6 mới + 2 prior candidates730/28. Hai ca730/28 có gold đúng nhưng explanation còn lỗi chép số/thiếu nhân60, được đề xuất sửa riêng.
- **29 fix/8 quarantine/3 caveat**, gồm 5 gold changes. 8 quarantine gồm 4 ViGSM8K/3 ViMathQA/1 VNH. Ba caveat giữ gold theo ngữ cảnh word problem/cách đọc số/làm tròn hàng trăm; không tự tạo dữ kiện/distractor.
- Native `src.data_quality.apply_corrections` thử trên40 dòng V1 **PASS**: before/revision/hash bound, raw fields/split/group không đổi, có trace before/after. **Preview40 không phải release/full build**. Group IDs giữ lại chỉ để kiểm preview; rebuild phải regroup/dedup trước split và báo thay đổi thực tế.
- **Registry/source/V1 chưa đổi; chưa build V2.** Bộ đề xuất bound hash V1, không được append mù vào registry raw vì có ID đã có quyết định cũ.

| ID | Gold V1 | Gold đề xuất |
|---|---|---|
| `vigsm8k-test-749` | `3` | `6` |
| `vigsm8k-train-167` | `1920` | `19200` |
| `vigsm8k-train-2609` | `20` | `15` |
| `vimathqa-vimathqa_test_v1-803` | `A` | `B` |
| `vimathqa-vimathqa_train_v1-1900` | `B` | `A` |

Các đề xuất sửa đề dựa vào lời giải nguồn explicit, như fraction3/4, VNH normal(2,2,-1), missing plus trước cx; không suy ngược dữ kiện chỉ từ nhãn. VGtest749 giữ nguyên đề6 nhóm và sửa gold thành12−6=6, thay vì sửa đề thành mỗi nhóm6 người để khớp gold cũ.

## Artifact và kiểm chứng

- [Ledger126](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/vnhsge-reviews.jsonl), [coverage537](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/coverage-index.jsonl), [6 findings mới](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/new-findings.jsonl).
- [40 adjudications](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/adjudications.jsonl), [bộ quyết định](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/proposed-decisions.jsonl), [patch trace](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/proposed-patch-trace.jsonl), [preview40](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/candidate-preview-40.jsonl), [summary](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/adjudication-summary.json).
- Phép kiểm exact: parity328/648; diện tích quartic2948/405 sau khi khôi phục dấu cộng theo lời giải nguồn; enumeration a=−4..4 kèm bound loại |a|≥5 cho câu2022_48; population round108374700; log inequality count184. [Exact1](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/exact-checks-partial.json), [Exact2](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/exact-checks-final.json).
- Lượt `.venv/bin/python -m pytest -q` mới: **366 PASS/2,85 giây** trên working tree hiện tại, gồm các đổi code có sẵn. Không reuse kết quả366/2,90 giây cũ. [Tests](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/tests-full.json).
- **15/15 protected files** V1/packet/registry giữ SHA; 537 coverage ID/hash, 126 question hashes/blind seals PASS. [Validation](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/validation-checkpoint.json). Link/diff/read-back cuối ở [handoff checks](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/handoff-checks.json).

## Lỗi, giới hạn và tác động

Ba lỗi phụ trợ đã phục hồi: thiếu sympy→dùng stdlib Fraction; script/tmp thiếu import src→PYTHONPATH=.; shell quoting lỗi→gọi literal path. Không sửa nguồn/release ở các lần lỗi; ledger đã lưu không bị chạy lại. [Trace](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/execution-incidents.jsonl).

Review toàn VN còn1.559 ID; 8 targeted MATH chưa có ID list. Notebook10/final DATA report chưa hoàn tất. Không tuyên bố data đã sạch hoặc đủ independent/human review. Report này chỉ ghi đợt đã thực chạy; ưu tiên/thứ tự tiếp tục nằm trong next-steps chung.

## Templates và Git

Đã cập nhật progress, next-steps, data-completion, dashboard, week01 và docs/date indexes. Week02 không đổi trạng thái, vẫn chưa inference/labels. Checkpoint trung gian lưu tại [snapshot](../../../data/processed/audits/2026-12-01/091212-965650-data-review-continuation/templates-checkpoints-before-consolidation.json).

File Git phiên này chỉnh gồm docs/templates/README, progress, next-steps, data-completion, weeks/week01; docs/README và index/report mới2026-12-01. Artifact data nằm trong run riêng. Các đổi có trước trên branch `data/math-gold-batch02` được bảo toàn. Không stage/commit/push/merge.
