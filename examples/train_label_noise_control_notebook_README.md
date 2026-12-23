# AP289 — notebook kích thước train × nhiễu nhãn synthetic

[Notebook](../notebooks/train_label_noise_control_offline.ipynb) tái dùng đúng
một lần `examples.train_label_noise_control_offline.run_example()` của
[AP205](train_label_noise_control_README.md), không định nghĩa lại classifier,
chọn seed/noise sau eval hoặc thay logic core. Chạy từ root hoặc `notebooks/`.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/train_label_noise_control_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_train_label_noise_control_notebook.py tests/test_train_label_noise_control_offline.py
git diff --check
```

## Nội dung và mẫu số

- Seed cố định 205; 160 train / 48 eval synthetic, target nhị phân toy.
- Plan và fixture SHA256 đầy đủ; membership 2/5/10/20 group, tương ứng
  16/40/80/160 dòng (10/25/50/100%). Nhóm lồng nhau theo kích thước,
  cùng ordered train IDs qua ba mức nhiễu trong mỗi kích thước; không giao
  eval groups. Core kiểm cả ID và nội dung chuẩn hóa.
- Lưới 4 × 3 với nhiễu yêu cầu 0/25/50%; hiển thị số target thực đổi so với
  fixture sạch và tỷ lệ thực (mẫu số là train từng ô). Cơ chế flip đối xứng,
  phân tầng lớp và làm tròn xuống đến từ plan AP205, không tạo lại trong UI.
- 12 lần fit mới scaler + logistic classifier; bảng một fit/ô và hash trạng
  thái fit. Test giữ 12 model objects để kiểm identity riêng, so fit inputs
  và xác nhận toàn plan đã khóa trước lần fit đầu, không chỉ tin hash.
- Accuracy có `n_correct/48`; ROC-AUC là nhị phân toy. Hình hai panel ghi rõ
  trục, %, legend và mẫu số: accuracy theo train size, nhiễu thực theo yêu cầu.
- `filter_cached(frame, n_train=..., noise_rate=...)` lọc pandas từ bảng
  metrics/predictions sẵn có, không refit; giá trị ngoài lưới trả bảng rỗng
  giữ schema. Preview chỉ năm eval rows, mặc định `not_reviewed`.
- `usage`/`cost_usd` trong payload giữ `null`, không ghi nhận là miễn phí.
  Notebook không tự ghi dataset/payload ra đĩa hoặc dump toàn fixture.

## Kiểm chứng và giới hạn

Test chạy toàn bộ source trong **kernel mới**, bỏ output cũ; chặn socket/DNS,
default client và import backend live; đối chiếu nguyên payload/results/
predictions với runner, membership, số target đổi, 12 fit thật, dữ liệu từng
đường trong hình và filter không mutation/refit. Output Run All đã lưu được
kiểm riêng. Không gọi API hoặc tải model/dữ liệu.

Đây chỉ hoàn thiện **phần chuẩn bị phân tích độ nhạy offline** của week07:24.
AP271 thay seed chọn nhóm, AP259 thay seed fit; AP289 hiển thị nhiễu target
synthetic AP205 với seed cố định. Một fixture, một seed, hai tọa độ toy và
nhiễu đối xứng không đại diện lỗi gán nhãn thật; không kiểm định đơn điệu hoặc
ước lượng bất định. Không thay AUC/APGR routing, không suy số nhãn routing
cần thu, không chọn router và không sửa gold/split/nhãn dataset thật. Câu hỏi
ngân sách vẫn cần reviewed labels thật và learning curve thật với split khóa.
