# Báo cáo: dịch đủ pool900 MATH trước khi test Ollama

- Ngày 2026-11-30 · Asia/Ho_Chi_Minh · run-id `110020-728050-math-translation-continuation` sinh bằng `src.reporting.new_report_run`.
- Yêu cầu đã thực hiện: tiếp tục phần dịch trong khi người dùng tải Ollama. **Dịch thêm880 câu, đủ900/900**; chưa kiểm cài đặt hoặc chạy inference Ollama/API.
- Trạng thái: **PASS dịch/build/verify/RunAll/visual QA và kiểm bàn giao; giới hạn self-review vẫn áp dụng**. Kết quả cuối ở [handoff-checks](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/handoff-checks.json).
- Tracking dùng chung: [dashboard](../../templates/README.md) · [progress](../../templates/progress.md) · [task](../../templates/next-steps.md) · [tuần1](../../templates/weeks/week01.md). Không tạo plan/progress theo ngày.

## Dịch và provenance

1. Đọc bàn giao/templates/plan và Git, giữ thay đổi có sẵn trên `docs/data-pipeline-plan`. Không lặp lại review15 nhóm gold hay probe Gemini. Không gọi API/key để dịch, không lấy token nội bộ.
2. Tạo aggregate batch900 từ pool đã pin, seed42, pool hash `e7e3c7531fd80d84bd259a6855b2a1dc1109ad40cefb6f39cc3a7a80cf21b05e`. Revision nguồn `21a5633873b6a120296cce3e2df9d5550074f4a3` không đổi. Giữ nguyên20 bản dịch cũ sau khi đối chiếu source item và review/hash cũ; rebinding batch có trace, không kế thừa review qua nội dung khác.
3. Trợ lý dịch trực tiếp880 câu còn lại qua các batch50/100/130. Mỗi bản có EN/VI, ID, source-content/prompt/model/batch/translation hash và verdict/evidence self-review riêng. LaTeX được chép từ source; mọi literal số được kiểm. **900 accept,0 flags cơ học**,225 mỗi level2–5 và đủ7 chủ đề.
4. Provider ghi `assistant_session`, exact runtime model `unknown`; usage/token/latency/cost chưa đo giữ `null`. Các envelope không phải HTTP/API response hoặc benchmark. External API calls bằng0 khác với usage của chính phiên Codex chưa đo.
5. Hai draft batch bị chặn trước ghi vì literal12/3 được viết thành chữ; đã kiểm aggregate vẫn170/770 rồi sửa và kiểm toàn batch trước nhập. Có một lỗi import khi chạy script ở `/tmp`, xảy ra trước ghi dữ liệu; dùng PYTHONPATH project rồi tiếp tục. Không tính các lần này là lỗi toán/model hay dữ liệu bị nhập sai.
6. Một sửa nghĩa rõ chiều “là ước của hiệu”, bốn chỉnh diễn đạt và hai chỉnh dấu câu có ID/source hash/before-after/translation hash trong artifact. Không sửa raw, source gold hoặc37 correction cũ. Bản dịch được chấp nhận vẫn giữ source `review_status=not_reviewed`; chỉ `translation_review_status=assistant_reviewed`.

[Batch](../../../data/interim/math-translations/110020-728050-math-translation-continuation/assistant900/batch.json) · [900 EN/VI đầy đủ](../../../data/interim/math-translations/110020-728050-math-translation-continuation/assistant900/translation-pairs.jsonl) · [Validation](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/translation-validation.json) · [Sửa chiều chia hết](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/revision-117-divisibility-wording.json) · [4 chỉnh diễn đạt](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/targeted-wording-revisions.json).

## Second-pass30 câu mới

- Chọn ngẫu nhiên30 từ880 bản mới sau khi sắp ID, pandas `sample(random_state=42)`; không chọn lại20 bản của đợt trước. Mẫu phủ4 level/7 chủ đề, lưu source/translation hash.
- Đã đối chiếu EN/VI từng câu: **0/30 lỗi ngữ nghĩa được phát hiện**, **2/30 lỗi dấu câu (6,67%)** đã sửa,0 lỗi dấu câu còn mở trong mẫu. Hai ID: `math-geometry-318`, `math-intermediate_algebra-146`; có before/after/hash.
- Đây là cùng trợ lý tự rà, **0 reviewer độc lập/human review**. Không xác nhận độc lập mục tiêu lỗi<5%, không suy toàn900 sạch từ0/30; không kiểm chứng gold hay toàn bộ chất lượng toán nguồn. DATA-02 còn PARTIAL cho QA mở rộng/review độc lập.
- [Sample gốc not_reviewed](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/translation-qa30-sample.jsonl) · [Verdict/evidence30](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/translation-qa30-results.jsonl) · [Dấu câu trước/sau](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/qa30-wording-revisions.json).

## Version bốn nguồn đã xuất và verify

Version `110020-728050-math-translation-continuation`, dùng hàm offline `scripts.build_dataset.build_dataset` + `src.data_quality.export_dataset`; script đã thực thi được lưu trong artifact run-qa-build.py như hồ sơ, không chạy lại trên state/output đã tồn tại. Muốn tái tạo dữ liệu, dùng CLI bên dưới với tên version mới và bundle cuối đã review. Verify read-only dùng `verify_dataset_version`.

