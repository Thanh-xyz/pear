# AP329 — số ID không phải số đơn vị độc lập

Ví dụ hoàn toàn synthetic/offline, bổ sung giới hạn diễn giải cho bootstrap ở
week06 :53. Không phải benchmark thật, không nghiệm thu test-once :49.

```bash
.venv/bin/python examples/benchmark_cluster_degeneracy_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP329/demo
.venv/bin/python -m pytest tests/test_benchmark_cluster_degeneracy_offline.py
```

CLI in `n_eligible_pairs`, `n_eligible_groups`, delta right−left và CI 95% cho
accuracy fraction và USD/ID; ghi đầy đủ manifest/seed/reference vào comparison.json.
Chi phí ở đây là số synthetic, không phải giá/usage API đã đo.

| Giả định synthetic | IDs | Nhóm | Delta accuracy / cost | CI accuracy / cost (seed 329, 4096 draws) |
|---|---:|---:|---|---|
| Một nhóm | 4 | 1 | 0.5 / 0 | [0.5, 0.5] / [0, 0] |
| Hai nhóm giả định độc lập | 4 | 2 | 0.5 / 0 | [0, 1] / [-0.125, 0.125] |
| Thêm ID cùng một nhóm | 80 | 1 | 0.5 / 0 | [0.5, 0.5] / [0, 0] |

Hai hàng đầu có cùng ID, outcome và delta từng ID, chỉ thay cách mô tả phụ
thuộc trong fixture synthetic. Hàng cuối tạo ID khác nhau cho 20 bản lặp của
pattern, **không** thêm nhóm độc lập. Không nhân bản ID trùng trong comparator.
Một nhóm luôn được lấy lại nguyên nhóm: CI suy biến chỉ là giới hạn của empirical
bootstrap, **không phải bằng chứng chắc chắn ở quần thể**. Kể cả hai nhóm cũng quá
ít để khẳng định coverage quần thể tốt. Độc lập là giả định minh họa, không được
chứng minh bằng cách đổi tên group; không đọc hay sửa group_id dữ liệu thật.

## Reference hữu hạn và quy ước phân vị

Reference độc lập merge ID bằng pandas, liệt kê đủ G^G lựa chọn có thứ tự và
concat nguyên nhóm được chọn, kể cả nhóm lặp. Với hai nhóm, bốn draws accuracy
là [1, .5, .5, 0], cost là [.125, 0, 0, -.125]. Test thay RNG bằng iterator liệt
kê đủ lựa chọn để kiểm **delta và linear quantile production** chính xác.
Linear percentile trên đúng bốn draws accuracy là [.0375, .9625], không phải
[0, 1]. Vì vậy JSON tách `linear_ci95` (nội suy mẫu liệt kê nhỏ) khỏi
`distribution_ci95` (inverse CDF của phân phối hữu hạn, [0, 1]). Monte Carlo
4096 draws của seed đã chọn cho [0, 1], được kiểm với phân phối reference;
không đánh đồng nội suy bốn draws với giới hạn phân phối bootstrap.

## Không đổi estimand và không lặp AP060/AP210/AP285

Tiếp tục dùng `compare_paired_benchmarks` của AP060, không viết comparator mới.
Estimand luôn là **ID-weighted mean(right − left)**, cả trong mỗi replicate:
tổng delta ID được lấy / số ID được lấy, không lấy trung bình đều các group mean.
Khác AP210/AP285 so trọng số dòng/nhóm, task này chỉ thay **cấu trúc phụ thuộc
giả định**, giữ nguyên estimand. Nhóm bằng cỡ trong fixture giúp cô lập yếu tố đó.
Không thay code production hay dùng ví dụ để biện minh tách nhóm dữ liệu thật.
