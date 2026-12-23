# AP293 — interface corpus lồng nhau AP103

Mở `notebooks/cache_distractor_offline.ipynb`, Run All từ root hoặc thư mục
notebooks. Notebook gọi `examples.cache_distractor_offline.run_example()` đúng
một lần; không sửa cache/evaluator. Không API, tải model hoặc encoder thật.

Ba corpus lồng nhau (0/2/3 entry), cùng bốn query, vector và theta=0.95,
numeric guard bật. Seed không áp dụng vì fixture xác định; output có SHA-256
fixture (bao gồm corpus/query/vector/theta/guard) và harness.

`corpus_filter` và `query_filter` chỉ lọc trace đã cache, không chạy lại.
Bảng hiện entry/answer/tier, outcome, similarity, numeric rejection, precision
và mẫu số **toàn corpus**. Mẫu tự chọn luôn `not_reviewed`.
Precision corpus rỗng là null, không chuyển thành 0. Hình có mẫu số trên bar,
trục phần trăm và legend: hit rate = hits / 4 query; correct-entry precision =
correct hits / tất cả hits. Baseline và distractor cùng 50% hit rate, nhưng
precision giảm 100% (2/2) xuống 50% (1/2). Empty: 0/4 hits, precision null.

Đối chiếu corpus cuối với `evaluator_crosscheck` từ evaluator thật đã được
harness gọi; không giả evaluator cho hai corpus còn lại, không dùng legacy
precision vốn loại wrong-entry khỏi mẫu số. Đây là shared-cache pair-target,
không phải đánh giá tương đương đáp án hay corpus relevance.

## Kiểm chứng

```sh
.venv/bin/python -m pytest tests/test_cache_distractor_notebook.py tests/test_cache_distractor_example.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/cache_distractor_offline.ipynb --inplace
git diff --check
```

Regression bỏ output lưu, chạy kernel mới với socket/DNS và encoder sentinel,
spy một lần gọi harness, so bảng/trace/evaluator và bar heights, kiểm tất cả
tổ hợp filter gồm lựa chọn không tồn tại và không sửa dữ liệu nguồn.

## Ánh xạ và giới hạn

- `docs/templates/weeks/week05.md:55`: chọn cosine lớn nhất trên theta;
  distractor cosine 1.0 thắng target 0.96, không dựa tie-break.
- `docs/templates/weeks/week05.md:56`: phân biệt hit đúng/sai và miss;
  numeric guard không đảm bảo ngữ nghĩa cùng phép toán.
- `docs/templates/weeks/week06.md:22`: giao diện truy nguyên kiểm cache trong
  pipeline, không nghiệm thu pipeline thực tế.

Chỉ hoàn thiện phản ví dụ offline **synthetic**. Không đóng AP103 BLOCKED,
không nghiệm thu 100 cặp thật, latency thật hoặc chọn theta triển khai.
AP278 đổi nghĩa query, AP279 đổi thứ tự request, AP270 đổi encoder; AP293 chỉ
thay corpus lồng nhau và giữ nguyên cả query, theta, guard lẫn vector.
