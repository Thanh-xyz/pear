# AP439 — giao diện notebook lookup-only

[Notebook](../notebooks/cache_lookup_scaling_offline.ipynb) import trực tiếp
`examples.cache_lookup_scaling_offline.run_benchmark`; không chép logic cache,
không encoder/model/API. Xem [hợp đồng harness](cache_lookup_scaling_README.md).

Từ repo root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/cache_lookup_scaling_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_cache_lookup_scaling_notebook.py tests/test_cache_lookup_scaling_offline.py -q
git diff --check
```

Mặc định 16/128/512 entries, dimension 32, seed 120, warmup 3, repeats 30:
9 tổ hợp exact_hit/semantic_hit/miss, mỗi tổ hợp dùng cache mới. Harness kiểm
đúng entry/hit/miss trước đo và sau mọi lookup; forbidden_encoder chặn encode.
Bảng n/p50/p95 ms riêng từng tổ hợp, hash fixture đầy đủ và provenance code/máy.
Một figure, ba panel có trục y độc lập được ghi rõ, legend p50/p95 và mẫu số.
Clock xác định tạo bảng riêng n=4, samples 1/2/3/4 ms, p50=2.5, p95=3.85 ms;
không coi bảng đó là phép đo tốc độ.

Đây là thời gian thực cục bộ lookup-only trên fixture synthetic, không phải
end-to-end có encoder/mạng. Không chứng nhận SLA production, không kết luận
đạt mục tiêu <50 ms, không suy scaling tiệm cận từ ba điểm. Không assertion
ngưỡng tốc độ trên đồng hồ thật. Hash tái tạo input, không tái tạo timing.
Chỉ đóng tiểu mục giao diện đo offline tuần 5; pipeline tích hợp tuần 6 còn
cần instrumentation riêng. Không sửa benchmark/cache hoặc threshold thật.

Notebook không ghi file phụ khi Run All. Các biến `real`, `summary`, `control`,
`provenance` sẵn cho demo offline; không trộn các loại query vào p95 chung.
Mẫu tự chọn mặc định `not_reviewed`.
