# PhoBERT cold-start — bằng chứng offline AP229

Chạy tại gốc repo (không checkpoint, không tải model/thư viện model):

```bash
mkdir -p /tmp/opencode/ap229-empty
.venv/bin/python -m examples.phobert_cold_start_offline \
  --fixture-dir /tmp/opencode/ap229-empty \
  --output /tmp/opencode/ap229-result.json
.venv/bin/python -m pytest tests/test_phobert_cold_start_offline.py
```

Thư mục fixture phải tồn tại và rỗng. Ví dụ dùng **PhoBERTRouter thật**, thay riêng
`_load_pytorch_logits_fn` bằng loader có bộ đếm, trả logits giả; không thay
`_load_local_checkpoint`, `predict_proba` hay logic benchmark production. Wrapper
quan sát prediction vẫn gọi method thật. Không sửa router hay định nghĩa nhãn.
Đồng hồ giả thay `src.routers.phobert.perf_counter` trong context được khôi phục.
Đây không phải so sánh backend AP071/AP152 hay fault-injection AP175.

## Phân rã (ms tổng hợp, không phải ms CPU thực)

Hai kịch bản `warmup=0` và `warmup=2` đều tách request đầu trước benchmark:

| Thành phần | Lịch cố định |
| --- | --- |
| Nạp lần đầu | 120 |
| Logits request đầu | 17 |
| First-request end-to-end | 137 = 120 + 17 |
| Warmup bổ sung bị loại | không có hoặc 11, 9 |
| Steady-state 5 requests | 8, 12, 6, 10, 14 |
| Steady p50 / p95 | 10 / 13.6 (linear percentile) |
| Dùng lại instance, 3 requests | 7, 9, 11; không nạp lại |
| Instance mới, request đầu | 137; nạp lại đúng 1 lần |

Mỗi instance gọi loader đúng một lần. Tổng lịch cả hai instance là 351 ms
(`warmup=0`) hoặc 371 ms (`warmup=2`). Constructor không có chi phí được gán;
không được diễn giải là constructor Python thực mất 0 ms. Cold-start ở đây là
chi phí **lazy initialization trên request đầu**, không phải import/process startup.
Không gán lại loader cost cho instance đã dùng. `warmup=0` chỉ có nghĩa không thêm
warmup sau request đầu đã tách; benchmark trên instance hoàn toàn mới với warmup=0
vẫn có thể chứa cold-start, và ví dụ không tuyên bố production tự loại phần đó.

JSON có `synthetic_only`, lịch/hash SHA-256 canonical JSON, trace request/load,
probabilities, warmup tách riêng và percentile từ benchmark thật. Test đối chiếu
oracle percentile Python độc lập (không dùng numpy percentile), chặn socket/DNS
và import model libraries; artifact test chỉ ghi vào `tmp_path`. Không sleep,
không ngưỡng tốc độ theo wall-clock CI. Chi phí tiền và latency checkpoint là null.

## Phạm vi ô inference CPU/latency tuần 4

Bằng chứng này chỉ bổ sung **hợp đồng đo và phân rã cold-start/warmup/steady-state**
offline cho ô inference CPU/latency tuần 4; **không hoàn tất ô đo latency CPU/câu**.
Vẫn chờ checkpoint/tokenizer thật được xuất từ Kaggle và đưa về repo đúng hợp đồng,
đo trên CPU với cấu hình máy, batch, preprocessing, warmup và số mẫu công bố rõ.
Checkpoint hiện chỉ smoke diagnostic; latency model thật vẫn **unknown**. Không
suy accuracy, throughput, parity backend, simulator R2/R3 hoặc tốc độ từ số giả.
