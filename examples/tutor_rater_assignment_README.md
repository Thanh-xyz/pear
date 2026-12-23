# AP529 — phân công người chấm (offline, synthetic only)

Đây **không phải chấm Tutor thật**, không có self-rating/human/LLM-judge thật.
Không gọi mạng hay model. Packet và phiếu synthetic luôn `not_reviewed`, kind
`fixture`; không đổi packet-v1, rubric, gold hay importer của review thật.

## Chạy từ repo root

```bash
.venv/bin/python -m examples.tutor_rater_assignment_offline
.venv/bin/python -m pytest tests/test_tutor_rater_assignment_offline.py tests/test_tutor_rater_assignment_notebook.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/tutor_rater_assignment_offline.ipynb
```

CLI có `--output-dir <thư-mục-mới>` để lưu `fixture.json` và `result.json`
(exclusive-create, không ghi đè). Notebook import cùng harness, không chép luật
audit. Packet/score validation dùng API chung trong `eval/`.

## Thiết kế và mẫu số

Cố định mode `full`, rubric `week05-v1`, 4 bài ID chuỗi `001`–`004`, hai cấu
hình A/B và hai người chấm synthetic. B-A = +1 điểm trong mọi ô bài/người chấm.
Người dễ chấm A=4, B=5; người nghiêm chấm A=1, B=2. Bốn tiêu chí giữ nguyên;
fixture lặp cùng số ở cả bốn, **không phải bốn phép đo độc lập**. Bảng mặc định
chỉ xét `correctness`; `analyze_panel(..., criterion=...)` chọn tiêu chí khác.

* `unbalanced`: mỗi cấu hình có 4 phiếu/4 bài; A nhận 3 phiếu dễ + 1 nghiêm,
  B nhận 1 dễ + 3 nghiêm. Mean A=3.25, B=2.75; thô B-A=-0.5. Cùng tập bài
  nhưng không có cặp cùng bài/người chấm: delta ghép là null.
* `crossed`: 16 phiếu, 4 bài, 8 cặp bài/người chấm. Mean A=2.5, B=3.5;
  delta ghép B-A=+1 (8 cặp, 4 bài, 2 người chấm).
* `no_overlap`: A chỉ người dễ, B chỉ người nghiêm; 8 phiếu/4 bài,
  không có cặp, delta ghép null, trạng thái `not_identifiable_no_pairs`.

Bảng coverage người chấm × cấu hình luôn hiện đủ ô. Không quan sát: số phiếu
và số bài bằng 0 nhưng **điểm là null**, không phải 0 điểm. Số bài duy nhất,
số phiếu, số cặp hợp lệ và số bài có cặp báo riêng. Mỗi cặp quan sát có trọng
số bằng nhau; khi số người chấm/bài khác nhau, đây không phải mean đều theo bài.
Chỉ mô tả các ô quan sát; không khớp mô hình độ nghiêm, không điền ô thiếu,
không ngoại suy hiệu ứng cấu hình, không CI/p-value hoặc khẳng định nhân quả.
Thang ordinal 1–5 được dùng như điểm số mô tả, không giả định khoảng cách tâm lý.

Hash fixture/packet/result và seed 529 (liệt kê xác định, không lấy mẫu ngẫu nhiên)
truy nguyên output. Test hoán vị, dịch điểm trong miền, trùng định danh, thiếu
ô và thiếu giao nhau. Không dùng delta này để hiệu chỉnh điểm thật.

Đối chứng hỗ trợ ô so độ đồng thuận week05:51 (và truy nguyên week07:51),
**không đo agreement người–judge thật**, không đóng yêu cầu 20 câu/two modes
ở week05:49–50; thiên vị cùng họ model và panel thật vẫn chưa được kiểm.
