# AP205 — đối chứng nhiễu nhãn train synthetic (offline)

Chạy từ root repo, không key/API/default model client:

```bash
.venv/bin/python -m examples.train_label_noise_control_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP205
.venv/bin/python -m pytest tests/test_train_label_noise_control_offline.py
```

## Thiết kế khóa trước

- Fixture tự sinh: 160 train / 48 eval, group/ID/nội dung chuẩn hóa không giao nhau.
  Target nhị phân `toy_negative/toy_positive` không phải nhãn routing thật.
- Lưới cố định 10/25/50/100% (16/40/80/160 dòng, nguyên group) × nhiễu
  0/25/50%, cùng seed 205. Thành viên train lồng nhau giữa các kích thước;
  trong cùng kích thước clean/noisy giữ chính xác thành viên và thứ tự.
- Chọn trước thứ tự perturb trong từng lớp, đảo target của
  `floor(rate * class_count)` dòng mỗi lớp; tập perturb lồng nhau, hai lớp
  vẫn tồn tại. Đây là nhiễu đối xứng có phân tầng lớp, không phải mọi cơ chế
  nhiễu nhãn thực tế. Báo cả tỷ lệ yêu cầu và tỷ lệ/số lượng thay đổi thực.
- Tạo toàn bộ plan, manifest và hash eval trước lần fit đầu. Mỗi ô fit mới
  StandardScaler + LogisticRegression(C=1, lbfgs), không tái dùng model.
  Feature chỉ hai tọa độ trong câu, không ID/group/split/target.
- Eval chỉ dùng để predict và tính metric, không chọn seed/noise/membership/
  threshold/cấu hình. Không đụng dataset, gold hay split thật, không gọi hoặc
  sửa `eval/ablation.py` (AP198 độc lập).

`noise_control.json` chứa fixture, SHA256 JSON chuẩn (UTF-8, sorted keys,
compact, ordered rows, cấm NaN/Infinity), plan/hash trước fit, từng ID đổi với
row/target trước-sau/hash, trạng thái model và prediction. `metrics.csv` có
accuracy, macro-F1 (cố định hai lớp, zero_division=0), ROC-AUC (null nếu eval
chỉ một lớp), mẫu số eval, số đúng, số đổi nhãn và số fit. Usage/cost unknown
(`null`), không giả định giá 0. Không assertion metric giảm đơn điệu theo nhiễu.

## Liên hệ week07:24 — “cần bao nhiêu nhãn?”

Đây là stress-test robustness bổ sung AP114/AP151: tăng số nhãn không đồng
nghĩa tăng thông tin đúng khi train target nhiễu. Đối chứng cùng membership
giúp tách nhiễu target khỏi tác động kích thước trong fixture này. Nó **không
thay learning curve held-out thật**, không ước lượng tỷ lệ sai nhãn thực,
không chọn ngân sách nhãn hoặc router để triển khai. Cần dữ liệu thật đã
review, split khóa và learning curve thật để trả lời câu hỏi ngân sách.

Test ghi nhận fit inputs, kiểm chỉ target train đổi, manifest/hash, model
fit thật, metamorphic đảo eval labels không đổi fitted state/prediction,
JSON round-trip và chặn socket/default client. Không suy chất lượng repo
từ kết quả synthetic.
