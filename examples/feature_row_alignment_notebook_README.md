# AP489 — giao diện kiểm row/ID alignment offline

[Notebook](../notebooks/feature_row_alignment_offline.ipynb) gọi đúng một lần
`examples.feature_row_alignment_offline.run_example` của AP353; không chép evaluator,
không sửa production. Không cần ipywidgets: thay `VARIANT_FILTER` và
`CONDITION_FILTER` trong cell bảng rồi chạy lại cell đó. Điều kiện là chuỗi ba bit
theo thứ tự train/eval/mapping (`101`), hoặc `all`; variant là tên trong bảng hoặc
`all`. Hàm `filter_comparisons` cũng có thể gọi trực tiếp; tên sai bị từ chối.

Notebook giữ output mặc định của đủ 8 điều kiện / 24 so sánh, bảng fixture 6 train
và 4 probe eval với ID chuỗi có số 0 đầu. Pandas index giao nhau không phải ID.
Negative control hiển thị từng ID sai feature và ID đổi prediction, cùng biểu đồ
sai lệch xác suất và số probe sai trên mẫu số 4/variant. `review_status=not_reviewed`;
seed, fixture SHA-256 và tolerance lấy nguyên từ helper. Biểu đồ delta bằng 0 là
kết quả đo thật trên fixture, không có nghĩa AUC/APGR thật bằng 0.

## Checklist được hỗ trợ / còn mở

Chỉ hỗ trợ **bằng chứng tính đúng offline của phép so sánh feature** tại
`docs/templates/weeks/week07.md` dòng 25: nối embedding theo ID bất biến khi đổi
thứ tự train/eval/mapping. Không trùng nghiên cứu tọa độ embedding AP409.
Không đánh dấu hoàn tất ablation embedding/+thủ công/+nguồn trên dữ liệu thật.
AUC/APGR held-out thật, train-size ablation và LOSO (dòng 24–28) vẫn còn mở.
Synthetic head của helper không phải encoder hay model production; không có nhãn
eval thật, không thay split, threshold hoặc gold. Đây **không phải kết quả held-out**.

## Kiểm tra local

Từ repo root, dùng kernel Python của `.venv` để Run All và lưu notebook.
Test khởi động kernel sạch, chặn kết nối mạng và import encoder/provider,
đối chiếu bảng với helper và kiểm output đã lưu:

```bash
.venv/bin/python -m pytest tests/test_feature_row_alignment_notebook.py tests/test_feature_row_alignment_offline.py
git diff --check
```

Không tải model, gọi API hay đọc dataset thật. Output chỉ chứa fixture tổng hợp.
