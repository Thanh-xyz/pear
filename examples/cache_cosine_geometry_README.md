# AP185 — oracle cosine và biến hình độ lớn (offline)

Phạm vi: phần **lưu embedding/answer/tier và tìm cosine lớn nhất** của
`docs/templates/weeks/week05.md:55`. Chỉ thêm test; không sửa `src/cache.py`,
không gọi encoder/API hay chỉnh theta production.

## Chạy lại

```bash
.venv/bin/python -m pytest tests/test_cache_cosine_geometry.py tests/test_cache_consistency.py tests/test_cache_upsert.py
git diff --check
```

## Thiết kế bằng chứng

- Ba vector lưu `(3,4,0)`, `(4,-3,0)`, `(-3,0,4)` có answer/tier riêng.
  Các câu lưu và câu query khác normalized text, nhưng cùng signature `("7",)`;
  fixture xác nhận điều này. Hit bắt buộc có `match_type="semantic"`.
- Oracle dùng `math.fsum` và căn bậc hai trên scalar Python, không dùng
  `_l2_normalize`, `numpy.linalg.norm` hay matrix product của implementation.
- Mỗi vector lưu được nhân độc lập với `0.25`, `1`, `4` (27 tổ hợp), query có
  ba hệ số tương tự. Bốn kịch bản tạo **324 trường hợp** so sánh oracle với cache.
- Query `(4,3,0)` có scores `(0.96,0.28,-0.48)`: theta `0.90` hit entry đầu,
  theta `0.99` miss. Cùng theta `0.90`, đổi hướng sang `(3,-4,0)` chọn entry thứ
  hai; sang `(1,1,5)` có best cosine khoảng `0.6543` nên miss.
- Mọi kịch bản kiểm không tie (mọi cặp cách nhau hơn `0.02`), khoảng cách ngưỡng
  hơn `0.02`, entry identity, similarity, hit/miss và không reject vì number.
  Sai số tuyệt đối `2e-7` dành cho matrix float32, nhỏ hơn nhiều margin fixture.
- Kiểm mọi đầu vào giữ nguyên sau put/get. Hai test ownership riêng cho
  float32/float64 sửa vector caller sau put và query sau get, rồi xác nhận kết
  quả lookup vẫn dựa trên vector đã lưu; kiểm không chia sẻ memory với entry.

Tổng cộng **326 test cases mới**. Không kiểm hệ số âm, zero/nonfinite, tie,
giá trị cực lớn/nhỏ hay mọi dtype. Không phải benchmark chất lượng embedding,
không đo latency deployment (`week05:58`), usage/cost chưa đo: `unknown`.

## Ranh giới checklist

Đây chỉ là bằng chứng functional hình học của `week05:55`, không tự đóng cả ô.
Chọn theta bằng paraphrase thật và cặp đổi số ở `week05:56` **vẫn pending**.
Không thay bằng chứng AP110/AP141 (biến đổi nội dung/số) hoặc AP173 (upsert).
Fixtures dùng số để giữ guard cố định, không đánh giá tính tương đương ngữ nghĩa.
