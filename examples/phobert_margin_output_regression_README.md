# AP619 — regression output AP267 (offline)

Hỗ trợ **phần kiểm chứng offline** của `docs/templates/weeks/week04.md:26–27`:
không đóng nghiệm thu inference CPU/latency hay đánh giá model thật so R2/R3.

Chạy tại repo root:

```bash
.venv/bin/python -m pytest tests/test_phobert_margin_output_regression.py -q
git diff --check
```

Test chạy toàn bộ notebook `notebooks/93_phobert_margin_sensitivity_offline.ipynb`
trong kernel mới, bỏ output lưu sẵn; chặn socket/DNS, import backend và các loader
checkpoint. Notebook thực thi và bản capture chỉ được lưu dưới pytest `tmp_path`
(module fixture dùng `tmp_path_factory`). Không thay notebook/helper/threshold.

Oracle riêng đóng băng 6 logits fixtures, seed PCG64=206, 8 cặp nhiễu ±uniform(.5,1)
chia sẻ giữa 4 noise levels. Mỗi level tự tính 96 quyết định và 288 xác suất bằng
sigmoid vô hướng; eligibility xét dấu logits độc lập với router. Đối soát HTML
thực display: summary, mẫu số, toàn bộ transitions, selected summary/transitions,
12 hàng mẫu (kể cả phần hiển thị của danh sách xác suất; pandas mặc định cắt
chuỗi dài trong cột rộng 50 ký tự, gồm một khoảng trắng căn lề bị HTML loại bỏ:
phần còn hiển thị là 46 ký tự danh sách và `...`, tổng 49 ký tự;
không chứng nhận phần bị ẩn). Bảng chi tiết toàn bộ 384 hàng không được
notebook hiển thị: oracle dùng chúng để tính tổng hợp, không giả vờ đã kiểm HTML
cho những hàng không hiển thị. Kiểm 2 panel qua artists capture ngay `display(fig)`,
không lấy namespace hoặc marker PASS làm expected. HTML chấp nhận làm tròn pandas;
artist số thực dùng sai số tuyệt đối 1e-14.

Negative controls sửa bản sao HTML: transition count, mẫu số quyết định, mẫu số
xác suất; sửa bản sao chiều cao cột. Mọi bản sai phải bị assertion từ chối và
bản gốc vẫn hợp lệ. Không gọi API, tải model hay chốt threshold. Các trial ghép
cặp synthetic không độc lập dân số; accuracy/CPU latency/chi phí model thật:
`unknown`. Cần coordinator/reviewer xác minh trước cập nhật checklist chung.
