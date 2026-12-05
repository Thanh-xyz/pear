# DATA-05 — Rà gold MATH batch28: 134215-339462-math-gold-review

- Ngày30/11/2026,Asia/Ho_Chi_Minh;run cấp bởi `src.reporting.new_report_run("math-gold-review")`. Task DATA-05,tuần01,coordinator tự thực hiện;không delegate.
- Batch hữu hạn28 **DONE**;DATA-05 toàn pool **PARTIAL28/900**,còn872. Theo dõi chung ở [progress](../../templates/progress.md),[next-steps](../../templates/next-steps.md),[plan](../../templates/plans/math-gold-review.md).
- Input `114217-630176-data-qa-expansion-v2`,dataset SHA `c283933abcbd0a058974554302156cdd06f24a92de9831a151ec94b01cd865dd`. Output `134215-339462-math-gold-review`,dataset SHA `12f823c01108b3d4b632586f1e1c9863c0f74ddc4571dbfd06ed682636f0a494`,manifest SHA `642692e7025135cb9c055b92c1029307c1a2c35163355f19408fa03e0d747b37`.

## Phạm vi thực chạy

Mẫu28 gồm7/level2–5,4/topic trong7topic,train/val/test10/9/9;seed2026113005. Một ID/cặp level-topic;split được ấn định theo vòng lặp trước lấy mẫu,rồi xếp hạng SHA(seed:ID),một nhóm mỗi ID. Đây là batch phủ strata,không phải mẫu tỷ lệ để ước lượng lỗi toàn900. Loại `math-algebra-1161` vì đã thấy gold trong setup preview,không loại theo đúng/sai.

Chỉ hiển thị đề EN/VI,che gold/explanation vàcác trườngraw khi giải. 28 lời giải/cross-check được lưu,đóng băng SHA `f847f2cf91b871ef454103c2714626e48e71cbbe60b8617c868e554b1835236d` trước lần mở source gold. [Seal](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/blind-seal.json) mô tả trình tự,không chứng minh độc lập nhận thức. Đối chiếu biểu thức do cùng trợ lý thực hiện;có xét đơn vị tiền/góc,ma trận,mặt phẳng;không tự chuẩn hóa mất ký hiệu.

Lệnh đã chạy: `python -m scripts.review_math_gold --input data/processed/versions/114217-630176-data-qa-expansion-v2/dataset.jsonl --out data/processed/audits/2026-11-30/134215-339462-math-gold-review/review-sample.jsonl --seed 2026113005 --exclude-id math-algebra-1161` bằng`.venv/bin/python`. Module lấy mẫu/kiểm evidence dùng chung với notebook. Build offline dùng `scripts.build_dataset.build_dataset` + `src.data_quality.export_dataset` và `verify_dataset_version`,giữ bundle900 bản dịch đã pin. Không gọi model/API/Ollama.

## Kết quả review và version

|Chỉ số|Kết quả thực đo|
|---|---|
|Gold nguồn đối chiếu|28/28 khớp lời giải trước gold|
|Verdict|25 accept/3 accept_with_note|
|Gold sai phát hiện/sửa gold|0/0 trong batch28|
|Findings riêng|3 NOTE/3 ID:2 lời giải EN,1 dấu câu VI|
|Source gold MATH|28 assistant_reviewed/872 not_reviewed|
|Source gold toàn selected|122 assistant_reviewed/2.874 not_reviewed|
|Registry|135→163,append28 review,prefix135 byte-identical|
|Dataset|2.996;900 MATH/900 ViMathQA/1.000 ViGSM8K/196 VNHSGE|
|Split|train2.008/val493/test495;group leakage0 theo khóa hiện tại|
|Delta so input|0 ID/0 split/0 content hash đổi;28 metadata review đổi|
|Staging|24.753;eligible17.823/quarantine838/duplicate205/deferred5.887|
|Findings pipeline|8.776/7.958 ID;gồmINFO review,không phải số câu sai toán|
|Semantic/routing|not_certified/0 nhãn|

