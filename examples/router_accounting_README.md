# Request-local router accounting (AP058)

`LLMRouter.route(questions, threshold)` vẫn trả list tier như trước. API nội bộ
tùy chọn `route_with_telemetry(questions, threshold)` trả `(tiers, observations)`:
mỗi observation ứng với đúng một call chấm difficulty của batch, được trả trực
tiếp từ call đó, không lấy từ tổng lịch sử hoặc hiệu hai snapshot dùng chung.
History `telemetry` vẫn dành cho chẩn đoán; sửa/reset history không đổi observation
đã trả. Không thay base Router, few-shot/provenance hoặc schema HTTP/SQLite.

Proxy cộng cost/input/output/thinking của các observation routing với **tất cả**
step giải thực thi (kể cả cascade và retry được chain ghi nhận), mỗi call một lần.
Response và bản ghi SQLite dùng cùng tổng. Client/parse error của router vẫn giữ
usage quan sát được, dù route fallback Pro. Một thành phần unknown khiến tổng
tương ứng null; usage_missing làm token/cost null, prior_attempt_usage_unknown
làm cost null theo hợp đồng client hiện có. Exception không response là unknown.
Không suy ra usage chưa được provider/client báo cáo.

Cache hit không gọi router/solver và có tổng 0. force_tier bỏ qua router, chỉ tính
solver. Router cũ không có API tùy chọn vẫn chạy: không tự gán chi phí routing
giả, cũng không thể phục hồi chi phí API mà router cũ không công bố.

`router_ms` đo wall-clock đoạn routing, `latency_ms` đo wall-clock toàn request.
Latency model được lưu trong observation để chẩn đoán, **không cộng lần hai**
vào wall-clock. Trace HTTP vẫn chỉ là các step giải hiện hữu.

Kiểm offline: `tests/test_proxy_router_accounting.py` dùng fake client, Event
và hai thread để cố tình xen kẽ request; không socket/model thật. SQLite được
kiểm tuần tự với cùng tổng response; không chứng nhận throughput, thread-safety
cache/client/store bên ngoài hoặc chất lượng difficulty. Chi phí/latency fixture
là synthetic, giá thực và hiệu năng production **unknown**.
