# PhoBERT: đối soát batch hoàn toàn offline (AP244)

Chạy từ repo root, không cần checkpoint hoặc thư viện backend nặng:

```bash
.venv/bin/python -m examples.phobert_batch_accounting_offline
.venv/bin/python -m pytest tests/test_phobert_batch_accounting_offline.py
```

Harness dùng **PhoBERTRouter hiện hành, không sửa backend**, inject logits giả
theo nội dung và clock giả. Năm câu cố định có năm vector logits khác nhau;
sigmoid từng head giữ nguyên ý nghĩa ba xác suất độc lập, không suy nhãn routing.
Mỗi scenario gọi `predict_proba` một lần với cùng năm câu và một router mới.
`word_segment=False`: không chạy tokenizer thật. Không có load checkpoint,
warmup hoặc đo cold-start; không thay thế minh họa cold-start AP229.

Lịch giả: mỗi dispatch tốn `6 + 2 * số_câu_trong_dispatch` ms. Clock chỉ
tiến khi backend giả dispatch, không đọc wall clock hay sleep. Thời gian Python,
sigmoid và tiền xử lý không được mô phỏng. Batch cuối cố ý không đủ cho size 2/4.

| batch_size | kích thước dispatch | dispatch_count | batch_elapsed_ms | throughput_questions_per_s | amortized_ms_per_question |
|---|---|---:|---:|---:|---:|
| 1 | 1,1,1,1,1 | 5 | 40 | 125 | 8 |
| 2 | 2,2,1 | 3 | 28 | 178.5714286 | 5.6 |
| 4 | 4,1 | 2 | 22 | 227.2727273 | 4.4 |

`batch_elapsed_ms` là tổng thời gian giả của **toàn bộ invocation năm câu**,
không phải một dispatch. JSON còn ghi start/end/elapsed của từng dispatch,
câu hỏi và xác suất để kiểm tổng thời gian và thứ tự. Throughput = `5 * 1000 /
batch_elapsed_ms`. Các tốc độ trên chỉ minh họa lịch giả, không phải tăng tốc CPU.

**Không lấy elapsed/5 làm p50 hay p95 latency request.** Đây là chi phí phân bổ
theo câu (nghịch đảo throughput), không phải phân vị từ thời điểm đến/kết thúc
request riêng. Dù batch_size=1, harness vẫn chỉ đo aggregate của invocation;
dispatch backend không được đánh đồng với latency end-to-end của request.
`request_latency_quantiles` và `request_latency_observations` luôn `null`.
Muốn phân vị request phải quan sát riêng từng request, định nghĩa cả queueing,
preprocessing và cold/warm scope; `benchmark_latency_ms` hiện hành là luồng đo
từng câu khác với harness này và không được gọi ở đây.

JSON có `synthetic_only=true`, `model_inference_measured=false`, latency CPU thật
và chi phí `null`. Test cấm network, load checkpoint và import torch/transformers/
onnxruntime/huggingface_hub/pyvi ngay cả trong lần import harness mới.

Phạm vi đóng: **phần minh họa/chuẩn bị đo lường offline của week04:26**.
Không tick toàn ô inference CPU; chưa đánh giá checkpoint thật, latency CPU,
hay simulator đối chiếu R2/R3 ở week04:27. Không sửa pins, threshold, backend
hiện hành hoặc tracking dùng chung. Cần coordinator/reviewer kiểm độc lập trước
khi hợp nhất; số đo thật còn `unknown`.
