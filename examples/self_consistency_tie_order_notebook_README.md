# AP438 — Notebook chính sách hòa self-consistency (offline)

Mở [notebook](../notebooks/self_consistency_tie_order_offline.ipynb). Giao diện gọi
`examples.self_consistency_tie_order_offline.run_example()` hiện có; không sửa harness,
`majority_consensus`, cascade, default min_votes, threshold hoặc nhãn.

Từ gốc repo:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/self_consistency_tie_order_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_self_consistency_tie_order_notebook.py -q
```

## Bảng và bộ lọc

- Bốn scenario, tổng 19 hoán vị phân biệt: 3/4/6/6. Bảng tổng hợp báo số
  đáp án khác nhau, số order chuyển tầng, tổng biên chuyển tầng và calls_count
  min/max/total. Calls là số lời gọi synthetic, không phải chi phí đo được.
- Đổi `selected_scenario` rồi chạy lại cell bộ lọc; dùng
  `inspect_orders(scenario, row_id)` để lấy một nhân chứng và toàn trace tương ứng.
  Scenario/row_id không hợp lệ báo lỗi; không trộn trace khác hàng.
- Unique-majority k3/k4 giữ đáp án `11` và tầng local. Hòa k4 có 3/6 order
  chọn `11`, 3/6 chọn `22`, vẫn local theo chính sách first-seen hiện hành.
  Below-threshold có 6/6 order sang flash, mỗi order 6 calls.
- Biểu đồ đối chiếu phân bố đáp án và calls/order; trục đếm bắt đầu 0,
  legend và mẫu số rõ. Fixture/hash nguồn và production được hiển thị.

## Giới hạn

Fixture synthetic, vét cạn xác định, không RNG/seed; các order phụ thuộc nhau,
không là mẫu độc lập. Consensus không phải correctness; không có gold/review
độc lập và mọi hàng mặc định `not_reviewed`. Cost USD, latency giây và usage
thiếu vẫn null/unknown. Không suy accuracy, cost hoặc latency production từ
call count. k4/min_votes2 là chẩn đoán hòa, không phải yêu cầu đa số tuyệt đối
hay thay thế k3/ít nhất 2 phiếu tuần 4. Chỉ hoàn tất giao diện notebook offline;
nghiệm thu thực dữ liệu/API vẫn pending. Không gọi API model hoặc đọc secret.

Test đối chiếu output Run All với harness hiện tại, hash, bốn scenario,
bảng tổng hợp, từng row_id/trace, bộ lọc lỗi, cảnh báo và figure đã lưu.
