# AP671 — prefix stopping: kiểm HTML từ kernel sạch

Chạy từ root bằng Python của repo:

```sh
.venv/bin/python -m pytest tests/test_self_consistency_prefix_stopping_notebook.py tests/test_self_consistency_prefix_rendered_tables.py -q
```

Test mới dùng nbclient và kernel Python mới (cùng executable với pytest), xóa output
cũ trước Run All. Guard đầu kernel chặn socket outbound/DNS và module default
`src.llm_client`; hai probe xác nhận guard đang hoạt động. Đây là regression offline,
không phải sandbox bảo mật cho mã không tin cậy.

Parser HTML chuẩn đọc các cell `text/html` thực phát ra, không lấy biến namespace
hoặc conclusion JSON làm oracle. Các bảng paired/certificate/fallback trace/tổng
enumeration/tổng telemetry được đối soát với harness và tape cố định. So sánh mọi
ô, đủ dòng/cột, sai số số thực theo độ chính xác hiển thị pandas. Chứng chỉ được
truy nguyên tới prefix thực dispatch, leader_count, remaining, vị trí theo tier.
Telemetry thiếu phải vẫn hiển thị `NaN`, không thay thành zero.

Mỗi phiên test lưu `executed.ipynb` và `tables.html` vào thư mục `tmp_path_factory`.
Có thể dùng `--basetemp` trỏ tới một thư mục **mới** trong artifact AP671 để giữ
bằng chứng (pytest có thể xóa thư mục basetemp cũ; không tái sử dụng nơi có dữ liệu).
Bốn negative control sửa calls, decision, số cases hoặc NaN trong HTML; giữ nguyên
conclusion JSON và yêu cầu checker thất bại.

Phạm vi: 810 trường hợp synthetic tương đương, 9264 baseline calls, 6751 prefix
calls, tiết kiệm 2513. Năm tape minh họa vẫn `not_reviewed`; tổng telemetry chỉ
gồm bốn tape đầy đủ mỗi policy: 24/19 calls, 84/60 giây synthetic cộng dồn.
Không accuracy, không deployment latency/cost, không val/live API; không đổi
cascade/k/threshold. Không lặp regression token budget AP660 hay hòa phiếu AP625.
