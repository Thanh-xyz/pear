# AP324 — Hợp đồng tọa độ embedding ở classifier (offline)

Đối chứng synthetic cho **phần kiểm soát đầu vào** của ô `week07:25`
(embedding đơn lẻ / +manual / +source). Không thay evaluator hoặc encoder.
Không đánh giá chất lượng embedding thật, không hoàn tất ablation held-out,
không phải AP270 (đổi tọa độ encoder trong cache).

## Chạy

Từ repo root:

```bash
.venv/bin/python examples/feature_embedding_coordinates_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP324
.venv/bin/python -m pytest tests/test_feature_embedding_coordinates_offline.py
```

## Thiết kế và ý nghĩa

- 24 train / 12 eval, ID, nhóm và nội dung tách biệt; nhãn toy không phải nhãn
  routing. Hai chiều đầu `[6s, -6s]` với `s` là dấu lớp; chiều thứ ba là marker
  nhỏ. Các cặp lớp cân bằng manual/source, tránh block phụ cứu sai lệch tọa độ.
  Đây là fixture được cố ý làm dễ, không phải ước lượng hiệu ứng thực tế.
- Ba điều kiện: gốc; hoán vị `[1,0,2]` ở cả train/eval; chỉ hoán vị eval.
  Quy ước `new[j] = old[permutation[j]]`. Mapping synthetic mới có ID train/eval
  riêng nên biểu diễn được lệch một phía mà không đổi API.
- Mỗi điều kiện fit đủ ba variant qua `run_embedding_feature_ablation`, với
  `RecordingHead` kế thừa LogisticRegression thật, lbfgs, tol=1e-12,
  max_iter=2000, seed=324. Không tái sử dụng classifier đã fit.
- Lặp lại cả ba với thứ tự hàng train/eval xáo riêng và thứ tự chèn mapping đảo
  ngược: tổng 18 fit. Ghép kết quả bằng ID, không bằng index/thứ tự dictionary.
- Với L2 mặc định, hoán vị cột embedding đồng bộ giữ bài toán tối ưu tương
  đương (các hệ số đổi tọa độ tương ứng). Dự đoán phải giống; xác suất dùng
  absolute tolerance 1e-7, rtol=0 cho sai số dấu phẩy động/solver và thứ tự cộng
  khi đảo hàng, không yêu cầu bitwise invariance. Không khái quát cho mọi head.
- Lệch một phía phải đổi cả 12 dự đoán và accuracy toy từ 1 xuống 0 cho từng
  variant; hệ số/intercept so với fit cùng thứ tự hàng được kiểm bằng nhau.
  Seed, target, question, source và cấu hình head không đổi giữa điều kiện.
- Kiểm chính ma trận fit/eval theo mapping ID; manual được tái dựng bằng
  StandardScaler fit train-only, source bằng sorted train vocabulary; kiểm tên
  và thứ tự feature cùng các block không embedding đối chiếu gốc theo ID.
  Ghi nhận fit matrix/target, kiểm không mutate input, kiểm hội tụ solver.

## Bằng chứng xuất

`fixture.json`: dữ liệu synthetic và mapping gốc; `report.json`: seed, phép
hoán vị, tolerance, hash fixture, 18 hàng metrics; `paired.json`: 216 hàng ghép
ID, target, dự đoán/xác suất gốc và điều kiện, class order; `matrices.json`:
ma trận thực, ID theo thứ tự hàng, thứ tự chèn mapping và feature names của
từng fit; `manifest.json`: SHA-256 bốn JSON. Feature names `embedding_i` là
**vị trí**, không phải danh tính ngữ nghĩa: phải đọc cùng phép hoán vị.
Variant +source vẫn chỉ diagnostic. Usage/cost không đo giữ null. Không API,
không dữ liệu thật, không sửa split/gold/seed production hay tracking chung.
