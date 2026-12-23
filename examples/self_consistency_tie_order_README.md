# AP186 — Thứ tự phiếu và hợp đồng self-consistency (offline)

Chạy từ gốc repo:

```bash
.venv/bin/python -m examples.self_consistency_tie_order_offline
.venv/bin/python -m pytest tests/test_self_consistency_tie_order_offline.py tests/test_cascade_router.py
```

Ví dụ gọi trực tiếp `majority_consensus` và
`run_self_consistency_cascade` trong [production](../src/routers/cascade.py),
chỉ cấp lịch generate giả; không sao chép thuật toán, không gọi client/network.
Import không chạy ví dụ. `run_example()` trả bảng pandas, fixture/hash và trace.
Liệt kê xác định mọi hoán vị **phân biệt** (không cần seed), mỗi hàng dùng lịch mới.
Các chuỗi `11`, `22`, `33`, `99` là đáp án giả, không phải nhãn routing.

| Bộ phiếu local | k / min_votes | Số thứ tự | Kết quả theo hợp đồng hiện hành |
|---|---|---|---|
| 11,11,22 | 3 / 2 | 3 | Luôn 11, local, 3 call |
| 11,11,11,22 | 4 / 2 | 4 | Luôn 11, local, 4 call |
| 11,11,22,22 | 4 / 2 | 6 | 3 thứ tự chọn 11, 3 chọn 22; local, 4 call |
| 11,22,33 | 3 / 2 | 6 | Local không consensus; flash trả 99 lặp 3 lần, tổng 6 call |

## Ý nghĩa và giới hạn hợp đồng

- Với đáp án đứng đầu duy nhất đạt ngưỡng, hoán vị không đổi đáp án/tầng
  trong lịch kiểm soát này. Không suy bất biến với tập response ngẫu nhiên khác.
- Khi hai đáp án cùng có số phiếu cao nhất và đạt `min_votes`, production
  chọn đáp án **xuất hiện đầu tiên** sau trích xuất/chuẩn hóa. Không phải đáp án
  đầu tiên đạt ngưỡng: thứ tự `11,22,22,11` vẫn chọn `11`.
  Cấu hình k=4/min_votes=2 là hòa 2–2, không phải đa số tuyệt đối.
- k=3/min_votes=2 không thể có hai đáp án khác nhau cùng đạt ngưỡng:
  cần ít nhất 2+2=4 phiếu, nhưng chỉ có 3. Test vét cạn 64 bộ ba từ
  ba đáp án và phiếu rỗng, kể cả hai thứ tự của mọi hòa 2–2 ở k=4.
- Cascade lấy đủ k response của mỗi tầng được gọi, không dừng sớm ở phiếu
  thứ hai. Nếu local không đủ ngưỡng thì chuyển flash. Ví dụ này không dùng
  fallback pro; production khi hết cả ba tầng vẫn giữ response pro cuối,
  không nên gọi fallback ấy là consensus hay correctness.
- Bảng ghi bộ phiếu local, thứ tự local, k, min_votes, consensus local,
  đáp án cuối, tầng cuối và số call cộng dồn. Chi phí/latency không có metadata
  nên giữ `None`/unknown, không bịa số đo; không lặp phân tích ngân sách AP102.
- **Consensus không phải correctness.** Không có gold hay đánh giá độc lập;
  correctness của mọi hàng là unknown. Không chứng nhận chất lượng hay hiệu quả
  cascade thật, độ chính xác, latency live, hoặc toàn bộ week04:39.

Đây là minh bạch hóa **hợp đồng hiện hành**, không phải đề xuất âm thầm sửa
policy. Không đổi default k=3/min_votes=2, threshold, tie policy hay production.
Nếu muốn hòa phiếu phải chuyển tầng, abstain, hay dùng tie-break khác, cần
quyết định policy riêng của coordinator/người dùng và kiểm hồi quy riêng.
