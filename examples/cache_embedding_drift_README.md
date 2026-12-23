# AP209 — cùng dimension không bảo đảm cùng không gian semantic

Chạy tại root repo, hoàn toàn offline:

```bash
.venv/bin/python -m examples.cache_embedding_drift_offline
.venv/bin/python -m pytest tests/test_cache_embedding_drift_offline.py -q
```

## Đối chứng khóa trước

[Fixture và runner](cache_embedding_drift_offline.py) dùng `SemanticCache` thật,
hai entry tổng/tích cùng số `1, 2`, hai paraphrase không exact-match, vector
synthetic 2 chiều. Oracle ID entry đúng được khai báo ngoài encoder; không lấy
cosine cao hay đáp án giống nhau làm nhãn đúng. Encoder mới là phép quay trực
giao +90° cố định: `R = [[0, -1], [1, 0]]`, vector cột `new = R @ old`.
Không có lấy mẫu ngẫu nhiên, train, API, tải model hay chọn threshold trên dữ liệu.
Threshold **0.95** chỉ là hằng số minh họa; number guard luôn bật.

| Trạng thái | Correct-entry hits / 2 query | Wrong-entry hits / 2 | Misses / 2 | Correct-hit precision |
|---|---:|---:|---:|---:|
| Entry/query cùng encoder cũ | 2 | 0 | 0 | 2/2 |
| Entry cũ, chỉ query đổi encoder | 0 | 1 | 1 | 0/1 |
| Cả entry/query cùng encoder mới | 2 | 0 | 0 | 2/2 |

Mẫu số semantic mỗi trạng thái là **2**, tổng 6 lượt. Precision chỉ chia cho
hit, không chia cho mọi query (nếu không có hit sẽ là `null`). Query cộng bị
trả nhầm entry tích; query nhân bị miss. Không có hòa cosine; cả hai entry và
hai query có cùng number signature, nên number guard không cứu được sai entry.
Không cache thêm query miss hay thay corpus giữa các trạng thái.

Exact controls chạy **riêng**, 2 lượt/trạng thái (6 tổng), tất cả hit đúng và
không vào mẫu số semantic. Test thay encoder bằng hàm báo lỗi để xác minh exact
lookup bỏ qua encoder. Chỉ thử exact có thể che khuất drift hoàn toàn.

## Ý nghĩa và giới hạn

Vì `R.T @ R = I`, cosine được bảo toàn khi **cả hai phía** cùng quay; nhưng
`old_entry.T @ R @ old_query` không nhất thiết bằng cosine cũ. Kiểm dimension
chỉ phát hiện sai kích thước, không phát hiện hai hệ tọa độ không tương thích.
Đây là rủi ro vận hành minh họa có kiểm soát, không đo drift của encoder thật,
không ước lượng tỷ lệ lỗi production và không chứng nhận encoder tương thích.

Khuyến nghị **thiết kế, chưa triển khai**: namespace/version cache theo encoder
revision và cấu hình preprocessing/normalization, rebuild hoặc invalidate cache
khi đổi encoder, rồi kiểm tương thích bằng fixture độc lập trước rollout.
Ví dụ **không đổi hợp đồng cache**, không sửa `src/cache.py`; cache hiện tại
**không tự kiểm encoder revision**. Number guard vẫn cần nhưng không đủ để bảo
đảm semantic correctness. Không dùng kết quả này chọn theta thật hoặc đóng toàn
bộ checklist cache/pipeline; chỉ bổ sung bằng chứng robustness offline week05.
