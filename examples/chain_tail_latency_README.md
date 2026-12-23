# AP208 — ghép latency và p95 của chain (offline)

Bằng chứng **phương pháp thống kê** cho [week05, dòng 44](../docs/templates/weeks/week05.md#L44)
(accuracy, cost/câu, latency p50/p95 và verify của C0/C1/C2/C2-mix), có thể
dẫn lại trong báo cáo/slide tuần 8. Không thay bảng benchmark thật; ví dụ chỉ
dùng **một C2 cố định**, không chọn cấu hình hay quét retry budget.

Chạy từ root:

```bash
.venv/bin/python -m examples.chain_tail_latency_offline
.venv/bin/python -m pytest tests/test_chain_tail_latency_offline.py -q
```

## Thiết kế khóa trước

100 request, mỗi request cùng câu hỏi/response/verdict giữa hai lịch, chạy
`run_chain(config="C2", max_verify_retries=0)` với Analyze → Solve → Verify
pass ngay. Mỗi bước có 90 latency 1 giây và 10 latency 10 giây:

- `aligned`: cả ba bước chậm trên request 000–009.
- `disjoint`: Analyze chậm 000–009, Solve chậm 010–019, Verify chậm 020–029.

Chỉ ghép latency thay đổi; prompt, tier, response, verdict, số vòng verify và
300 lượt gọi/lịch giống nhau. Client giả trả `latency_s`, không ngủ, không
đo clock, không API hay đọc key. Usage/cost/giá thực là **unknown**.

## Đơn vị và phép tính

Các bảng pandas dùng **giây synthetic**. Với mỗi request, tổng strict ba
`StepTrace.latency_s` được đối soát với response ledger và `ChainResult.latency_s`.
Đây là **proxy end-to-end tuần tự**, không phải end-to-end wall-clock thực:
không bao gồm router, queue ngoài telemetry, parse, orchestration hay network overhead.

Quantile dùng `pandas.Series.quantile(q, interpolation="linear")`, tức nội suy
giữa các order statistic tại vị trí `(n_known - 1) * q`, chỉ trên giá trị biết.
Không cộng quantile để ước lượng quantile của tổng:

| Lịch | p50 tổng/request | p95 tổng/request | tổng p95 từng bước |
|---|---:|---:|---:|
| aligned | 3 | 30 | 30 |
| disjoint | 3 | 12 | 30 |

Aligned có 90 tổng 3 và 10 tổng 30; disjoint có 70 tổng 3 và 30 tổng 12.
Mỗi bước vẫn p50=1, p95=10. Việc hai cột cuối bằng nhau trong aligned là tính
chất fixture này, **không phải công thức tổng quát**, cũng không khẳng định
tổng p95 là một cận phổ quát. Marginal không xác định phân bố của tổng;
sự phụ thuộc/ghép giữa bước ảnh hưởng tail latency.

## Missing và giới hạn

Lần chạy thứ hai đặt Analyze request 099 thành `None` ở **cả hai lịch**.
Không điền 0: tổng request đó unknown; coverage request = 99/100, Analyze
= 99/100, Solve và Verify = 100/100. p95 biết vẫn 30 và 12, nhưng là
**known-only**, không khẳng định p95 đầy đủ khi thiếu telemetry; không giả
định missing ngẫu nhiên. `sum_step_p95_known_s` cũng là tổng quantile known-only
của từng bước, không suy ra quantile toàn bộ hay cohort complete-case.
Nếu một bước hoàn toàn unknown, quantile và tổng p95 giữ NaN (unknown), coverage
có thể là 0 vì đó là số đếm đã biết. Trong bảng evidence gốc giữ `None`.

Test khóa trước giá trị tail, kiểm marginal và số missing từng bước, so sánh
toàn bộ ledger/result sau khi bỏ riêng latency, và đối soát từng trace/tổng.
Đây không phải đo tốc độ model, inference thành công thật, accuracy hay billing;
không thay định nghĩa routing/ba tầng, không đại diện traffic thực.
