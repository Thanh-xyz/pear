# Cache number guard — regression offline (AP110)

Chạy từ root repo:

```bash
.venv/bin/python -m examples.cache_number_guard_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP110
.venv/bin/python -m pytest tests/test_cache_number_guard_example.py
```

36 ca tổng hợp, năm họ: số nguyên, thập phân, phân số, số âm và LaTeX.
Mỗi họ gồm ba biến đổi whitespace/case, một câu thêm tiền tố giữ số,
hai ca đổi đúng một literal số (vector trùng và cosine >0.99), một đối chứng
**guard tắt — minh họa rủi ro**, không phải cache hit đúng. Thêm một ca dấu phẩy
thập phân thành dấu chấm. Không tính các đối chứng rủi ro là chất lượng cache.

Cache thật `SemanticCache`, encoder giả trả numpy vector cố định. Mỗi ca có
cache mới, put/get câu gốc rồi lookup câu biến đổi; không thử chọn distractor,
namespace hay provenance review packet. File fixture UTF-8 được ghi/đọc trong
thư mục tạm trước khi nạp cache. Cache hiện không có API save/load: đây là
round-trip fixture và put/get, **không** tuyên bố persistence cache qua restart.

Pandas table và CSV/JSON có ID, transformation, before/after, hai number signature,
expected/observed hit, match type, rejection reason và risk label. Manifest lưu
SHA-256 fixture canonical JSON (không newline cuối) và byte hash các artifact.
Không ghi latency nên artifact tái lập giữa các lượt chạy.

Chỉ collapse whitespace đã tồn tại giữa token, strip đầu/cuối và lower case như
implementation; không xóa/chèn whitespace bên trong số, không canonicalize đại số.
Ví dụ `1/2` khác signature `0.5`; `-3` khác `3`; `\frac{1}{2}` giữ nguyên dấu
backslash, brace và literal. Thứ tự literal có ý nghĩa. Lowercase là hợp đồng
hiện hành, không bảo đảm phân biệt biến toán chữ hoa/chữ thường. Number guard
không chứng minh hai câu cùng nghĩa hoặc cùng đáp án khi signature giống nhau.

Đây chỉ là regression tổng hợp cho week05: không tạo/chấm 100 paraphrase thật,
không đánh giá encoder, không chọn theta thực; 0.95 chỉ là cấu hình minh họa.
Không network, model, key, download hay dữ liệu production; usage/cost provider
unknown/null. Không sửa production cache hoặc test cũ. Reviewer độc lập và
coordinator vẫn cần kiểm trước nghiệm thu chung.
