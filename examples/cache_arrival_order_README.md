# AP190 — Request arrival order (offline)

Chạy từ repo root:

```bash
.venv/bin/python -m examples.cache_arrival_order_offline
.venv/bin/python -m pytest tests/test_cache_arrival_order_offline.py
```

Ví dụ dùng `ProxyPipeline` và `SemanticCache` thật. `ObservedCache` chỉ ghi lại
kết quả `super().get()` của đúng lookup do pipeline thực hiện, không lookup phụ,
không thay thuật toán. Chỉ pipeline tự `put` sau miss; không nạp distractor thủ công.
Mỗi cặp thứ tự/bật-tắt cache có pipeline, router, cache và client giả mới hoàn toàn.
Không dùng store/file dữ liệu, model, encoder tải xuống hoặc API. Guard chặn socket
và default model client trong toàn bộ replay.

## Fixture cố định trước replay

Bốn request ID: `sum`, `repeat` (cùng nguyên văn), `paraphrase` (cộng cùng số),
`product` (nhân cùng số). Gold cộng là `5`, nhân là `6`. Lịch solver theo nguyên văn
câu hỏi luôn trả gold, không phụ thuộc vị trí. Encoder synthetic ánh xạ tổng,
paraphrase, tích vào các góc -20°, 0°, +20°. Ngưỡng cố định **0.90**, number guard
bật. Cosine giữa bridge và mỗi đầu khoảng 0.940; giữa hai đầu khoảng 0.766.
Không có tie, không sweep hay điều chỉnh threshold theo kết quả. Đây không phải
khuyến nghị ngưỡng triển khai.

| Thứ tự | Request ID theo thứ tự | Hit | Miss/call solver | Hit rate | Đáp án đúng |
|---|---|---:|---:|---:|---:|
| sum_first | sum, repeat, paraphrase, product | 2 | 2 | 50% | 4/4 |
| bridge_first | paraphrase, sum, repeat, product | 3 | 1 | 75% | 3/4 |
| product_first | product, paraphrase, sum, repeat | 2 | 2 | 50% | 3/4 |

Tắt cache: cả ba thứ tự đều 0 hit, 4 miss, 4 call và 4/4 đúng; ghép ID bất biến.
Ở `bridge_first`, product lấy nhầm entry paraphrase. Ở `product_first`, paraphrase
lấy nhầm entry product; tại `sum_first` nó lấy đúng entry sum. Number guard không
chứng minh cùng phép toán. Hit không tự động là hit đúng. Request repeat có thể
semantic-hit thay vì exact-hit nếu nguyên văn sum trước đó cũng chỉ hit và không
được chèn vào cache.

## Bảng và đối soát

CLI in bảng pandas **ghép theo ID**, kèm JSON đầy đủ: cached, tier, answer/gold,
source_entry_id, match_type, entry_correct, answer_correct, solver_calls và vị trí
gốc. Source ID lấy từ câu hỏi của entry lookup thật, ánh xạ tới request đã thực sự
miss/chèn entry trong run đó; không suy provenance từ đáp án giống nhau.
`entry_correct` so sánh phép toán fixture nguồn/đích, `answer_correct` so sánh gold
riêng; miss không có entry nên `entry_correct=null`. Ledger chứa mỗi generate
thực và ID request, câu hỏi, đáp án, hash prompt. Mỗi request miss có đúng một
call flash; request = hit + miss, call = miss; khi tắt cache không có lookup/put.
Warm-up là chính các request đầu trong cùng tập, **không bị loại khỏi mẫu số**.

Harness này đóng phần kiểm tích hợp pipeline/cache của **week06 dòng 22**, đồng
thời minh họa cosine và hit đúng/sai tại **week05 dòng 55–56** trong phạm vi
synthetic, không thay nghiệm thu coordinator hoặc chất lượng cache thực tế.
Không đổi code cache/pipeline, geometry/upsert/isolation, không gọi benchmark
test-once. Không diễn giải thời gian chạy Python thành latency model. Giá provider,
usage và latency model thật đều `null`/unknown. Chỉ là kiểm harness offline với
fixture cố tình có bridge không bắc cầu, không ước lượng độ chính xác production.
