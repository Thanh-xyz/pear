# Smoke test import offline (chuẩn bị tuần 6–8)

Từ thư mục gốc repo, với `.venv` và dependency nhẹ đã được cài sẵn:

```bash
.venv/bin/python -m pytest tests/test_offline_import_boundary.py tests/test_proxy_lifecycle_isolation.py tests/test_demo_ui_wiring.py
git diff --check
```

`test_offline_import_boundary.py` chạy từng import `proxy.app`, `proxy.pipeline`,
`demo.app`, `src.routers.phobert` trong interpreter Python mới, không dựa vào
`sys.modules` của pytest. Một process riêng kiểm `create_app()` chưa dùng:
không khởi tạo pipeline/store/model client/cache và không tạo DB. Package có thể
re-export các lớp nhẹ; test chặn constructor bằng profiler thay vì cấm re-export.
Mỗi process có working
directory tạm và timeout 30 giây, tắt ghi bytecode, không thừa hưởng API credential.

Trước import, test chặn `torch`, `transformers`, `onnxruntime`, `gradio`, kết nối
mạng, bind server, mở SQLite, ghi file và tạo process con. Negative control cố
tình thử bốn import bị cấm, connect, bind, ghi file, mở SQLite và constructor giả; pytest đòi hỏi
process con thất bại đúng marker. Side effect bị bắt rồi nuốt vẫn làm smoke fail.
Lỗi process con được đưa vào assertion của pytest, không bị coi là skip/pass.

Đây chỉ là bằng chứng ranh giới import offline. **Import thành công không chứng
minh dependency đủ để chạy UI/inference.** Test không build Gradio thật, không
khởi động server/lifespan, không gọi health HTTP, SDK inference, API model hay
tải checkpoint. Hai suite kèm theo kiểm vòng đời app và wiring bằng mock riêng;
không phải nghiệm thu clone sạch, UI thật hoặc chạy end-to-end tuần 8.
Không cần sửa requirements hay README/runbook chung để chạy kiểm này.
