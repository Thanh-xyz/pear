# AP207 — Cách B: self-verify confusion, offline

Phạm vi: [week04:42](../docs/templates/weeks/week04.md#L42) (model rẻ tự
kiểm CÓ/KHÔNG rồi chuyển tầng) và [week04:44](../docs/templates/weeks/week04.md#L44)
(latency cộng dồn). Hoàn tất **chẩn đoán offline**, **chưa đánh giá self-verify
trên val**, không tick chạy thật hoặc thay định nghĩa ba tầng/nhãn routing.

```bash
.venv/bin/python -m examples.self_verify_confusion_offline
.venv/bin/python -m pytest tests/test_self_verify_confusion_offline.py -q
```

## Thiết kế

8 tape synthetic khóa trước, không RNG, không câu hỏi/gold thật. Gọi chính
`run_self_verify_cascade` qua generator giả; không `run_chain`, không AP202
self-consistency/voting và không AP203 oracle-driven retry. Generator chỉ nhận
tape thực thi; bảng oracle tách riêng, chỉ gắn correctness sau khi cascade trả
kết quả. Không đổi tape theo correctness hoặc verifier feedback.

Các ca: false accept, false reject gây hại ở tầng sau, verdict không parse được,
answer rỗng với CÓ, repair, unknown được accept, Pro sai và Pro unknown. Pro là
terminal fallback, **không kiểm lại**, không đồng nghĩa đúng. CÓ không phải gold;
KHÔNG không có nghĩa answer sai. Empty/missing correctness là unknown chứ không
phải model sai hoặc nhãn 3. Test đảo oracle bảo đảm trace không đổi.

## Kết quả cố định và mẫu số

| Tầng | Generate | Verify | Correctness known / unknown của verify |
|---|---:|---:|---:|
| local | 8 | 8 | 6 / 2 |
| flash | 6 | 6 | 6 / 0 |
| pro | 2 | 0 | không có verdict |

JSON báo đầy đủ ma trận verdict × correctness từng tầng rẻ, gồm cả ô 0; mẫu số
là **verification events ở tầng đã đến**, không phải mọi câu × mọi tầng. Pro
không nằm trong ma trận verdict. Local: CÓ = 1 incorrect + 2 unknown;
KHÔNG = 1 correct + 3 incorrect; unparseable = 1 correct. Flash:
CÓ = 3 correct + 1 incorrect; KHÔNG = 1 incorrect; unparseable = 1 incorrect.

Kết quả cuối: 3 correct, 3 incorrect, 2 unknown / 8 ca; accuracy trên known
là 3/6, không suy rộng ra dữ liệu thật. `final_rows` nối ID với tầng cuối,
correctness cuối và latency để thấy false accept dừng sớm sai; false reject
chuyển từ lời giải đúng sang kết quả sai; unknown không bị gán sai.

30 lời gọi tổng; latency metadata giả: local 1 s/call, flash 2 s/call,
Pro 4 s/call, cộng cả generate và verify = 48 s cho 8 ca, theo ca
`[2,6,6,6,10,2,6,10]`. Đây là **synthetic latency**, không phải thời gian API hay
benchmark. Thiếu metadata thì tổng là null, không phải 0. Giá/cost/usage thật
chưa biết (`null`); không giả định miễn phí. Output có fixture, oracle và execution
SHA-256 để tái lập, trace gốc và ledger prompt để kiểm lịch gọi.

Giới hạn: fixture chủ đích minh họa lỗi, không ước lượng tỉ lệ false accept/reject
ngoài fixture; correctness chỉ là bảng review synthetic, không xác minh lập luận
thực. Chưa gọi API, chưa đánh giá val, chưa đo latency/cost thật.
