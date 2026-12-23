# AP400 — cosine cần vector có hướng (offline)

Cosine không xác định khi một vector bằng zero. `SemanticCache.put` từ chối
embedding toàn zero (kể cả signed zero, explicit hoặc do encoder trả về) bằng
`ValueError` trước khi công bố entry/matrix/index mới; upsert lỗi giữ payload cũ.
Semantic `get` cũng từ chối zero, kể cả threshold bằng 0: không biến cosine không
xác định thành hit giả. Explicit vector được kiểm cả khi chưa có semantic row;
encoder vẫn lazy khi không có row để so. Lỗi vector không tăng hits/misses.

Exact lookup là đường độc lập: không cần embedding, không gọi encoder, bỏ qua
embedding được truyền khi đã exact hit. Entry exact-only vẫn hợp lệ.
Chuẩn hóa chia max-absolute-coordinate trong float64 trước khi lấy norm, không
kiểm zero bằng bình phương tọa độ hoặc epsilon. Vì vậy vector finite rất nhỏ
(kể cả subnormal) và rất lớn vẫn có hướng. Nếu đầu vào đã underflow thành zero
trước khi vào cache thì cache không thể khôi phục hướng đó; nó từ chối vector.
Vector chuẩn hóa được lưu float32, nên so cosine có sai số làm tròn.

## Ánh xạ bằng chứng

- `docs/templates/weeks/week05.md:55`: phần hợp đồng cosine/θ —
  `tests/test_cache_zero_norm.py`: atomic insert/upsert, explicit/encoder zero,
  threshold=0, exact bypass và 16 cặp scale cực trị khác zero.
- `tests/test_cache_consistency.py`: cập nhật kỳ vọng zero cũ sang ValueError;
  giữ kiểm ownership và tính nhất quán snapshot.
- `week05.md:56–58`: hit đúng/sai trên cặp thật và latency thật **vẫn mở**.
  Fixture chỉ chứng minh hợp đồng số học offline, không chứng minh embedding
  nhận biết tương đương toán học hoặc hiệu quả cache triển khai. Không đổi θ.

Chạy các test trong brief và `tests/test_cache_consistency.py` bằng
`.venv/bin/python -m pytest`; báo cáo thực chạy và hash nằm tại
`data/processed/autopilot/20261222-sol2/artifacts/AP400/`.
