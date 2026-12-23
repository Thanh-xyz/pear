# Difficulty agreement khác tỷ lệ đổi tầng (AP525, offline)

Chạy từ root repo, không cần key, client hoặc model:

```bash
.venv/bin/python -m examples.llm_difficulty_route_disagreement_offline
.venv/bin/python -m pytest tests/test_llm_difficulty_route_disagreement_offline.py -q
```

Ba bảng synthetic bất biến, khóa theo sáu ID `s01`–`s06`, tạo hai cặp
reference/candidate. Cả hai cặp dùng cùng reference `[1,2,3,4,5,3]`:

| Candidate theo ID | Exact agreement | Ordinal MAE | Tỷ lệ đổi tầng |
|---|---:|---:|---:|
| within_tier `[2,2,3,5,5,3]` | 4/6 | 2/6 | 0/6 |
| across_boundary `[1,3,4,4,5,3]` | 4/6 | 2/6 | 2/6 |

Các fixture được viết trước phân tích, không lựa chọn từ output model. Ví dụ
1→2 (`s01`) và 4→5 (`s04`) không đổi tầng; 2→3 (`s02`) và 3→4 (`s03`)
đổi tầng. Mỗi sai khác này đều có độ lệch difficulty tuyệt đối bằng 1.
Vì vậy exact agreement và MAE giống nhau không xác định được tỷ lệ đổi tầng.

## Hợp đồng pandas và mẫu số

`compare_difficulties(reference, candidate)` nhận hai DataFrame có `id` chuỗi
không rỗng và `difficulty` số nguyên 1–5. Join one-to-one đầy đủ theo ID,
không join vị trí; kết quả sắp ID nên hoán vị dòng không đổi kết quả.
Thiếu cột, ID thiếu/thừa, ID trùng/rỗng, bảng rỗng, difficulty thiếu, bool,
float, chuỗi, ngoài miền hoặc parse failure đều bị báo `ValueError`.
Không loại dòng âm thầm để làm đẹp mẫu số; không có fallback cho đầu vào lỗi.

- `n_ids`: số ID đã ghép đầy đủ (6 trong mỗi cặp).
- Exact agreement: số ID có hai difficulty bằng nhau / `n_ids`.
- Ordinal MAE: tổng `abs(candidate-reference)` / `n_ids`; đây là đơn vị
  difficulty, không phải tỷ lệ sai tầng và không áp dụng trọng số chi phí.
- Tier-change rate: số ID có tầng ánh xạ khác nhau / `n_ids`.
- Hai ma trận là **số đếm**, hàng reference, cột candidate. Ma trận difficulty
  đủ 5×5, ma trận tầng đủ 3×3 (`local`, `flash`, `pro`); tổng mỗi ma trận
  bằng `n_ids`, không chuẩn hóa hàng. Bảng paired cung cấp nhân chứng từng ID.
- Summary in cả tử số và mẫu số riêng cho từng metric.

Dùng trực tiếp `src.routers.llm_router.difficulty_to_tier`: 1–2 → local,
3 → flash, 4–5 → pro; không sửa prompt, threshold, router hoặc chính sách.
Validation diễn ra **trước** mapping vì helper production có fallback Pro
cho difficulty không hợp lệ; fallback ấy không phải difficulty/tầng hợp lệ
để đo agreement. Không khởi tạo `LLMRouter` hoặc client, không gọi inference.
Test chặn network socket và client factory.

## Giới hạn diễn giải

Agreement với difficulty synthetic **không phải correctness**, **không phải
accuracy routing theo nhãn thật**, và **không phải đánh giá judge chính thức**.
Difficulty tham chiếu không phải gold routing, không đo được tầng tối thiểu
giải đúng. Đây chỉ là đối chứng phương pháp cho LLM-as-router và phần giải
thích báo cáo tuần 8, khác repeatability/paraphrase hay AUC/score liên tục.
Không suy ra chất lượng trên val, không đóng checklist chạy val/chi phí/latency
của week04. Cost, latency, token usage và hiệu năng thực đều `unknown`.