Ba note: `math-prealgebra-778` lời giải EN dùnghundreds/thousands thayhundredths/thousandths; `math-precalculus-21` một dòng tích thiếu chỉ sốa1; `math-intermediate_algebra-772` dấu chấm trong$x.$ ởVI. Gold đều đúng;giữ nội dung,bundle/raw/version cũ;[queue](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/followup-review-queue.jsonl) chỉ ghi note,chưa sửa wording.

Ca truy hồi được chứng minh bằngcận2380/2197≤c≤13/12 nên100c làm tròn108;không giả địnhc=13/12 hoặc tính dày quỹ đạo. 28 phép kiểm bổ sung Fraction/Decimal/vét cạn chạy offline,không đọc gold/model;chúng hỗ trợ lời giải,không thay review độc lập. [Review28](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/gold-reviews.jsonl) · [Lời giải trước gold](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/blind-solutions.jsonl) · [Computation](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/computation-checks.json) · [Version verify](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/version-verification.json).

## Kiểm chứng và phục hồi

- Full suite: **347 passed/2,73giây**,gồm16 test mới(vs331 trước);chạy`.venv/bin/python -m pytest -q`. Không rerun suite sau khi chỉ sửa notebook/prose;RunAll vàkiểm nội dung notebook chạy riêng.
- [Notebook06](../../../notebooks/06_math_source_gold_review.ipynb):clean kernel`.venv/bin/python`,14cell/8code,0 lỗi,8,059giây. [Log](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/notebook-run.json);SHA `65304a5c5f8abd1ad7bb42374d48339020bbf8716f174bb88ed713e7fe05422e`. PNG coverage đã mở xem:nhãn/legend rõ,không clip,chân trục0;[visual QA](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/notebook-visual-qa.json).
- Script tạm lần đầu thiếuPYTHONPATH nên lỗi import trước mọi write;đã kiểm file chưa tồn tại rồi phục hồi. Sau export,một assertion pandas trong bộ nhớ/serialized thất bại;đã đọc lại JSON vàverify version xuất một lần,không rebuild/ghi đè. Notebook lần1 đếmNaN!=NaN thành thay đổi,sửa đối chiếu JSON null nguyên gốc rồiRunAll kernel sạch lần2PASS. Artifact lỗi/checkpoint trung gian được giữ,không cheFAIL.
- **Kiểm bàn giao cuối PASS**:hash/link/git diff đạt;161/162baseline file giữ hash,chỉregistry append. Kiểm56Markdown/8notebook,424local link targets,0missing;[handoff](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json). Không sửa raw/interim/legacy/version cũ/notebook cũ;thời gian build chưa lưu được nên`build_elapsed_s=null`,không dùng thời gian đợt trước.

## File,templates và Git

Mới: `src/math_gold_review.py`,`scripts/review_math_gold.py`,`tests/test_math_gold_review.py`,`notebooks/06_math_source_gold_review.ipynb`,`docs/templates/math-gold-review.md`. Sửa `configs/data_corrections.jsonl` bằngappend28review vàcácviewREADME/progress/next-steps/week01;artifact/version ởdata bịGitignore. Coordinator đã cập nhật templates ngay mỗi kết quả,kể cảFAIL;[checkpoint trước hợp nhất](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/templates-checkpoints-before-consolidation.json).

Branch`docs/data-pipeline-plan` đãdirty trước phiên;bảo toàn thay đổi có sẵn,chỉ làm local,không stage/commit/push/merge. Independent/human reviewer0;session model/usage/cost chưa đo giữunknown/null. DATA-01/04 DONE;DATA-02/03/05 vàtuần1 PARTIAL. Phần tiếp theo nằm trongnext-steps dùng chung,báo cáo này chỉ ghi đợt đã thực hiện.
