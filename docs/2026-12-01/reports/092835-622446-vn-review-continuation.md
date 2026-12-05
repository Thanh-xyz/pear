# Báo cáo: tiếp tục review VN và sửa gate QA

- Ngày Việt Nam/run-id:2026-12-01/`092835-622446-vn-review-continuation`; DATA-02-IR, tuần1.
- Đợt hữu hạn DONE; DATA-02/DATA-COMPLETION vẫn PARTIAL. Phạm vi299 ID mới và41 candidates, không tuyên bố toàn nguồn sạch.
- Theo dõi chung: [progress](../../templates/progress.md), [tasks](../../templates/next-steps.md), [plan](../../templates/plans/data-completion.md).

## Input và phương pháp

V1 `153245-747204-data-task-completion`:2.996 câu/MATH900, split2.008/493/495. Dataset SHA `8ab2dccc191dd214ec3ddf2104633f5d7198e2d9bfedaf7a3117b7eec550f5c4`; manifest SHA `4a538401df7b464bc9165f03550b239f1cf510731a5f94216113bde6a99ae9e4`. Kế thừa537 coverage ID/hash từ đợt091212; packet questions/reference tách riêng, hash được kiểm trước chạy.

Giải299 câu questions-only, lưu derivation/hash trước reference theo8 batch (VG141/181/221/261/301;VM201/241/281). Bỏ qua VMtrain1900 ở row273 đã rà. Mọi adjudication là context-aware; review không phải human/statistical independence. Không spawn reviewer mới. API/Ollama/inference/labels0; model phiên/usage/cost unknown/null.

## Kết quả review và đối soát

- **299 ID mới:**200 ViGSM8K +99 ViMathQA;284 reference matches/15 mismatch hoặc unresolved. Tổng **836/2.096 VN**:VG340/1000,VM300/900,VNH196/196; còn1.260. Coverage ID/hash liên tục VG1–340/VM1–300/VNH1–196 đã kiểm.
- **41 candidates→38 findings +3 dismissed:** đề xuất23 fix/10 quarantine/5 caveat. Ba dismissal dựa trên tuần đủ7 ngày, ràng buộc nguyên suy ra đúng3 tàu dù thời gian dài, và leading digit a≠0. Không giữ finding chỉ vì đã chọn mẫu.
- **3 gold changes đề xuất**, không phải15 gold sai:

| ID | Gold V1 | Đề xuất | Bằng chứng |
|---|---|---|---|
| `vigsm8k-train-6987` |5500|5000|Tổng cá hồi gấp10 lần500; không cộng ban đầu lần nữa |
| `vigsm8k-test-288` |3|4|Mỗi xe tối đa26 viên nguyên khối;3 xe chỉ chở được78<80 |
| `vigsm8k-test-675` |33|21|12 chó→24 chó→21 chó; một đồ chơi/con.17 là số mua thêm, khác đại lượng được hỏi |

Các xung đột đề/lời giải khác được sửa đề khi lời giải nguồn nội bộ hỗ trợ explicit, như BOGO half-price, giá flat5 cho miếng vá, Mountaintop50 học sinh, unit foot vuông. Khi chưa đủ căn cứ, giữ quarantine/caveat; không tự thêm distractor, loài vật, production allocation hoặc interest timing.

Tổng40 dispositions cũ +41 mới = **81 ID không trùng**:52 fix/18 quarantine/8 caveat/3 dismissed, gồm8 gold changes. Native `apply_corrections` preview81 **PASS**; raw/split/group giữ nguyên trong preview. **Registry/V1 chưa đổi, chưa build V2.** Preview chưa tái tính groups/splits. Ordinary fix không tự clear normalization quarantine; release sau cần explicit supported revalidation hoặc tiếp tục quarantine, không đổi status bằng tay.

## Sửa gate QA và kiểm chứng

Chỉnh2 file `src/data_adapters.py`, `tests/test_data_adapters.py`: thêm hình dưới/hình sau và4 dạng prose rò lời giải đã quan sát, giữ arithmetic guard và scope GSM.13 test cases mới gồm positive/negative/source-scope; toàn bộ test cũ được giữ nguyên byte prefix.

Scan read-only24.753 V1 staging rows phát hiện **7 new matches/7 findings**,5 đang V1 selected (4 VG/1 VM). Gồm ID345 đã review đợt trước, cùng535/674/1574/VM1901 trong đợt mới. Scan regex không tăng semantic coverage;2 VM nonselected không được gán assistant-reviewed. Không chạy lại normalizer/export/build để đổi V1.

- Targeted adapter/quality: **118 PASS/0,76 giây**.
- Full suite `.venv/bin/python -m pytest -q`: **379 PASS/2,74 giây**, lượt mới, không reuse366 cũ.
- **44/44 protected files** (V1/packet/registry/artifact đợt trước) giữ SHA;299 blind/question hashes và836 coverage ID/hash PASS.
- Exact checks:26 viên/xe, load26/26/26/2;847 divisibility n3..9 chỉ có n3,x121; rodent equation18n+5m+20=160 với n>0,m≥10 chỉ có n5,m10; unit7200in²=50ft²; geometric literal110−10/2^70 lưu riêng trước repair.

[Ledger299](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/reviews.jsonl) · [Coverage836](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/coverage-index.jsonl) · [41 dispositions](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/adjudications.jsonl) · [Bộ quyết định81](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/combined-proposed-decisions-81.jsonl) · [Preview81](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/combined-preview-summary.json) · [Gate findings](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/gate-delta-findings.jsonl) · [Gate summary](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/gate-delta-summary.json) · [Tests](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/tests-full.json) · [Exact checks](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/exact-checks.json) · [Validation](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/validation-checkpoint.json) · [Handoff](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/handoff-checks.json).

## Lỗi, giới hạn và Git

Script adjudication phụ trợ ban đầu SyntaxError do2 comprehension thiếu space sau if. Parse fail trước execution, chưa ghi quyết định; đã sửa và compile trước run.299 review không chạy lại. [Trace](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/adjudication-compile-failure.json).

Còn1.260 VN chưa rà,8 targeted MATH chưa có ID list, supersession/tích hợp/revalidation/full build và Notebook10/final DATA report. Explanation toàn nguồn chưa chứng nhận; repair nội bộ không phải external upstream verification. Việc tiếp tục nằm trong next-steps chung.

Đã cập nhật dashboard/progress/next-steps/data-completion/week01 và date/docs indexes; tuần2 không đổi. Checkpoint trung gian ở [snapshot](../../../data/processed/audits/2026-12-01/092835-622446-vn-review-continuation/templates-checkpoints-before-consolidation.json). Phiên này chỉnh2 file code/test nêu trên và tracking/report; mọi đổi có trước được bảo toàn. Branch `data/math-gold-batch02`; không stage/commit/push/merge.
