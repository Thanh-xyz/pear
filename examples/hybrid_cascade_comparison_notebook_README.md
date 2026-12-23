# AP291 — Giao diện ghép cặp hybrid/cascade offline

[Notebook](../notebooks/hybrid_cascade_comparison_offline.ipynb) gọi đúng một lần
`run_example()` và `comparison_tables(payload)` của
[AP147](hybrid_cascade_comparison_README.md). Các hàm presentation
`build_views`, `filter_cached`, `draw_charts` nằm trực tiếp trong cell thiết lập
của notebook (sửa AP7013 theo kết luận FIX AP291); không còn import helper
`notebooks/hybrid_cascade_comparison_view.py` ngoài hợp đồng AP291 cũ.
Chúng chỉ tạo view, đối soát bằng helper harness và vẽ; không triển khai lại router,
quy tắc chấp nhận, gold hay threshold. Năm ID cố định không dùng RNG (seed null),
hash fixture và từng scenario hiển thị cùng branch của cả hai policy.

```bash
.venv/bin/python -m pytest tests/test_hybrid_cascade_comparison_notebook.py tests/test_hybrid_cascade_comparison_example.py tests/test_hybrid_cascade.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/hybrid_cascade_comparison_offline.ipynb --inplace
```

## Đọc giao diện

- 10 policy-ID rows, 5 ID ghép cặp; transport ledger thực thi 15 call baseline,
  10 call hybrid. Verify tính một call. Hai ID `hard_direct_2`, `easy_direct_2`
  ở hybrid có local=0, Flash=0, Pro=1, không tính phần stream chưa gọi.
- `calls_avoided = cascade − hybrid` (tổng 5). Các delta cost/latency là
  **hybrid − cascade**. Câu dễ đi Pro có delta dương dù tránh một call.
- Router ledger riêng: baseline không chạy router, hybrid 5 router calls;
  overhead synthetic 0.625 s và 0.0025 USD. Model và router cộng đúng một lần.
- `unknown_0` thiếu telemetry một model call mỗi policy: giữ `None`/null ở
  tổng từng câu, delta và tổng policy; known subtotal không phải tổng hoàn chỉnh.
  Không dùng pandas `sum()` mặc định skip-null để thay quy tắc harness.
- Đổi `selected_policy`/`selected_id` và chạy cell selector để lọc cache,
  không gọi lại cascade/router. ID/policy không tồn tại cho bảng rỗng.
  Mẫu tự chọn luôn `not_reviewed`. Không in prompt/response hay dataset thật.
- Hai figure / bốn axes có đơn vị, legend, gốc 0, mẫu số 5 ID/10 policy-ID rows.
  Biểu đồ telemetry tách model/router, bỏ điểm unknown với nhãn `total null`,
  không giả unknown là zero; hai row unknown vẫn có router component đã biết.
  Chart full fixture không đổi mẫu số theo selector. `plot_data` chứa bảng vẽ
  để test đối chiếu payload, không chỉ kiểm có ảnh.

## Ánh xạ yêu cầu và giới hạn

- [week04:43](../docs/templates/weeks/week04.md): minh họa câu khó direct-Pro;
  câu dễ bị đưa thẳng Pro cho thấy tránh call không đảm bảo tiết kiệm.
- [week04:44](../docs/templates/weeks/week04.md): latency cộng dồn model và router,
  không coi metadata khai báo là elapsed/network wall-clock.
- [week04:51](../docs/templates/weeks/week04.md): **chưa chọn router chính cho proxy**.
  Cần val thật ghép cặp, nhãn review, chất lượng, chi phí/latency thực và lỗi route.

Chỉ đóng phần giao diện/minh họa và đối soát offline. **AP147 đang blocked không
được phân xử, tự duyệt hay chuyển trạng thái bởi AP291.** Không có benchmark thật,
không chứng nhận correctness; giá API/latency mạng thật vẫn unknown/null.
