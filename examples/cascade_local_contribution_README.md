# AP172 — Đóng góp local: paired runtime, hoàn toàn synthetic

Chạy tại root: `.venv/bin/python -m examples.cascade_local_contribution_offline`.
Kiểm: `.venv/bin/python -m pytest tests/test_cascade_local_contribution_offline.py`.
Không import client, không đọc key, không gọi API, không fit hay chọn threshold.

## Thiết kế và giới hạn

Hai nhánh dùng cùng 5 ID, cùng gold synthetic khai báo độc lập và cùng lịch
response/meta khóa theo **ID / tier / vote (zero-based)**. Mỗi tier lấy 3 phiếu,
ngưỡng 2, temperature 0.7. Có local đồng thuận đúng, đồng thuận sai (Flash sửa
được), local bất đồng nâng Flash hoặc Pro, và telemetry thiếu ở cả hai nhánh.
Consensus không phải bằng chứng đúng; correctness chỉ là so với gold fixture.

Cả hai nhánh gọi trực tiếp `src.routers.cascade.run_self_consistency_cascade`,
không viết lại cascade. API hiện chưa nhận keyword `tiers`: harness dùng
`patch.object(cascade, "TIERS", tiers)` trong context manager để so local–Flash–Pro
và Flash–Pro. Giá trị được khôi phục kể cả khi lỗi. **Chỉ chạy harness tuần tự**:
override module-global không thread-safe. Không thay file production hoặc policy
thật. AP161 đã hoàn tất và được đọc-only trong task này.

Khác AP042/AP126 (`tier_price_ablation_offline.py`), đây không phải ablation
simulator chọn tầng theo score/threshold, mà là dispatch qua runtime và lấy
consensus/escalation thật trên response giả. Không thay k như AP102, không so
self-verify như AP115, không dùng hybrid/direct-Pro như AP147.

## Đọc và đối soát kết quả

JSON có `fixture` và SHA-256 ràng buộc config, gold, response và metadata;
`rows` cho từng ID/nhánh; `paired` ghép final tier, correctness, số call từng
tầng, tổng cost và latency; `runs` lưu cả runtime trace và ledger dispatch độc
lập. `comparison_tables(payload)` trả hai pandas DataFrame dtype object, giữ null.

Delta = **two_tier − three_tier**. Delta dương là nhánh ba tầng dùng ít tài nguyên
hơn; local đồng thuận có thể giảm cloud nhưng vẫn sai. Local bất đồng phát sinh
thêm 3 call local mà không giảm cloud. Tổng số call không phải tổng chi phí:
fixture này ba tầng 27 call (15 local/9 Flash/3 Pro), hai tầng 18 call
(0 local/15 Flash/3 Pro). Các số 0 này là đếm dispatch thật trong fake runtime,
không phải gán zero cho telemetry chưa biết.

Cost USD và latency giây đều là **metadata synthetic trên mỗi call**, cộng dồn
tất cả phiếu ở mọi tầng đã gọi, không phải giá provider, usage token, thời gian
wall-clock hay billing thật. Thiếu một entry thì tổng tương ứng và delta giữ
`null`; known subtotal và số entry thiếu vẫn được ghi để audit. Không trộn
known subtotal với full total. Test chặn socket/network và kiểm ledger/trace.

Không suy ra đóng góp tiết kiệm local thật, accuracy thật, policy ranking hay
hoàn tất RQ2 từ 5 fixture này. Cần thí nghiệm thực được phê duyệt riêng.
