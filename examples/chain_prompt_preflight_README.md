# Chain prompt preflight (AP370, offline)

`run_chain` đọc toàn bộ file prompt bắt buộc trước lần tạo client đầu tiên:

- C2/C2-mix: `analyze.txt`, `solve.txt`, `verify.txt`; không cần `tutor.txt`.
- C3/C3-mix: cả bốn file, kể cả khi Analyze/Verify sau đó có thể thất bại.
- C0/C1: dùng prompt inline, không đọc các file trên.

File thiếu, không đọc được hoặc UTF-8 lỗi sẽ phát sinh exception local trước
mọi `client_factory`/`generate`. Không biến lỗi file thành lỗi model hoặc nhãn routing.
Chuỗi prompt được giữ riêng trong từng invocation và dùng lại cho mọi retry
Solve/Verify cùng Tutor; thay đổi/xóa file sau Analyze không đổi invocation đang chạy.
Invocation tiếp theo đọc lại file, nhận nội dung mới hoặc báo lỗi local.

Đây chỉ là kiểm file local, **không phải kiểm đúng toán hoặc bảo đảm output model**.
Không bảo đảm snapshot filesystem nguyên tử khi file bị sửa đồng thời ngay trong
giai đoạn đọc preflight; khi triển khai nên cập nhật bộ prompt ngoài invocation.
Không sửa parser JSON/LaTeX, literal placeholder AP153, tầng model hoặc cấu hình chain.

Kiểm bằng client giả và thư mục tạm, không cần key/API:

```bash
.venv/bin/python -m pytest tests/test_chain_prompt_preflight.py tests/test_chain_prompt_literals.py tests/test_chains.py tests/test_chain_invocation_isolation.py
```

Kết quả chỉ bổ sung tiêu chí offline week05 dòng 28–31, không đóng nghiệm thu
20 câu thật hoặc các ô chạy dữ liệu thật dòng 38–51. Lượt sửa cổng kiểm đã
cập nhật tier giả trong test sang tên tier hợp lệ (vẫn chỉ dùng client giả);
suite bốn file đạt 281 pass. Log baseline và lượt sửa được giữ trong artifact AP370.
