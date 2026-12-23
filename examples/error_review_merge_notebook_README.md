# Giao diện merge review synthetic — AP474

Notebook: [`../notebooks/error_review_merge_offline.ipynb`](../notebooks/error_review_merge_offline.ipynb).
Import trực tiếp `build_review_packet` và `merge_reviews`; không triển khai lại quy tắc
merge/audit và không sửa helper AP358 hoặc notebook sampling AP396.

## Run All và kiểm giao diện

Từ root repo, dùng kernel Python của `.venv`:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/error_review_merge_offline.ipynb
.venv/bin/python -m pytest tests/test_error_review_merge.py tests/test_error_review_merge_notebook.py
git diff --check
```

Notebook chạy từ root hoặc `notebooks/`; không đọc/ghi packet thật, không gọi mạng,
không ghi dataset/gold/split. Fixture seed 42, fingerprint SHA-256 của dữ liệu và
packet hash được lưu trong output. Reference gốc giữ toàn bộ `not_reviewed`;
chỉ bản copy mô phỏng mới có `reviewed`. Filter mặc định là `not_reviewed`.

## Cách đọc

- 4 case, 2 submission, 8 hàng; 5 hàng review mô phỏng và 3 draft.
- Bảng tổng hợp theo submission, bảng dài submission × case, bảng case,
  conflict và bảng lọc draft được lưu. Mẫu số coverage/conflict là 4 case
  đã chọn, không phải 8 hàng submission hay toàn bộ dataset.
- Case `0001` chưa review; `0002` có hai comment giống nhau vẫn giữ hai hàng;
  `0003` có comment khác nguyên văn; `0004` giữ draft nhưng không tính nó
  là reviewed hoặc conflict. 3/4 case có review, 1/4 cần đối chiếu.
- `n_reviews` đếm hàng, không đếm người. Cố ý dùng cùng một tên reviewer
  không được xác thực; số người độc lập unknown. Comment khác không chứng minh
  bất đồng toán học, và không tạo gold/ý kiến thắng.
- Hai hoán vị submission được kiểm toàn bộ bảng sau chuẩn hóa cùng các scalar;
  không thay thứ tự case trong packet vì hợp đồng validator hiện tại khóa cả nó.
- Năm negative control phải ném `ValueError` đúng thông báo: sửa source payload,
  sửa source hash, submission ID trùng, reference hash hỏng, và reference khác
  nhưng hợp lệ nội bộ. Cả reference và submissions vẫn bất biến.
- Một figure gồm hai panel coverage/conflict, trục số case bắt đầu 0, có legend,
  mẫu số và tỷ lệ. Test chặn socket khi chạy cell, kiểm parity với helper,
  semantics chart và chạy notebook bằng kernel mới từ output rỗng.

Đây chỉ đóng phần **giao diện và bằng chứng offline** cho week07:18–19.
**Không hoàn thành xem tay 30 under-route / 20 over-route thực tế**, không xác
thực có người thật review, không suy chất lượng toán học từ fixture.
