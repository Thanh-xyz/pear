# AP546 — sigmoid rank saturation (offline)

Đây là **synthetic numerical diagnostic**, không phải AUC checkpoint/validation
thật, không phải kết quả simulator có model thật. Không tải model/tokenizer,
không API, không nhãn thật, không fitting hay lựa chọn threshold.

Chạy từ root bằng thư viện đã cài:

```bash
.venv/bin/python -m examples.phobert_sigmoid_rank_saturation_offline
.venv/bin/python -m pytest tests/test_phobert_sigmoid_rank_saturation_offline.py
```

## Phân biệt toán học và số học hữu hạn

Trong số thực, sigmoid có đạo hàm sigmoid(z)(1−sigmoid(z)) > 0 tại mọi
z hữu hạn: biến đổi tăng nghiêm ngặt bảo toàn thứ hạng và AUC từng đầu ra
(cùng nhãn, cùng mẫu). Với temperature cố định T > 0, kết luận cũng đúng
cho sigmoid(z/T). Đây không phải khẳng định về pooled AUC giữa các đầu ra.

Helper hiện hành `src.routers.phobert._sigmoid` dùng exp của đối số không
dương, tránh overflow nhưng không tránh làm tròn. Helper chuyển sang float64;
fixture này kiểm đúng dtype đó, không giả lập float16/float32 của backend.
Với logits phân biệt 40, 41, 42, 43, cả bốn xác suất float64 bằng **1 chính
xác**. Đây là mất phân biệt do mẫu số 1 + exp(−z) làm tròn thành 1, không phải
sigmoid toán học ngừng tăng. Không dùng epsilon để giả tạo lại thứ hạng.

## Fixture và kết quả dự kiến

Hai scenario, mỗi scenario bốn ID synthetic, mỗi ID có ba nhãn correctness
độc lập local/flash/pro (không phải nhãn routing 0/1/2). Bảng pandas dạng dài
có 24 hàng question-tier, 8 ID, logit và xác suất gọi trực tiếp helper hiện
hành. Seed không áp dụng vì dùng hằng số; manifest ghi hash fixture.

| Scenario | Head | AUC logits | AUC probability |
|---|---|---:|---:|
| moderate_control (−2, −1, 1, 2) | local | 1 | 1 |
| moderate_control | flash | 0 | 0 |
| moderate_control | pro | 0.5 | 0.5 |
| positive_saturation (40, 41, 42, 43) | local | 1 | 0.5 |
| positive_saturation | flash | 0 | 0.5 |
| positive_saturation | pro | 0.5 | 0.5 |

Mỗi head có hai positive và hai negative, nên có 4 cặp chéo nhãn.
Control không có hòa điểm. Saturation có 6 cặp hòa không thứ tự trên cả
4 mẫu, trong đó 4 cặp chéo nhãn dùng cho AUC và 2 cặp cùng nhãn không dùng.
Bảng summary tách cặp thuận/nghịch/hòa, số cặp chéo nhãn, tổng cặp hòa và
đối chiếu `(thuận + 0.5 × hòa) / (n_positive × n_negative)` với sklearn.

**Không phải mọi AUC đều giảm**: hòa điểm thay cặp thuận bằng 0.5 làm giảm
AUC; thay cặp nghịch bằng 0.5 làm tăng AUC; nhóm có lượng thuận/nghịch cân
bằng có thể không đổi. Ba head minh họa đủ giảm/tăng/không đổi trên cùng
logits. Test riêng logits ±1000 kiểm xác suất hữu hạn và không cảnh báo
overflow; underflow được helper xử lý theo implementation hiện hành.

## Giới hạn và bàn giao tuần 4

Không thay implementation, score được report chính thức, calibration,
threshold hay chính sách routing. Không âm thầm đổi score AUC từ xác suất
sang logits: hai cột ở đây chỉ để chẩn đoán số học, có định danh rõ.
Không suy ra tần suất saturation hoặc chất lượng checkpoint thực từ fixture.
Khác kiểm tương đương temperature/ngưỡng AP253, kiểm quan hệ AUC/policy
AP508 và ảnh hưởng pos_weight AP539.

Đề xuất coordinator đóng **phần kiểm độ tin cậy phép tính AUC offline**
của ô tuần 4 đánh giá PhoBERT bằng simulator sau review độc lập; **giữ mở
AUC trên val thật và nghiệm thu simulator/checkpoint thực**. Không đánh dấu
xong toàn bộ ô đánh giá chỉ vì diagnostic này pass. Worker không ghi templates.
