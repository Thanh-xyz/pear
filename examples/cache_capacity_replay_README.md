# AP333 — replay capacity / eviction offline

Chạy từ root repo (không key, không mạng):

```bash
.venv/bin/python -m examples.cache_capacity_replay_offline
.venv/bin/python -m pytest tests/test_cache_capacity_replay_offline.py -q
```

Đây là mở rộng **offline** cho `docs/templates/weeks/week05.md:55,58`
(semantic cache chọn cosine lớn nhất và latency hit/miss). Không thay bằng chứng
đo cache thật, không tick ô latency tuần 5, không sửa production cache, ledger,
threshold hoặc khuyến nghị chính sách triển khai.

## Thiết kế kiểm soát

- Mỗi cấu hình có cache rỗng, encoder one-hot và client giả trả gold cố định.
  Ba câu khác nhau có cosine 0 nhưng cùng chữ số; tách hoàn toàn tác động
  capacity khỏi semantic collision. Lookup vẫn chạy `SemanticCache.get()` thật,
  giữ threshold mặc định 0.95 và number guard. Fixture này không chứng minh
  chất lượng embedding thật hoặc độ đúng semantic hit.
- Wrapper chỉ trong ví dụ: capacity là `int` dương, từ chối bool. FIFO giữ thứ tự
  chèn; LRU cập nhật thứ tự khi hit. Khi cần eviction, xây lại cache bằng API
  public `put()` từ các entry sống sót; không chạm thuộc tính private production.
  Counter của cache tái tạo không được dùng làm tổng; event log là nguồn tổng hợp.
- `AAABBBCCC` và `ABCABCABC` cùng 9 request, mỗi câu 3 lần. Reuse distance là
  số ID **khác nhau** giữa hai lần xuất hiện; lần đầu là null/compulsory.
  Capacity 2: lịch gần có 6 hit, lịch xa có 0 hit cho cả hai policy.
  Capacity 3: cả hai có đúng 3 compulsory miss, không eviction.
- Witness `ABACAB`, capacity 2: FIFO 1 hit, LRU 2 hit. Test reference dùng list
  độc lập so từng event (hit, eviction, trạng thái resident, reuse distance),
  thêm toàn bộ 81 chuỗi độ dài 4 trên A/B/C cho mỗi capacity/policy.

## Bảng / đơn vị / giới hạn

CLI in bảng 18 cell và JSON có từng event, fixture SHA-256, requests, hits,
misses, evictions, capacity, policy, solver calls, compulsory/noncompulsory
misses và correctness **quan sát trên gold synthetic**.

`latency_*_modeled_ms` là **mô hình**, không phải wall-clock đo thật:
lookup 1 ms/request; solver 20 ms/miss; insertion 0.5 ms/miss; hit 1 ms và
miss 21.5 ms. Tổng và trung bình tính từ từng event. Nhóm không có event trả
mean latency null. Không bao gồm chi phí rebuild, encoder, mạng, scheduling,
warm-up hay contention. Các chi phí này có thể chi phối production; không dùng
bảng này để dự đoán tốc độ triển khai. `wall_clock_latency_ms`, provider cost và
token usage là null/unknown. Không ghi latency nondeterministic của cache vào
report để đảm bảo chạy lại cho cùng kết quả.

Harness chặn socket và factory client mặc định trong replay; chỉ client và
encoder giả được gọi. Không live API, không tải model hoặc sửa dữ liệu.
