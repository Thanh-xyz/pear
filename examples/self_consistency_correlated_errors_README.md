# AP202 — đối chứng phụ thuộc lỗi, offline

Chạy từ repo root:

```sh
.venv/bin/python -m examples.self_consistency_correlated_errors_offline
.venv/bin/python -m pytest tests/test_self_consistency_correlated_errors_offline.py
```

Không client/API, không key, không RNG (seed `null`). Fixture finite v1 có 8 câu,
gold chuỗi `42` khóa trước khi chạy. Hai chế độ dùng cùng ID/gold, prompt,
temperature, metadata mỗi call và lịch Flash/Pro đầy đủ (kể cả call không tới).
Chỉ thay cấu trúc ba phiếu local. Sáu câu treatment cân bằng theo vị trí phiếu;
hai câu control giống nhau buộc đi Flash và fallback Pro. Đây không phải mẫu IID.
Ở treatment dispersed, một phiếu đúng/câu và hai phiếu sai **khác nhau**;
concentrated có bốn câu cùng sai ba phiếu và hai câu cùng đúng ba phiếu.

| Kết quả trên 8 câu/chế độ | dispersed | concentrated |
|---|---:|---:|
| Đúng từng vị trí local (mỗi vị trí /8) | 2, 2, 2 | 2, 2, 2 |
| Cùng sai từng cặp vị trí (mỗi cặp /8) | 4, 4, 4 | 6, 6, 6 |
| Cùng đáp án sai từng cặp (mỗi cặp /8) | 0, 0, 0 | 4, 4, 4 |
| Accepted-correct (/8) | 7 | 3 |
| Accepted-wrong (/8; /7 nếu chỉ xét accepted) | 0 | 4 |
| Escalated khỏi local (/8) | 8 | 2 |
| Fallback không consensus (/8) | 1 | 1 |
| Final correct, gồm fallback (/8) | 8 | 4 |
| Calls local/Flash/Pro | 24/24/3 | 24/6/3 |
| Tổng calls | 51 | 33 |
| Cost USD synthetic | 0.564 | 0.384 |
| Latency giây synthetic cộng dồn | 84 | 48 |

Dùng trực tiếp `run_self_consistency_cascade(k=3, min_votes=2)`, không đổi code
sản xuất/threshold. Accepted chỉ là có consensus ở tầng kết thúc; correctness
so với gold synthetic, không suy từ consensus. Escalated là có gọi Flash, có thể
đồng thời accepted hoặc fallback: các cột không phải nhóm loại trừ nhau.
Fallback là không consensus ở cả ba tầng, trả phiếu Pro cuối; control này đúng
gold nhưng **không** thuộc accepted-correct. Không có response missing/error.

JSON stdout chứa fixture đầy đủ, SHA-256 canonical JSON, từng result/trace,
bảng summary với count/denominator/rate, tổng call/cost/latency. Gold và mọi
lịch tiềm năng nằm trong hash, không chỉ các call thực gọi. Test chặn network,
kiểm fixture không bị sửa và đối soát telemetry từng call/từng trace.

**Giới hạn:** đây là đối chứng được dựng, không đo hoặc suy mức tương quan của
model thật. Dispersed không có nghĩa độc lập. Thiết kế đồng thời thay sự trùng
lỗi và trùng đáp án sai; không tuyên bố tách riêng hai hiệu ứng. Cost/latency
là metadata giả lập có sẵn, không phải billing/thời gian mạng. Chỉ thực thi
thuật toán cascade thật với generator giả; chưa xác nhận cascade model live.
Không sweep ngân sách AP102, không thay thế phân tích AP127/AP186.
