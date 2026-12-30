# Chain C0/C1/C2/C2-mix trên 22 câu khó của val (30/12/2026)

Groq Free, solve tier `pro`. Records: `data/processed/audits/2026-12-30/chain-val-live-supplement/` (run gốc 27/12 + chạy bù 24 dòng bị lỗi do trần lời gọi, xem `provenance.json`). Bảng: `report/results/chain-val-live-20261230-adjudicated/`.

Cột đúng/chấm được gộp grader `strict-output-v3` (với answer_type suy từ id) và xét tay. **Phần xét tay do AI (Claude) làm, chưa có người duyệt** (`report/results/chain-val-live-20261230/adjudication_ai.csv`, 31 dòng).

| Cấu hình | Đúng/chấm được | Nhãn 2 | Nhãn 3 | Lỗi/timeout | Cost/câu mô hình hoá (USD) | Verify TB |
|---|---|---|---|---|---|---|
| C0 | 13/19 | 11/12 | 2/7 | 0 | 0,00027 | 0 |
| C1 | 10/19 | 9/12 | 1/7 | 0 | 0,00067 | 0 |
| C2 | 14/20 | 10/12 | 4/8 | 1 | null (thiếu 1) | 1,14 |
| C2-mix | 8/16 | 6/9 | 2/7 | 4 | null (thiếu 4) | 1,0 |

So cặp với C0 (câu cả hai chấm được): C1 +0/−3 (n=19), C2 +2/−2 (n=19), C2-mix +1/−3 (n=15). **Chưa có bằng chứng chain cải thiện accuracy**; mẫu quá nhỏ.

Giới hạn:
- Không chấm: `train-1111`, `train-4186`, `train-6025` (đề/bản dịch mơ hồ, cần người duyệt gold); lỗi/timeout không tính là sai.
- Latency ghi trong record gồm cả chờ giới hạn rpm 1 nên **không dùng làm latency p50/p95 của chain**.
- Chi phí là mô hình hoá theo giá niêm yết; hoá đơn thật không xác minh. Chưa xác minh lại gói Groq Free.
- Trace: chưa đọc để sửa prompt.