| Nguồn | Train | Val | Test | Tổng |
|---|---:|---:|---:|---:|
| MATH dịch |604|148|148|900|
| ViMathQA |603|148|149|900|
| ViGSM8K |670|165|165|1.000|
| VNHSGE |131|32|33|196|
| **Tổng** |**2.008**|**493**|**495**|**2.996**|

- Raw/staging24.753 dòng: eligible17.838, quarantine823, duplicate205, deferred5.887, excluded0; eligible chưa chọn14.842. Findings8.635/7.847 ID là log của kiểm/normalization, không phải số câu sai.
- Giữ7.500 finding `deferred_translation` làm lịch sử trước ingest. Summary `math_translation=partial` nói về toàn7.500 raw MATH:900 đã nhập,5.887 deferred và713 quarantine; **pool mục tiêu900 đã đủ**, không tuyên bố dịch toàn nguồn7.500.
-37 quyết định correction cũ giữ nguyên:19fix,2fix_and_revalidate,12review,4quarantine. Còn1 nhóm gold mơ hồ/2 ID `vimathqa-vimathqa_train_v1-1772` và `...-4567` (46/46cm) trong quarantine.
- Verify đạt10 payloads,24.753 staging row hashes/accounting/types/groups; **0 group leakage** theo khóa grouping hiện tại, không là chứng minh mọi trùng ngữ nghĩa đã bị phát hiện. Routing labels0, semantic_quality=`not_certified`.
- Dataset SHA-256 `e51e308072b417183100725df85b0c4fac2cd142f2a4b62ee7d5ca55236a6983`.
- Manifest SHA-256 `6d0cc7a0f51e251c45da6ef9af026e685ff5e945bf69e67008a264a33581bc0e`.
- [Dataset](../../../data/processed/versions/110020-728050-math-translation-continuation/dataset.jsonl) · [Manifest](../../../data/processed/versions/110020-728050-math-translation-continuation/manifest.json) · [Verify](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/version-verification.json) · [Build result](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/build-result.json).

## Notebook và kiểm bàn giao

- [Notebook04](../../../notebooks/04_math900_translation_review.ipynb):10 cell/6 code/1 hình; Run All từ kernel `.venv/bin/python` sạch, **12.307 giây,0 lỗi**. Notebook chỉ đọc/kiểm version, không rebuild/gọi API/Ollama; có seed/hash, bảng EN/VI preview, QA30, coverage và phân bố split.
- Notebook SHA-256 `0188f3bfb9ba6b2f44f3b12232ebd84cc0e0c4881513c185e674723a3515ff2e`. [Execution](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/notebook-execution.json) · [PNG đã xem](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/notebook/translation-coverage.png) · [Visual QA](../../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/visual-qa.json):nhãn đủ, không cắt/đè, trục bắt đầu0,4 cột225 và7 chủ đề đúng.
- Notebook kiểm126 protected file hashes (raw, mọi version/legacy cũ, config/code/script/test/notebook cũ) giữ nguyên. Không chạy lại notebook cũ hoặc sửa report lịch sử.
- Kiểm bàn giao cuối: **322 test pass / 2.24 giây**;126 protected hash không đổi; git diff --check PASS, cùng branch, không stage/commit/push/merge. Link local và hash cuối ghi trong handoff-checks.json.

## Templates, file và Git

Đã cập nhật templates ngay sau mỗi batch/kết quả kể cả lỗi kiểm trước ghi; snapshot checkpoint trung gian giữ ở artifact. DATA-01/04 DONE theo phạm vi dịch/technical build/verify/RunAll, DATA-02 PARTIAL; tuần1 vẫn PARTIAL vì smoke/pilot/model/notes chưa đạt. Việc tiếp theo chỉ theo [next-steps](../../templates/next-steps.md), ưu tiên MODEL-01 khi Ollama sẵn sàng.

File chính: notebook04 mới; README gốc, docs index/README ngày/report mới; templates README/progress/next-steps/data-pipeline/week01/week02. Artifact/batch/version mới lưu local trong data; source/script/config/test cũ không đổi. Giữ thay đổi có sẵn; không stage/commit/push/merge. Chưa inference/benchmark hoặc nhãn routing mới.


## Lệnh tái tạo trên output mới

```bash
.venv/bin/python -m scripts.build_dataset \
  --version math900-rebuild-TEN_MOI \
  --translation-batch data/interim/math-translations/110020-728050-math-translation-continuation/assistant900/batch.json \
  --translation-responses data/interim/math-translations/110020-728050-math-translation-continuation/assistant900/responses.jsonl \
  --translation-reviews data/interim/math-translations/110020-728050-math-translation-continuation/assistant900/reviews.jsonl
```

Lệnh trên là hướng dẫn tái tạo, chưa chạy thêm trong đợt này. Không dùng lại tên version đã có; notebook04 có thể Run All read-only trên version đã xuất. Các lần rerun có thể khác metadata thời gian/tên version; source/correction/translation bundle đã được pin bằng hash.
