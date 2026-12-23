# AP306 — exact cache giữ hoa/thường (offline)

`SemanticCache.put/get` dùng khóa riêng chỉ rút gọn khoảng trắng, giữ nguyên
hoa/thường của mọi ký tự và lệnh LaTeX. `A = 7` khác `a = 7`; ghi đề sau không
thay payload đề trước. Đề ` A  = 7 ` vẫn upsert/exact-hit `A = 7`.

API `normalize_math_text` và `CacheEntry.normalized` vẫn lowercase như trước để
tương thích; chúng **không phải khóa exact an toàn**. Hai entry khác case có thể
có cùng trường `normalized`. Caller không nên dùng trường này để suy identity.
Thay case cả chữ thông thường cũng không exact-hit: đây là lựa chọn bảo thủ,
không tự phân tích đâu là ký hiệu toán và đâu là văn bản.

Test mới dùng cache không encoder/embedding để kiểm collision và payload độc lập.
Test đồng bộ semantic index dùng ba vector trực giao để phân biệt row, không dùng
embedding cố tình giống nhau để tuyên bố an toàn ngữ nghĩa. Threshold, guard số
và parser đáp án không thay đổi. **Semantic lookup vẫn có thể false-hit** giữa
hai đề khác ký hiệu nhưng cùng số nếu encoder cho cosine đủ cao. Chưa đo encoder
thật, paraphrase thật, chất lượng hay tốc độ toàn hệ thống.

Kiểm offline:

```sh
.venv/bin/python -m pytest tests/test_cache.py tests/test_cache_upsert.py tests/test_cache_case_sensitive_exact.py
git diff --check
```

Phạm vi week05 dòng 55: phần exact bảo toàn ký hiệu đã có regression offline;
không đóng mục đo paraphrase/semantic thực tế. Không cần thay proxy/pipeline.py
hay tạo test immutability riêng cho thay đổi này.
