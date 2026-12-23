# AP154 — cổng nội dung train/evaluation cho feature ablation

`eval.feature_ablation.run_embedding_feature_ablation` từ chối câu hỏi trùng
giữa train và evaluation ngay cả khi ID và group khác nhau. Cổng chạy sau kiểm
ID/group và chuỗi question, trước đọc embedding, fit scaler/classifier và evaluator.

## Phép so sánh cố định

Khóa so sánh là `" ".join(unicodedata.normalize("NFC", question).split())`:

- Unicode **NFC**, không phải NFKC; composed/decomposed tương đương nhau.
- Bỏ khoảng trắng đầu/cuối, gộp các chuỗi khoảng trắng theo Python `str.split()`
  (bao gồm tab, newline và nonbreaking space) thành một dấu cách ASCII.
- Không xóa toàn bộ khoảng trắng, không casefold/lowercase, bỏ dấu tiếng Việt,
  số hay ký hiệu toán. `2 + 3` khác `2 - 3`; `x²` khác `x2`.

Khóa chỉ tồn tại trong bộ nhớ để kiểm tra, không được dùng thay nội dung đầu vào.
Nếu trùng, `ValueError` chứa ID train và evaluation của cặp đầu tiên tìm thấy
(theo thứ tự evaluation, rồi dòng train đầu tiên cho khóa đó). Hỗ trợ tên cột
tùy chỉnh qua các tham số hiện hành. Không tự dedup, sửa gold/split hay ghi dataset.
Trùng trong cùng một phía không thuộc cổng mới; xử lý upstream theo hợp đồng dữ liệu.

Đây **không** phải phát hiện paraphrase/near-duplicate, tương đương toán học,
câu dịch hay rò rỉ từ embedding/pretraining. Cổng không khẳng định hết leakage
hoặc thay thế kiểm provenance, group/split và kiểm train-only fit của AP135.
Ví dụ paired AP107 có kiểm riêng nghiêm hơn (NFKC/casefold) cho fixture synthetic;
không đổi kiểm đó hay coi đó là định nghĩa của cổng trong runner.

## Kiểm offline

```bash
.venv/bin/python -m pytest tests/test_feature_ablation.py tests/test_feature_ablation_fit_isolation.py tests/test_feature_ablation_content_overlap.py -q
```

Test dùng dữ liệu synthetic: spy chứng minh không gọi classifier.fit/evaluator khi
trùng, giữ nguyên DataFrame (cả gold/split/index), embedding và thứ tự mapping trên
cả đường lỗi/thành công. Các khác biệt số/toán tử/case/dấu/NFKC vẫn được chấp nhận.
Không gọi API, không huấn luyện nhãn thật, không xác nhận AUC/APGR thực tế.
