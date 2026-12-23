# AP353 — căn hàng embedding bằng ID (offline)

Chạy từ repo root, không cần key, encoder, mạng hoặc dữ liệu bên ngoài:

```bash
.venv/bin/python examples/feature_row_alignment_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP353
.venv/bin/python -m pytest tests/test_feature_row_alignment_offline.py
```

Ví dụ dùng API `run_embedding_feature_ablation` hiện có, không sửa production.
Fixture **synthetic** có 6 dòng train, 4 probe eval không có target; ID chuỗi
`0001`–`0010`, index không liên tục và trùng nhau giữa hai frame, group tách biệt.
Mapping ban đầu chèn theo thứ tự ngược toàn bộ ID. Không đọc split val/test thật.

Ma trận 2 × 2 × 2 hoán vị **độc lập** train, eval, insertion order mapping cho
8 điều kiện × 3 biến thể = 24 phép so sánh với baseline. Không reset index đầu
vào; chỉ căn lại bằng ID khi so sánh train/eval features, dự đoán và probability.
Embedding prefix còn được kiểm riêng với `mapping[id]`, không chỉ so hai lần
chạy có thể cùng sai. Feature names, thứ tự lớp, seed 353 và cờ diagnostic nguồn
được giữ nguyên. So số thực với **atol=1e-12, rtol=0**, nhãn phải khớp tuyệt đối.

Head centroid sklearn-compatible xác định, sắp theo tọa độ embedding đầu tiên
trước cộng trung bình để tránh nhiễu thứ tự phép cộng/solver; mọi feature vẫn
tham gia khoảng cách. Đây là dụng cụ kiểm contract, không phải model benchmark.
Đối chứng âm cố ý bỏ key rồi zip mapping values với vị trí dòng: phải tạo ít
nhất một ID có feature sai cho từng biến thể. Test mutation riêng thay lookup
bằng mapping values trong bộ nhớ và yêu cầu phép kiểm thất bại.

CLI ghi `fixture.json` (gồm index/thứ tự chèn), `report.json` (24 delta cùng witness
ID âm), `manifest.json` (SHA-256). Fixture hash giữ cả thứ tự dòng và insertion.
Kiểm input không bị sửa. Không thay gold, split, feature definition hay threshold.
Chỉ đóng phạm vi **căn hàng dữ liệu** của ablation tuần 7; không phải kết quả
embedding thật, không có AUC/APGR held-out thật. Usage/cost chưa đo là `null`.
