# Ghép cặp hybrid Way C với cascade thuần (AP147 / tuần 4)

Chạy offline, không cần key:

```bash
.venv/bin/python -m examples.hybrid_cascade_comparison_offline
.venv/bin/python -m pytest tests/test_hybrid_cascade_comparison_example.py tests/test_hybrid_cascade.py
```

`run_example()` import-safe trả JSON nghiêm ngặt; `comparison_tables(payload)` trả bảng
pandas ghép cặp và tổng theo policy, dtype object giữ `None`. Fixture có 5 ID cố định,
hash SHA-256 từng scenario và toàn fixture, cờ `synthetic_only`, không RNG/dữ liệu thật.

## Thực thi và ghép cặp

Gọi **implementation hiện hành** `run_hybrid_cascade`; nhánh dự đoán 0 **và** 1 gọi
`run_self_verify_cascade`, dự đoán 2 bỏ local/Flash, gọi Pro một lần. Baseline gọi
cùng `run_self_verify_cascade`. Không dùng simulator skip-local-to-Flash và không
viết lại chính sách chấp nhận. Mỗi policy/question có generator, stream cursor và
sổ call riêng; stream response/metadata theo tier giống hệt nhau giữa hai policy.
Các phần stream không được gọi không tính tiền hay latency. Verify là một call riêng.

Bảng ghép cặp ghi branch, tier cuối, call từng tầng, chi phí model, latency model,
router và tổng; `calls_avoided = cascade - hybrid`, các delta khác là hybrid trừ
cascade. Có ca local, Flash, khó đi Pro, **câu dễ bị đưa thẳng Pro**, thiếu telemetry.
Sổ transport độc lập được đối chiếu từng response/tier/cost/latency với trace và tổng.

## Ý nghĩa số đo và giới hạn

- Mọi cost/latency là **metadata synthetic khai báo**, không phải giá provider,
  invoice, tốc độ router thực tế hay wall-clock mạng. Chi phí API thực tế: unknown.
- Router overhead latency được tiêm bằng clock cố định .125 s/câu qua adapter;
  router cost giả định .0005 USD/câu nằm ở sổ router riêng, **không nằm trong**
  `run_hybrid_cascade.cost_usd` (trường này chỉ cộng model). Baseline không chạy
  router nên router cost/latency bằng 0 theo thiết kế, không phải measurement thiếu.
- Tổng accounted latency = tổng model metadata + router overhead; không gọi là
  elapsed/network latency. Không cộng tổng adapter lần thứ hai.
- Thiếu cost/latency giữ null ở từng câu, delta và tổng toàn policy; known subtotal
  và số call thiếu tách riêng, không thay tổng hoàn chỉnh. Không coi null là miễn phí.
- Trên fixture này 15 → 10 model calls (tránh 5), nhưng câu dễ đi Pro đắt hơn và
  chậm hơn baseline dù ít call hơn. Không kết luận hybrid mặc nhiên tiết kiệm.
- Consensus, self-verify CÓ và Pro fallback **không chứng minh correctness**.
  Không báo accuracy hay gán nhãn thật. Threshold .5 chỉ là argument cố định của
  fixture router, không được tối ưu và không phải khuyến nghị triển khai.
- **Đánh giá validation vẫn pending**: router thật trên val ghép cặp, nhãn đã review,
  chất lượng/chi phí/latency thật, sai route và lựa chọn threshold chỉ bằng val.
  Không suy chất lượng hay xếp hạng policy ngoài lịch synthetic hữu hạn này.
