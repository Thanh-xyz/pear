# AP512 — Demo request-control preflight (offline)

Phạm vi: `ProxyDemoClient.ask` chỉ chấp nhận `mode` chuỗi `full/hint` và
`model` chuỗi `auto/local/flash/pro`; không ép chuỗi, trim lựa chọn hoặc thêm alias.
Câu hỏi phải là chuỗi không rỗng sau khi kiểm whitespace, nhưng payload giữ nguyên
nội dung gốc. Lỗi `ValueError` ổn định nêu tên trường, không hiển thị giá trị gửi vào.

`compare_auto_vs_pro` dùng cùng kiểm tra question/mode **trước khi khởi tạo executor**.
Các nhánh hợp lệ vẫn chạy song song, gửi auto/pro và tính Pro trừ Auto như trước.
Không thay envelope phản hồi, usage, timeout hay cấu hình transport.

## Kiểm chứng

```bash
.venv/bin/python -m pytest tests/test_demo_request_control_preflight.py tests/test_demo_app.py tests/test_demo_ui_wiring.py tests/test_demo_client_config_preflight.py tests/test_demo_control_fields.py -q
git diff --check
```

Test mới tham số hóa None, bool, số, list, dict, set, tuple, bytes, ndarray nhiều
phần tử và đối tượng cấm coercion/comparison/truthiness. Spy kiểm transport không
được gọi; spy executor và ask kiểm compare không tạo công việc cho yêu cầu sai.
Ma trận hợp lệ 2 mode × 4 model cùng compare cả hai mode kiểm payload, kết quả,
hint trace và chênh lệch. Test hiện có kiểm chạy song song bằng barrier và UI wiring
bằng mock.

Bằng chứng này đóng **phần validation lựa chọn mode/ép tầng offline** của
week06:41 theo ngữ cảnh brief; không nghiệm thu toàn bộ UI week06:41–43.
Không chạy Gradio, HTTP live, model API hoặc đọc key. Live usage/cost chưa đo:
`unknown`. Kết quả chạy và hash nằm tại artifact AP512:
`data/processed/autopilot/20261222-sol2/artifacts/AP512/`.
