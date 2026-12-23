# AP541 — cùng marginal cost, khác paired uncertainty (offline)

Chạy từ root repo:

```bash
.venv/bin/python -m examples.chain_cost_pair_covariance_offline
.venv/bin/python -m pytest tests/test_chain_cost_pair_covariance_offline.py -q
```

## Đối chứng khóa trước

Hai panel là **hai thế giới synthetic** có 16 ID, 8 nhóm bài khai báo tường minh,
mỗi nhóm có hai biến thể phụ thuộc cùng cost. Mỗi cấu hình có cùng multiset cost
`[1,1,2,2,...,8,8]` USD giả định trong cả hai panel. Không phải giá model hay billing.
C2 gán cost 1..8 theo nhóm; C2-mix gán `[2,1,4,3,6,5,8,7]` (neighbor_pairs)
hoặc `[8,7,6,5,4,3,2,1]` (reverse_pairs). Manifest nhóm và ID giữ nguyên.
Không có nhãn routing hay gold thật; correctness và latency đều unknown.

Mỗi bên mean 4.5, mean delta **C2-mix − C2 = 0**. Nhưng với sample variance
và covariance dùng cùng mẫu số `n−1`:

`Var(Y−X) = Var(Y) + Var(X) − 2 Cov(X,Y)`.

| Panel | n_rows (ID) | n_groups | mean_delta | Cov(X,Y) | Var(delta) | Exact cluster-bootstrap Var(mean) |
|---|---:|---:|---:|---:|---:|---:|
| neighbor_pairs | 16 | 8 | 0 | 76/15 | 16/15 | 0.125 |
| reverse_pairs | 16 | 8 | 0 | −5.6 | 22.4 | 2.625 |

Mỗi Var(X)=Var(Y)=5.6 USD². Variance của delta và exact bootstrap variance
của mean khác nhau **21 lần**. Không nhầm variance của delta với variance của mean.
Với nhóm bằng cỡ, bootstrap lấy G nhóm có hoàn lại từ G=8 nhóm; mean ID bằng
mean các group mean. Conditional variance chính xác là
`population_variance(empirical_group_means)/G`. Đây không phải ước lượng chắc chắn
về tổng thể thực. Không được coi 16 ID là 16 đơn vị độc lập.

Code kiểm công thức variance/covariance bằng centered sums **trước** khi gọi
`compare_chain_paired_bootstrap` hiện hành; không sửa evaluator, bootstrap hay ledger.
Seed 541, 2.000 whole-group draws, percentile 95% CI, ID-weighted mean.
JSON CLI xuất bảng đầy đủ `n_rows/n_log_rows/n_groups/mean_delta/ci95_low/ci95_high`
và analytic variance; các CI đã chạy nằm ở artifact AP541. Test algebraic không
phụ thuộc may rủi của độ rộng CI; test CI chỉ bổ sung và dùng seed cố định.

## Ý nghĩa và giới hạn

- Ghép đúng `(split, verbatim ID, mode)` rồi resample **cùng nhóm ở cả hai cấu hình**.
  Fixture chỉ có split synthetic và null mode. Đổi thứ tự dòng không đổi kết quả;
  thay assignment cost theo ID làm đổi covariance. Không tự hoán vị ID trong log thật.
- Hai bảng marginal giống nhau không đủ khôi phục uncertainty của paired delta.
  Đây là bằng chứng phương pháp cho week05:39 (C2-mix) và :44 (bảng
  accuracy/cost/latency), **không** hoàn tất benchmark hay chứng minh C2-mix rẻ hơn.
- Khác AP517: estimand ở đây là **mean paired cost delta**, không phải difference
  of marginal p95 hoặc p95 của per-ID delta. Không tính p95 trong đối chứng này.
- Không API, không telemetry thực, không labels thật, không thay ba tầng/routing.
  Uncertainty và ranking thực tế vẫn chờ log đo đủ cặp, manifest và kiểm độc lập.
