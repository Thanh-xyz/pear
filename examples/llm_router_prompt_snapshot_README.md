# R5 prompt snapshot — AP366 (offline)

Phần này chỉ đóng **hợp đồng prompt offline** của week04:31; chưa đóng chạy
validation thật hoặc xác nhận chất lượng routing. Không gọi API/live, không thu nhãn.

`LLMRouter` kiểm tra và lưu tuple các mapping chỉ đọc, độc lập với mapping/list
examples của caller. Snapshot chỉ gồm `question`, `difficulty`, `reason`;
không sao chép hay render `gold`, `answer`, `solution` và metadata khác.
Sửa/xóa/thay thế dữ liệu caller sau khởi tạo không đổi prompt của router.

Cả constructor và `build_difficulty_prompt` trực tiếp từ chối example thiếu/sai:
question và reason phải là chuỗi không trắng; difficulty là Python int 1–5,
không nhận bool. Lỗi đầu vào là `ValueError` trước client factory/generate.
Builder cũng kiểm query là chuỗi không trắng. Kiểm `.strip()` chỉ để xác thực,
không sửa nội dung: giữ khoảng trắng, LaTeX và placeholder literal.

API tổng quát vẫn chấp nhận zero-shot `examples=()` và số lượng tùy chọn,
kể cả iterable một lượt. Không ép sáu ví dụ hoặc phân bố độ khó ở runtime.
AP054 vẫn chịu trách nhiệm provenance/train-only; AP188/AP201 là ablation riêng.
Nhãn, threshold, parser và telemetry không thay đổi trong AP366.

Kiểm offline bằng fake client:

```bash
.venv/bin/python -m pytest tests/test_llm_router.py tests/test_llm_router_examples.py tests/test_llm_router_prompt_snapshot.py tests/test_llm_fewshot_count_offline.py tests/test_llm_fewshot_order_offline.py
git diff --check
```

Test mới bao phủ snapshot trước/sau mutation, trường thiếu/sai, spy không dispatch,
builder trực tiếp, literals, không rò gold/answer/solution và 0/1/2/6/7 shots.
Usage/cost API và hiệu quả val thật: **unknown**, chưa đo ở tác vụ offline này.
