# AP316 — đối chứng hòa điểm sau calibration (offline)

`data_kind=synthetic` cho toàn bộ fixture, bảng và kết quả. Không đọc nhãn held-out,
không gọi API, không fit threshold hay sửa calibrator production.

Chạy từ root:

```bash
.venv/bin/python -m examples.isotonic_ranking_ties_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP316
.venv/bin/python -m pytest tests/test_isotonic_ranking_ties_offline.py
```

Harness dùng `fit_tier_calibrator(method="isotonic")` thật trên 8 hàng synthetic;
predict trên 4 hàng khác ID **và nội dung**. Fixture cố định không ngẫu nhiên;
JSON lưu fixture, metadata fit và SHA-256 canonical JSON để tái lập.
Các score đánh giá nằm bên trong miền fit, không dùng out-of-bounds clipping.

| Ánh xạ | Hòa mới (mọi cặp / dương–âm) | Đảo thứ tự | AUC trước → sau | Delta |
|---|---:|---:|---:|---:|
| Tăng nghiêm ngặt `0.125 + 0.75*s` | 0 / 0 | 0 | 0.75 → 0.75 | 0 |
| Isotonic thật | 6 / 4 | 0 | 0.75 → 0.5 | -0.25 |

Isotonic gộp cả bốn score phân biệt thành 0.5: không đảo thứ tự nhưng không
bảo toàn thứ tự **nghiêm ngặt**. AUC tham chiếu đếm mọi cặp dương–âm, thắng nhận
1, hòa nhận 0.5. Vì vậy AUC có thể đổi khi tạo hòa; ví dụ này giảm, không khẳng
định isotonic luôn giảm AUC. Đối chứng affine không tạo hòa do clipping/số học
trên fixture này. Đây **không phải** tuyên bố mọi Platt fit đều tăng nghiêm ngặt:
hệ số âm/không, fallback một lớp, logit clipping và bão hòa số học cần xét riêng.

`scores.csv` chứa score trước/sau; `summary.csv` chứa cỡ mẫu, số cặp, hòa mới,
đảo thứ tự và AUC/delta; `results.json` chứa cả manifest. AUC rỗng/một lớp là
`null`, không phải 0. Tests so với rank-sum độc lập và sklearn, hoán vị fit/eval,
kiểm bất biến input, chặn overlap ID/nội dung và trường hợp rỗng/một lớp.

Đóng **tiểu mục đối chứng triển khai offline** của week04:49, hỗ trợ giải thích
AUC khớp artifact cho week07:51; không đóng calibration/reliability chính thức.
Fit trên validation thật, reliability diagram, AUC và metric router chính thức
vẫn chờ dữ liệu thật và quy trình cho phép. Không lặp đối chứng chia bin AP294/AP300
hay phân rã AUC theo nguồn AP299/AP304. Review độc lập vẫn do coordinator giao.
