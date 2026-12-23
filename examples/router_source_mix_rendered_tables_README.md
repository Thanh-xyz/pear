# AP678 — Oracle HTML cho source-mix (offline)

**Sửa regression AP6072 (AP678).** `eval.route_error_impact` giữ tagged tuple
`(missing, source)` làm khóa nhóm nội bộ nhưng xuất tên nguồn ở `source` và cờ
`source_is_missing` riêng, tương thích `eval.error_analysis`. Nguồn thiếu vẫn
tách khỏi chuỗi literal `<missing>`. Oracle HTML giữ nguyên assertion tên nguồn
và ba negative controls; không chấp nhận tuple để làm test xanh.

Liên hệ [phân tích lỗi theo nguồn tuần 7](../docs/templates/weeks/week07.md)
và [notebook source-mix](../notebooks/router_source_mix_offline.ipynb), các ô
“Counts, exclusions and assumed source weights” và “Interpretation and scope”.
Đây **không phải kết quả nhãn thực**, không phải đánh giá test thật hoặc ước lượng
phân bố triển khai. Không fit router, đổi ID/gold, threshold hay quy tắc audit.

Chạy từ gốc repo:

```bash
.venv/bin/python -m pytest tests/test_router_source_mix_rendered_tables.py
```

Test xóa output cũ, khởi động kernel sạch, cài guard chặn socket/network và
import các client thật trước Run All. Guard tự kiểm socket và import OpenAI
ngay trong kernel. Không đọc secret, không gọi API. Sau đó parse **text/html
thực** của bốn output, không lấy DataFrame từ namespace để chứng nhận giao diện.

Oracle chỉ dùng fixture và raw scenario weights làm input; không dùng kết quả
`analyze_source_mix`, `run_example` hay hàm phân loại production làm expected.
Đối soát toàn bộ hàng và cột đang hiển thị: provenance, 6 hàng nguồn, 18 hàng
trọng số và 8 hàng aggregate. Provenance phân biệt 46 unique IDs và 92 observation
rows (hai router dùng chung IDs), human reviewed = 0, `not_reviewed`.
Hash fixture theo serialization notebook; nếu pandas cắt hash trong HTML,
kiểm prefix hiển thị tối thiểu 40 ký tự, không giả rằng đã hiển thị đủ digest.

Mỗi router có valid pairs theo nguồn (10, 20, 10), tổng 40. Unknown label/prediction
không nằm trong mẫu số; label 3 có trong valid pairs nhưng tách khỏi under/over.
Pooled = tổng số lỗi / tổng valid pairs quan sát, **không phải trung bình tỷ lệ
nguồn**. Mỗi scenario dùng raw weights / tổng raw weights, rồi tổng các tích
weight × within-source rate. Sai số đối soát tối đa 0.0000005 do HTML có 6 chữ số
thập phân. Đổi A-heavy thành B-heavy đảo hạng under-route khi giữ nguyên IDs:
A/B lần lượt 0.18/0.53 và 0.60/0.25. Không suy correctness loss từ under-route.

Ba negative controls sửa trực tiếp một ô HTML và phải bị oracle phát hiện:
normalized weight 0.8 → 0.7; pooled → equal-source average; valid pairs 20 → 22.
Notebook/oracle không đổi; chỉ sửa helper xuất nguồn. Guard là regression harness Python, không phải sandbox
hệ điều hành đối với code đối nghịch; không chứng nhận dữ liệu/nhãn thực sạch.
