# AP500 — numeric parity không kéo theo decision parity

Đây là **synthetic offline**, không phải kết quả quantization/ONNX/int8 thật.
Không cần checkpoint, torch, transformers, onnxruntime, mạng hoặc API key.
Chạy từ repo root với môi trường `.venv` hiện có (numpy, pandas, pytest,
jupyter/nbconvert, ipykernel). Không tải model hay cài thêm backend.

## Tái tạo, đúng thứ tự

```bash
.venv/bin/python -m pytest tests/test_phobert_backend_decision_parity_notebook.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_backend_decision_parity_offline.ipynb
git diff --check
```

Nbconvert khởi tạo kernel mới; notebook lưu output bảng và assert.
Logic dùng chung ở `notebooks/phobert_backend_decision_parity_view.py` gọi
`src.routers.phobert.PhoBERTRouter(logits_fn=...)`, `predict_proba` và `route`
thật; không chép sigmoid hoặc bộ chọn tầng. A/B chỉ là nhãn backend giả,
không đại diện một runtime/định dạng trọng số cụ thể.

## Hợp đồng fixture khóa trước

5 ID xác định, seed=500 (không lấy mẫu ngẫu nhiên), nhiệt độ=1,
word_segment=False, batch_size=2, CPU. Ngưỡng fixture=0.5, không thay
ngưỡng đã fit/chốt. Numeric parity yêu cầu **cả hai** sai khác tuyệt đối
max logits ≤3e-6 và max xác suất ≤1e-6 trên ba tier, rtol=0.
Decision parity yêu cầu tier A bằng tier B cho cùng ID.
Tier 0/1/2 là local/Flash/Pro; route thật chọn tier đủ ngưỡng rẻ nhất
(dấu >=), không có tier đủ thì fallback Pro, không phải argmax xác suất.

Hai nhân chứng `near-local` và `near-flash` đạt numeric parity nhưng đổi
tầng 0→1 và 1→2. Ba đối chứng `far-local`, `far-flash`, `far-fallback`
giữ tầng, khoảng cách tối thiểu tới ngưỡng >0.2. Mẫu số: 5 cặp quyết định,
15 cặp xác suất; bảng dài 30 dòng (5 ID × 2 backend × 3 tier).
Biên có dấu là p−threshold, biên tuyệt đối là |p−threshold|;
nearest_margin là min biên tuyệt đối trên ba tier, không phải chứng nhận
robustness toàn cục. Có thể chọn `fixture_id` trong notebook; mặc định
hiển thị tất cả 5 fixture và `review_status=not_reviewed`.

Notebook in SHA-256 của fixture (bao gồm tolerance/cấu hình) và source
router. Test khóa nhân chứng, kiểm tái lập, route thật, margin/mẫu số,
đồng thời chặn mạng và import backend thật trong subprocess mới.

Phạm vi tuần 4: chỉ minh họa vì sao nên kiểm riêng numeric/decision parity
khi cân nhắc ONNX/int8; **không** đóng inference/latency/accuracy model thật.
Phạm vi tuần 8: lệnh tái tạo offline và Run All. Không đo speedup, calibration,
accuracy, chi phí hay tần suất đổi tầng ngoài fixture; các giá trị này unknown.
