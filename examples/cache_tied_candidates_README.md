# AP347 — ứng viên cache hòa cosine (offline)

**synthetic / not_reviewed**. Fixture viết tay, không phải tập đo chất lượng
embedding hay tỉ lệ lỗi thực tế. Không gọi API, tải model hay đọc key.

Chạy từ repo root:

```bash
.venv/bin/python -m examples.cache_tied_candidates_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP347
.venv/bin/python -m pytest tests/test_cache_tied_candidates_offline.py
```

## Thiết kế khóa trước

Query `Cộng 3 với 8`, đáp án tham chiếu **chuỗi `11`**, vector `[1, 0]`.
Hai exact key khác nhau `Tính tổng 3 và 8` và `Tính tích 3 và 8` có cùng
chữ ký số `(3, 8)`, cùng vector `[1, 0]` nhưng payload `11`/`24` xung đột.
Query không exact-match entry nào. Đối chứng consistent_tie dùng hai câu cộng
và cùng đáp án `11`; unique_maximum giữ entry tổng ở cosine 1, hạ entry tích
xuống cosine khoảng 0.96. Tại theta 0.90/0.95, cả hai vẫn qua ngưỡng:
đối chứng này tách lỗi hòa điểm khỏi threshold và number guard.

Mỗi case chạy đủ **2! thứ tự chèn × 3 theta** (0.90, 0.95, 1.0): 18 lookup
production, so với 18 quyết định tham chiếu trên cùng snapshot fixture.
Không fit theta, không dùng đáp án query để chọn ứng viên. Fixture có hash
SHA-256 canonical JSON; results ghi phiên bản NumPy, thứ tự chèn, entry thắng,
similarity, đáp án, hit đúng/sai, và top IDs của chính sách tham chiếu.
`rows.csv` có 18 dòng tổng hợp case/theta/policy; `observations.csv` có 18
lookup với quyết định tham chiếu đi kèm. Các thứ tự chèn không là mẫu độc lập
để suy luận thống kê; không tính CI hay ngoại suy prevalence.

## Production khác chính sách minh họa

Production được gọi qua `SemanticCache.put/get` với guard bật. Hiện code sort
cosine rồi trả ứng viên đầu qua ngưỡng/guard; ví dụ không sửa `src/cache.py`,
threshold thật, proxy hay routing. **Không hứa tie-break ổn định** giữa phiên
bản NumPy/platform. Test không khóa entry thắng khi hòa và không bắt buộc có
đổi winner giữa các thứ tự: kết quả quan sát phải đọc từ artifact mỗi lần chạy.

`reference_abstain` chỉ dùng ở ví dụ: lấy nhóm ứng viên có cosine cực đại bằng
nhau chính xác sau lọc số/ngưỡng, abstain nếu literal answer strings khác nhau.
Không có near-tie tolerance hay kiểm tương đương đáp án toán; không phải đề xuất
production đã được phê duyệt. Vector trục giống hệt nhau cho tie float32 chính
xác; không kiểm các sai khác rounding gần hòa. Đối chứng unique_maximum vẫn trả
`11` dù entry cosine thấp hơn mang đáp án khác, tránh abstain quá rộng.

Coverage = answered / queries, precision = correct / answered (null khi không
trả lời). Abstain **không** là correct hit, cũng không là wrong hit. Với case
xung đột, reference giảm coverage từ 100% xuống 0%; không được gọi đó là độ
chính xác 100%. Hai đối chứng giữ coverage 100%. Số hit đúng/sai production
là đo theo đáp án khóa trước, không suy correctness chỉ từ hit cache.

## Giới hạn và bàn giao

Chỉ bổ sung phần offline đánh giá rủi ro hit sai khi đồng cực đại cho ô cache
tuần 5 dòng 55–56, làm bằng chứng phục vụ cache/proxy tuần 6; không nghiệm thu
toàn bộ hai tuần. Chưa đo tie tự nhiên, throughput, live model, proxy integration
hay chính sách gần hòa. Usage/cost provider giữ null (unknown), không suy là 0.
Coordinator cập nhật templates sau review độc lập; worker không sửa tracking chung.
