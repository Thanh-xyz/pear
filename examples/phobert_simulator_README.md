# PhoBERT → simulator: parity offline (AP065)

Chạy tại root repo:

```bash
.venv/bin/python -m examples.phobert_simulator_offline
.venv/bin/python -m pytest tests/test_phobert_simulator_offline.py tests/test_phobert_router.py tests/test_router_simulation.py -q
```

Ví dụ dựng pandas reviewed-wide-join **synthetic theo schema**, không phải dữ liệu
đã được người review. Năm ID chuỗi `0001`–`0005`, một split train, ba correctness
boolean độc lập cùng cost/latency giả. Không đọc dữ liệu thật hay checkpoint;
`logits_fn` và segmenter được inject, không cần torch/transformers/pyvi/network.
Segmenter giả chỉ thay hai cụm văn xuôi; các ký hiệu toán giữ nguyên.

Policy tham chiếu là bảng quyết định tính tay, không dùng `Router.route` hoặc
sigmoid của implementation. Các xác suất không chuẩn hóa tổng 1, không ép đơn
điệu. Với thứ tự năm ID, kết quả kỳ vọng:

| τ | tier index (Local=0, Flash=1, Pro=2) | accuracy giả | cost giả (USD) |
|---|---|---|---|
| 0 | 0,0,0,0,0 | 0.6 | 0.15 |
| 0.5 | 0,1,2,0,1 | 0.8 | 3.75 |
| 0.6 | 1,2,2,0,1 | 0.6 | 5.64 |
| 1 | 2,2,2,2,2 | 0.6 | 15 |

τ=0.5 kiểm equality; hàng 3 fallback Pro khi không tầng nào đạt threshold.
So toàn bộ detail và summary replay với policy tay (trừ tên class router).
Simulator dispatch từng câu, còn test prediction/route theo batch kiểm riêng
batch 1/2/3/8, gồm batch cuối không đủ và thứ tự đầu vào.

`measure_overhead=False`: router overhead và replay-plus-router latency là
null, không phải 0. Saved model latency/cost ở đây là số giả để kiểm chọn đúng
cột; không đo PhoBERT CPU, chất lượng checkpoint, latency triển khai, giá thật
hay billing. Không thay thế đánh giá R2/R3, notebook AP033 hay loader AP037;
checkbox R4 tổng ở week04 vẫn mở cho đến khi có nghiệm thu thật.
