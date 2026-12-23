# AP321 — Selection do cơ chế dừng Verify (offline)

Chạy từ repo root:

```bash
.venv/bin/python -m examples.chain_stopping_selection_offline
.venv/bin/python -m pytest tests/test_chain_stopping_selection_offline.py tests/test_chain_retry_sweep_offline.py -q
```

Replay **run_chain thật**, C2, client giả với tape immutable khóa trước; không API,
model local hay đo wall-clock. Sáu ID synthetic, hai nhóm easy/hard; ngân sách
0/1 nghĩa là retry tối đa, tương ứng tối đa 1/2 vòng Verify. Analyze/Solve/Verify
có latency synthetic lần lượt 1/2/1 giây. Mỗi retry cộng 3 giây. Cost/usage
không được cung cấp nên unknown/null, không phải giá hay benchmark thật.
Oracle đáp án độc lập khóa trước, chỉ chấm sau replay; Verify không phải gold.

## Bảng observed và histogram: khác thành phần nhóm

| Retry budget | Verify loops | ID thành viên | n | Coverage correctness | Accuracy | Tổng latency synthetic (s) |
|---|---|---|---:|---:|---:|---:|
| 0 | 1 | cả 6 ID | 6 | 5/6 | 2/5 | 24 |
| 1 | 1 | easy-a, easy-b | 2 | 2/2 | 2/2 | 8 |
| 1 | 2 | hard-rescue, hard-stuck-a, hard-stuck-b, hard-unknown | 4 | 3/4 | 1/3 | 28 |

Histogram count budget 0: `{1: 6}`; budget 1: `{1: 2, 2: 4}`.
Hai bin ở budget 1 **không cùng ID**: câu dễ được Verify chấp nhận sớm;
câu khó bị bác và tiếp tục Solve cùng feedback. hard-unknown vẫn nằm trong
histogram, latency và mẫu số coverage, không bị ngầm tính sai hoặc loại ID.
Mean latency theo hai bin là 4 và 7 giây; tổng latency 8 và 28 còn phụ thuộc n.

Accuracy conditional giảm 1 xuống 1/3 không chứng minh retry gây hại: chính
stopping chọn thành viên của bin. Latency conditional cao hơn cũng không tự
ước lượng retry làm chậm bao nhiêu **trên cùng tập câu**. Ở tape này thêm bước
thật sự tốn thời gian synthetic, nhưng phải đối chiếu ghép cặp để định lượng.

## Bảng paired: cùng ID, hai ngân sách khóa trước

| ID | Correct budget 0 → 1 | Latency 0 → 1 (s) | Delta (s) |
|---|---|---|---:|
| easy-a | true → true | 4 → 4 | 0 |
| easy-b | true → true | 4 → 4 | 0 |
| hard-rescue | false → true | 4 → 7 | 3 |
| hard-stuck-a | false → false | 4 → 7 | 3 |
| hard-stuck-b | false → false | 4 → 7 | 3 |
| hard-unknown | null → null | 4 → 7 | 3 |

Cùng 5 ID có correctness ở cả hai ngân sách: accuracy 2/5 → 3/5 (+0,2),
một câu được cứu, không câu nào thoái lui trong fixture này (không giả định
monotonic cho model thật). Cả 6 ID có latency: tổng 24 → 36 (+12), trung bình
4 → 6 (+2 giây). Đây là hiệu ứng đổi ngân sách **trong replay khóa trước**,
không phải hiệu ứng nhân quả suy từ chênh lệch conditional means hay kết quả
khái quát cho dữ liệu thật. Thành phần nhóm dừng và so sánh paired phải báo riêng.

Hand ledger: budget 0 có 6×3=18 lời gọi; budget 1 có 2×3+4×5=26; tổng 44.
Latency tổng hai ngân sách 24+36=60 giây synthetic. Test kiểm trace/ledger,
prefix chung, feedback, oracle không điều khiển stopping và hoán vị thứ tự ID.
Unknown latency làm tổng tương ứng null; ID vẫn giữ. Output có hash tape/oracle.

## Phạm vi mới và giới hạn week05:44,62

- AP189/AP283 quét ngân sách retry; task này không lặp sweep rộng mà tạo nhân
  chứng selection theo stopping và bảng paired tách biệt trên cùng tape.
- AP203/AP288 đối chứng oracle; oracle riêng ở đây chỉ giữ ranh giới scoring,
  không làm lại thí nghiệm chất lượng verifier.
- AP208/AP265 xét đồng thời bước chậm/tail latency; ở đây không mô hình hóa
  tương quan tail, chỉ cộng latency synthetic để thấy thành phần bin khác nhau.
- `eval/chain_eval.py` tổng hợp histogram/mean loops theo record có số vòng;
  accuracy chỉ trên correctness bool của record valid, vì vậy phải đọc kèm
  coverage, validity, ID/thành phần nhóm và cấu hình ngân sách. Không sửa metric
  production hoặc parser. Fixture này không có transport error.
- Bổ sung cách diễn giải bảng accuracy/cost/latency/vòng Verify và histogram,
  **không đóng thay kết quả tập khó thật**, không đánh dấu hoàn tất tuần 5.
  Không cần file `examples/verify_retry_budget_offline.py` vốn không tồn tại.
