# So sánh nhiều bản review offline — AP358

Helper chỉ hỗ trợ quy trình **đọc tay** tại `docs/templates/weeks/week07.md:18–19`:
30 ca under-route và 20 ca over-route. Công cụ **không tự hoàn thành** 30/20 ca
thực tế, không thay đổi gold/nhãn/split và không xác nhận có người thật đã chấm.
Reviewer và comment là nội dung được khai báo, không phải xác thực danh tính,
review độc lập hay bằng chứng đúng/sai toán học.

## API

```python
from eval.error_review import load_review_packet
from eval.error_review_merge import merge_reviews

reference = load_review_packet("trusted-original.jsonl")
result = merge_reviews(reference, [
    ("submission-A", load_review_packet("returned-copy-A.jsonl")),
    ("submission-B", load_review_packet("returned-copy-B.csv")),
])
long_table = result["reviews"]       # pandas DataFrame
needs_attention = result["conflicts"]
```

- Giữ reference gốc đáng tin cậy. Mỗi bản phải qua
  `validate_reviews(reference, edited)` **trước tổng hợp**. Packet khác, sửa
  metadata/ID/hash/nội dung nguồn, thêm/bớt case hoặc đổi thứ tự case trái với
  hợp đồng validator hiện có đều bị từ chối, kể cả nguồn đã được băm lại.
- Truyền iterable các cặp `(submission_id, edited_packet)`, không dùng mapping
  vì mapping có thể làm mất khóa trùng trước khi gọi helper. ID phải là chuỗi
  không trắng, được so sánh nguyên văn, phân biệt hoa/thường và khoảng trắng.
  ID trùng bị từ chối. Không suy ID hay reviewer từ tên file.
- Bảng dài chứa `submission_id`, `id`, `source_hash`, `reviewer`,
  `review_status`, `comment`; mỗi submission × case là một dòng, kể cả draft
  hoặc review giống hệt. Không last-write-wins, không bỏ review cùng reviewer.
  Sắp theo `id`, rồi `submission_id`, bất biến khi đảo thứ tự submissions.
  Nội dung chuỗi được giữ nguyên (ID có số 0 đầu, Unicode, ký hiệu toán).
- `n_rows` đếm dòng bảng dài; `n_reviews` chỉ đếm dòng có trạng thái tường minh
  `reviewed`, **không** đếm người duy nhất. `n_cases_with_review` đếm case có ít
  nhất một dòng như vậy; `n_cases_without_review` đếm case chưa có dòng đó.
  Các số đếm này chỉ thuộc packet đã chọn, không khái quát toàn bộ dataset.
- `by_case` giữ mọi case gốc và số submission/review/draft, số nội dung khác
  nhau cùng cờ `needs_reconciliation`. Không có submission vẫn giữ các case
  với 0 review; packet rỗng trả bảng rỗng có schema. Reference luôn được kiểm.
- Nội dung review được so bằng **comment nguyên văn giữa các dòng reviewed**.
  Khác khoảng trắng cũng cần đối chiếu; reviewer khác nhưng comment giống
  không tự tạo conflict. Draft không được tính dù comment ghi “reviewed”.
  `conflicts` có một dòng mỗi case có nhiều comment review khác nhau, giữ
  `id`, `source_hash`, số review/nội dung và tuple submission ID liên quan.
  `n_cases_requiring_reconciliation` đếm các case này. Khác comment chỉ là
  **cần đối chiếu**, không phải kết luận bất đồng toán học; không có bỏ phiếu,
  chọn ý kiến thắng, nhãn đồng thuận hoặc correction.
- Reviewer rỗng/trắng của draft được giữ nguyên;
  `n_missing_reviewer_rows` đếm những dòng này. `reviewed` thiếu reviewer hay
  comment vẫn bị validator từ chối. Không tự gán danh tính hay nâng trạng thái.
- Không mutation đầu vào, không tự đọc file/gọi API/ghi dataset. Schema packet
  hiện tại không đổi. Hash kiểm toàn vẹn với reference, không xác thực tác giả.

## Ví dụ tổng hợp hoàn toàn offline

```bash
.venv/bin/python -m examples.error_review_merge_offline --out /tmp/opencode/ap358-demo-new
.venv/bin/python -m pytest tests/test_error_review_merge.py tests/test_error_review.py tests/test_review_completion.py
```

Thư mục đích phải chưa tồn tại; không ghi đè bằng chứng. Ví dụ xuất reference,
hai bản review giả lập, `reviews.jsonl`, `by_case.jsonl`, `conflicts.jsonl` và
`summary.json`. Dùng JSONL để tránh suy kiểu ID/NA hoặc thực thi công thức khi
mở bảng tính. Nếu tự xuất CSV, caller phải giữ chuỗi và kiểm rủi ro formula.
Fixture có 4 case × 2 submission = 8 dòng, 5 review giả lập trên 3 case,
1 case cần đối chiếu, 1 case chưa review và 3 dòng thiếu reviewer. Đây không
phải kết quả review tay thực tế; độ hoàn thành 30/20 ca thực tế chưa được đo.
