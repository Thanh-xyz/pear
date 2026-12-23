# AP218 — kiểm giao few-shot / evaluation offline

Ánh xạ yêu cầu **week04:31**: sáu ví dụ train (2 dễ, 2 vừa, 2 khó).
Đây chỉ là bằng chứng chống leakage offline bổ sung AP054, **chưa hoàn tất
prompt/few-shot chạy thật**. Ô chạy val week04:34 vẫn mở. Không thay validator
AP054, không ablation số lượng/thứ tự AP188/AP201, không gọi API.

```python
from eval.llm_example_overlap import validate_example_overlap

report = validate_example_overlap(
    snapshot_records, six_examples, evaluation_records,
    snapshot={"snapshot_id": "caller-snapshot", "sha256": caller_digest},
)
```

API thuần, nhận iterable mappings (kể cả iterator một lượt), không I/O, không
sửa input. Caller phải cấp toàn snapshot để AP054 kiểm tính duy nhất ID và
cấp đúng **toàn phạm vi evaluation dự định dùng**; API không tự tải dataset.
`validate_examples` chạy trước; provenance FAIL thì không kiểm overlap.
`snapshot_digest_verified` luôn false: records không chứng minh digest bytes.

- Sau provenance PASS, từ chối evaluation ID thiếu, không phải chuỗi, rỗng,
  có whitespace đầu/cuối hoặc trùng; giữ nguyên ID `000` khác `0`.
- Question evaluation phải là chuỗi không rỗng. So question bằng chuỗi nguyên
  văn, không strip, không Unicode/LaTeX hay chuẩn hóa biểu thức toán.
- Group ví dụ lấy từ **snapshot** theo ID đã validate; không tin group đính
  trong example. Group hợp lệ là chuỗi không có whitespace đầu/cuối. Group
  thiếu/null/rỗng/toàn whitespace là unknown và không bao giờ ghép với nhau;
  kiểu khác hoặc group có padding bị từ chối. Group so chính xác nguyên văn.
- Mỗi cặp có thể sinh riêng `id_overlap`, `question_overlap`, `group_overlap`.
  Finding có hai ID và hai SHA-256 question UTF-8; không xuất question/gold.
  `n_findings` đếm loại finding, không phải số dòng hay số cặp duy nhất.
- `overlap_checked=false` phân biệt input lỗi với scope đã kiểm. `PASS` chỉ
  cho scope caller cung cấp; `group_coverage` nêu số dòng có group, không hứa
  chống trùng nhóm thiếu metadata. Scope rỗng được phép, đếm rõ 0 và không
  phải bằng chứng đã đánh giá val. Không suy semantic equivalence từ hash.

Kiểm synthetic (không đọc dataset thật):

```sh
.venv/bin/python -m pytest tests/test_llm_example_overlap.py tests/test_llm_router_examples.py -q
git diff --check
```
