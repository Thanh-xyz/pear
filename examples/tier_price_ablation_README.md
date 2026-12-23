# Hai/ba tầng và Pro giảm giá 50% — ví dụ offline synthetic

Từ root repo (không cần key, mạng hoặc checkpoint):

```bash
.venv/bin/python -m examples.tier_price_ablation_offline
.venv/bin/python -m pytest tests/test_tier_price_ablation_example.py tests/test_ablation.py
```

Module chỉ in JSON ra stdout khi chạy CLI; import không chạy phân tích hay ghi
artifact. Muốn lưu, redirect stdout tới **file mới** do bạn chọn. Output chứa seed
42 (fixture cố định, không dùng RNG), SHA-256 fixture, toàn bộ fixture và tham số.
Hash là SHA-256 UTF-8 của `json.dumps(fixture, sort_keys=True,
separators=(",", ":"), allow_nan=False)`. Hai hàng train chỉ minh họa tách nhóm,
không dùng để fit; bốn hàng val thuộc bốn nhóm khác hoàn toàn. Không có test split,
không đọc nhãn/artifact held-out, không tune test hay mở lại replay/test-once.

## Tính tay

Gọi L/F/P là local/Flash/Pro. Cost mỗi hàng là L=0, F=3, P=4 **USD giả lập**,
không phải giá nhà cung cấp. Local đúng hai hàng đầu; Flash và Pro đúng cả bốn.
Điểm L là `[.8,.8,.1,.1]`, F đều `.6`, P đều `.9` (cột P không quyết định
fallback). Helper dùng `>= tau`: ưu tiên L nếu đạt, rồi F, còn lại P; bỏ L khi
chạy hai tầng. Chi phí là **tầng được chọn**, không cộng các bước cascade.

| tau | Ba tầng | accuracy | cost | Hai tầng | accuracy | cost | tiết kiệm nhờ L |
|---|---|---:|---:|---|---:|---:|---:|
| 0 | LLLL | 2/4 | 0 | FFFF | 4/4 | 12 | 12 (100%) |
| .5 | LLFF | 4/4 | 6 | FFFF | 4/4 | 12 | 6 (50%) |
| .7 | LLPP | 4/4 | 8 | PPPP | 4/4 | 16 | 8 (50%) |
| 1 | PPPP | 4/4 | 16 | PPPP | 4/4 | 16 | 0 (0%) |

So sánh từng tau cùng grid, không phải tự tối ưu riêng policy hai tầng. Tại .5,
bỏ local tăng cost từ 6 lên 12 mà accuracy vẫn 1. Target = .95 × accuracy
all-Pro = .95; tau=0 không khả thi. Trên **val synthetic** và grid hữu hạn:

| Hệ số giá P | cost tại tau .5 / .7 / 1 | tau tối ưu | accuracy | B2 all-Pro | cost/B2 |
|---|---|---|---|---|---|
| 1 | 6 / 8 / 16 | .5 | 1 | 16 | .375 |
| .5 | 6 / 4 / 8 | .7 | 1 | 8 | .5 |

Chỉ `run_tier_count_ablation` và `run_price_sensitivity_ablation` trong
[`eval/ablation.py`](../eval/ablation.py) thực hiện replay/chọn policy, không có
evaluator mới. Nếu hòa, helper ưu tiên accuracy cao rồi tau thấp.

## Unknown, infeasible, undefined

`edge_cases` hiển thị bằng JSON `null`, **không thay bằng 0**:

- Giá L được chọn chưa biết: có ứng viên khả thi không rõ cost nên không chứng
  nhận tối ưu (`optimal_tau`, cost, accuracy của optimum đều null).
- Giá P baseline chưa biết: B2 cost và optimum null.
- Grid chỉ có tau=0: accuracy .5 < .95 nên không có nghiệm khả thi, optimum null.
- Tất cả giá bằng 0: nghiệm tau=.5 vẫn hợp lệ (accuracy=1, cost=0), nhưng
  `cost_ratio_vs_b2` và phần trăm tiết kiệm null vì mẫu số 0. Không bịa một tỉ lệ.

Đây là kiểm chứng phương pháp offline cho week07 mục số tầng/giá, **không phải
kết quả nghiên cứu** hay bằng chứng hoàn tất đánh giá thật. Không đổi production
config, giá hoặc threshold; không benchmark, gọi live API, fitting hay test-once.
