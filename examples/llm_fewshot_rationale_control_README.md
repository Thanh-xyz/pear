# AP533 — kiểm soát rationale offline

Harness dùng `build_difficulty_prompt` và `LLMRouter` production, luôn tiêm client giả.
Giữ đúng sáu ví dụ hiện hành (2 dễ/2 vừa/2 khó), question, difficulty, ID và thứ tự.
Ba điều kiện: reason gốc; chuỗi dấu chấm không rỗng nhưng không có nghĩa;
reason xoay vòng một vị trí giữa sáu ví dụ (không đổi vị trí ví dụ).
Mọi trường ngoài reason đều được kiểm chính xác theo từng vị trí.

Đây **không** phải ablation số lượng, thứ tự ví dụ hoặc thành phần mức khó.
Nguồn câu ví dụ là snapshot trong production, không phải sáu câu mới tổng hợp.
Hai query kiểm đường chạy và mọi response đều **synthetic / not_reviewed**;
không có gold được chứng nhận. Không tải model, đọc key hoặc gọi mạng.

```bash
.venv/bin/python examples/llm_fewshot_rationale_control_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP533/result.json
.venv/bin/python -m pytest tests/test_llm_fewshot_rationale_control_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/llm_fewshot_rationale_control_offline.ipynb --output llm_fewshot_rationale_control_offline.ipynb --ExecutePreprocessor.timeout=180
```

Notebook dùng cùng logic, hiển thị bảng bất biến trường và hash prompt tách khỏi
bảng response fixture. JSON CLI lưu prompt đầy đủ, SHA-256 UTF-8, before/after
từng trường, snapshot ví dụ, hash source và fixture. Seed 533 chỉ là mã định danh;
không lấy mẫu ngẫu nhiên. Không ghi artifact từ notebook để Run All không có side effect.

Fixture valid và malformed được khóa theo query, giống nhau ở mọi điều kiện.
Các kết quả parsing/tier chỉ kiểm plumbing, **không** chứng minh judge nhạy hay
không nhạy với rationale. Không báo accuracy, không chọn router, không đóng ô
chạy validation/đo overhead. Token, latency và giá thật đều unknown/null.
Độ dài rationale không được cân bằng: kiểm soát này cô lập trường thay đổi,
không nhận dạng tác động ngữ nghĩa tách khỏi độ dài nếu sau này chạy live.

Chỉ đề xuất đóng tiểu mục bằng chứng kiểm soát nội dung rationale prompt OFFLINE
của R5 sau review độc lập; coordinator cập nhật checklist chung.
