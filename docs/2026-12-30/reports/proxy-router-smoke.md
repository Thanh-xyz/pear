# Smoke proxy với router PhoBERT thật (30/12/2026)

`PROXY_ROUTER_DIR=models/phobert_router_dir PROXY_THRESHOLD=0.43` (backend int8, τ chọn in-sample trên val, 1/5 fold). 127.0.0.1:8765.

| Câu | Tầng / lý do | Kết quả |
|---|---|---|
| 12 x 8 | local, router | 96; router lần đầu 4,9 s (nạp model) |
| 12 x 8 lặp lại | cache hit exact | 0 ms |
| 12 x 9 | local, router | không dùng cache của câu 12 x 8; router 20 ms; 108 |
| Chia 24 kẹo, mode hint | local, router | gợi ý, không đưa đáp án |
| Phương trình tham số m | local (suy từ /stats) | **502 pipeline_failed** |

Giới hạn: tầng Pro/C2-mix không được router chọn trong lượt này (đã chạy qua demo trước đó khi chưa bật router); flash chưa chạy; cascade_check không bật. Router đẩy câu khó xuống local là dấu hiệu chất lượng kém, nguyên nhân 502 chưa điều tra.
