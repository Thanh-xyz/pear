# AP571 — hồi quy biến hình Verify diagnostics (offline)

Chạy từ root repo:

```bash
.venv/bin/python -m pytest tests/test_verify_diagnostics_metamorphic.py -q
```

Fixture chỉ gồm outcome synthetic, được xác thực bằng public evaluator
`summarize_chain_logs` trước khi gọi `summarize_verify_diagnostics`.
Không dùng private helper, không đọc nhãn thật, không gọi API/judge.
318 outcome thuộc 27 nhóm split/config/mode: 24 nhóm đầy đủ (13 outcome/nhóm)
và ba nhóm biên (chỉ accepted, chỉ rejected, không comparable).

Kiểm độc lập coverage bốn bucket và bốn ô 2×2; error có verdict còn sót
không được vào bảng. Tám seed kiểm bất biến hoán vị và không mutation.
Ba cách chia (xen kẽ, liên tiếp có phần rỗng, theo config) kiểm cộng được
các số đếm theo khóa split/config/mode; rate dựng lại bằng tử/mẫu đã cộng.
Một phản ví dụ mẫu số lệch khẳng định pooled rate 3/4 khác trung bình 1/2.
Mẫu số rỗng phải trả `None`, không phải rate 0.

C2/C2-mix giữ `final_solve_output`; C3/C3-mix giữ `final_tutor_output`.
Correctness cuối Tutor không chứng minh correctness Solve; kết quả cuối
không đánh giá từng vòng Verify hoặc từng lần thử Solve.

## Liên hệ checklist week05 (chỉ bằng chứng hồi quy)

- [week05:30](../docs/templates/weeks/week05.md#L30): hợp đồng verdict
  Verify và quay lại Solve khi bác bỏ; test chỉ đối soát verdict đã log.
- [week05:38](../docs/templates/weeks/week05.md#L38): đọc trace 20 câu để
  phát hiện chấp nhận sai; **chưa thực hiện**, synthetic không đóng ô này.
- [week05:44](../docs/templates/weeks/week05.md#L44): bảng accuracy/cost/
  latency/số vòng; test chỉ chứng minh bảo toàn số đếm chẩn đoán và mẫu số,
  không cung cấp benchmark thực hoặc đo chi phí/latency.
- [week05:51](../docs/templates/weeks/week05.md#L51): so đồng thuận Tutor;
  **chưa đánh giá Tutor thật**, không thay thế human/judge agreement.

Đây là bằng chứng kiểm hồi quy offline của phần chẩn đoán, không nghiệm thu
chất lượng model. Production và định nghĩa metric không thay đổi.
