# AP430 — Hợp đồng cấu hình SemanticCache (offline)

Liên hệ [checklist week05, dòng 55–56](../docs/templates/weeks/week05.md#ngày-5-t6-2512-semantic-cache):
cosine ≥ θ, paraphrase giữ số và cặp đổi số. Đây là bảo vệ cấu hình offline,
**không phải chọn θ từ validation thật**; mặc định triển khai vẫn là 0.95.

- `threshold`: scalar thuộc `numbers.Real`, hữu hạn trong [0, 1]. Nhận
  integer 0/1, float và scalar thực NumPy; lưu thành Python float.
  Không nhận bool (kể cả NumPy bool), chuỗi, complex (kể cả phần ảo bằng 0),
  NaN, infinity, container, None hoặc giá trị ngoài khoảng. Lỗi là `ValueError`.
- `require_same_numbers`: chỉ Python `True`/`False`; không ép truthiness.
  `'false'`, 0, 1, None, container và NumPy bool đều gây `ValueError`.
- Constructor lỗi không gọi encoder. False là nhánh tắt guard thực sự,
  chỉ dùng làm đối chứng rủi ro; không phải khuyến nghị cho bài toán toán học.
  Guard số cũng không chứng minh tương đương toán học.

Kiểm với encoder giả, cùng vector `[1, 0]`: paraphrase cùng số hit semantic;
đổi 35 thành 36 bị True chặn nhưng False cho hit semantic. Không sửa put/get,
tie policy, capacity hoặc proxy. Test constructor proxy kiểm default và clone
cache hint, không khởi tạo model client; fixture number-guard hiện có kiểm caller
example với hai giá trị bool. Các caller eval hiện ép float/bool trước khi gọi
cache; hợp đồng này chỉ bảo vệ ranh giới constructor, không xác thực cấu hình
thượng nguồn đã bị caller ép kiểu.

```bash
.venv/bin/python -m pytest tests/test_cache.py tests/test_cache_constructor_contract.py tests/test_cache_number_guard_example.py
git diff --check
```
