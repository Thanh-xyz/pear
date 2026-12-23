# AP222 — Quota review khác tỷ lệ lỗi router

Ví dụ hoàn toàn synthetic/offline, tái dùng `build_review_packet` và
`summarize_review_completion`; không gọi model hay đọc dataset thật.

```bash
.venv/bin/python -m examples.error_review_selection_bias_offline --out /tmp/opencode/ap222-example
.venv/bin/python -m pytest tests/test_error_review_selection_bias_offline.py -q
```

Thư mục output phải chưa tồn tại. Mỗi scenario xuất riêng `population.json`
và `selected.json`, packet gốc cùng các bảng completion. Mỗi dòng tỷ lệ ghi
`scope`, `numerator`, `denominator`, `denominator_scope` và `rate` (fraction,
không phải phần trăm). Mẫu số rỗng ghi null, không giả thành 0.

| Scenario | Population under / valid | Population over / valid | Selected under / selected | Selected over / selected |
|---|---:|---:|---:|---:|
| under_heavy | 720/1000 = 72% | 80/1000 = 8% | 30/50 = 60% | 20/50 = 40% |
| over_heavy | 80/1000 = 8% | 720/1000 = 72% | 30/50 = 60% | 20/50 = 40% |
| shortage | 7/20 = 35% | 3/20 = 15% | 7/10 = 70% | 3/10 = 30% |

Hai population đầu có 180 exact, 20 label3 và 10 unknown: valid=1000,
input=1010. Label3 giữ nguyên nhóm riêng, không gộp under/over; unknown
không nằm trong mẫu số valid, tỷ lệ unknown dùng input. Tỷ lệ lỗi under+over
là 800/1000; tỷ trọng under **trong riêng lỗi under+over** là 720/800 hoặc
80/800. Cả hai đều khác 30/50 trong packet quota. Thay tỷ trọng population
không thay quota, nên packet vẫn 60%/40% dù tỷ lệ population đảo chiều.

Shortage giữ requested 30/20, available=selected 7/3, shortfall 23/17.
Không dùng requested=50 làm mẫu số của selected thực=10. Source thiếu được
giữ trong packet, bảng completion gom vào `<unknown>`; bảng nguồn chỉ mô tả
selected cases, không phục hồi nguồn chưa lấy mẫu hoặc suy tỷ trọng population.

**Không dùng phân bố selected làm tỷ lệ lỗi toàn tập.** Population rates chỉ
đến từ toàn bộ prediction/label hợp lệ của population tương ứng, không từ
packet quota; confusion matrix test phải tính trên test đã được phép đánh giá,
không trên 50 selected cases. Ví dụ này không chạy test thật, không thay
confusion matrix hay review tay week07:18–19.

Mọi case vẫn `not_reviewed`, reviewer/comment ban đầu rỗng. Hàm phân tích
không sửa input/packet; kiểm completion dùng bản sao. Comment không được
phân tích để gán reviewed/human_reviewed hoặc ước lượng sai lệch không quan sát.
Seed cố định 42 chỉ để tái lập packet, không so/chọn seed hay phân tầng nguồn.
Hash packet kiểm toàn vẹn, không chứng nhận người review hay chất lượng gold.
