# Direct hint text contract (AP464, offline)

Hoàn thiện phần xử lý lỗi của pipeline tại week06:22 và hiển thị hint tại
week06:41–42: local/flash trả text `None`, số, list, chuỗi rỗng hoặc chỉ whitespace
phải có marker cố định `hint_invalid_text` trong kết quả, step trace và telemetry.
Không đưa nội dung này vào `cascade_check`, không tự gọi tầng khác, không put cache;
lặp cùng câu hỏi vẫn là lượt thực thi mới. Lỗi provider có sẵn không bị ghi đè.

Chỉ sửa biên `ProxyPipeline._execute`, không sửa shared chain hay schema HTTP.
Non-text đã được chain chuẩn hóa thành chuỗi rỗng; whitespace giữ nguyên trong
answer/trace nhưng được đánh dấu lỗi. Không thay đổi allowlist riêng tư của hint
trace HTTP: marker được kiểm tại pipeline/store, không mở thêm trường HTTP trace.
Usage/cost quan sát được vẫn giữ nguyên; thiếu usage hoặc tổng cost của retry chưa
rõ vẫn là `None`, không coi thất bại nội dung là miễn phí.

Regression dùng client/router/store/cache giả, chặn socket, không tải model hay
gọi API. Hint hợp lệ giữ cả whitespace, vẫn cache và đi cascade theo bool verdict.
Kiểm cả lỗi flash sau một hint local hợp lệ; tổng chi phí vẫn tính hai lượt.

```bash
.venv/bin/python -m pytest -q tests/test_proxy_hint_text_contract.py tests/test_proxy_direct_error_cache.py tests/test_proxy_hint_trace.py tests/test_proxy_cascade_verdict_contract.py tests/test_offline_demo_integration.py
git diff --check
```

Đây chỉ là regression offline của phần lỗi hint trực tiếp, không tuyên bố hoàn
tất demo thật, chất lượng gợi ý của model, benchmark hay kiểm thử live.
