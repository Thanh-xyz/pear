# Tutor review packet (offline)

AP069 hỗ trợ phần chuẩn bị week05:49–51: khóa nội dung chấm của hai mode,
xuất phiếu trống và đưa điểm đã có vào phép tính agreement hiện hành. Không gọi
judge, không thu response held-out, không tuyên bố đã hoàn thành 20 câu hay đánh
giá sư phạm thật. Test chỉ dùng fixture tổng hợp, không phải human review.

```python
from eval.tutor_review_packet import (
    build_tutor_review_packet, export_tutor_review_packet,
    export_packet_scoring_sheet, validate_tutor_review_packet,
    compute_packet_agreement,
)

# samples: danh sách dict có id (chuỗi), config, mode (full/hint), question,
# response; gold_answer tùy chọn nhưng phải là chuỗi nếu cung cấp.
packet = build_tutor_review_packet(samples, rubric_version="week05-v1")
export_tutor_review_packet(packet, "tutor-evidence.json")
export_packet_scoring_sheet(packet, "tutor-blank.jsonl", config="C3")
```

Mỗi payload giữ nguyên ID có số 0 đầu, LaTeX/Unicode, đề, output, config, mode,
gold nếu có, rubric version và toàn bộ định nghĩa rubric. Không chuẩn hóa văn bản.
Hash SHA-256 dùng JSON UTF-8 canonical (sort keys, không khoảng trắng). Payload
không chứa điểm; packet luôn `not_reviewed`. Export từ chối ghi đè file tồn tại.

Giữ bản packet gốc đáng tin ở nơi người chấm không sửa. Khi nhận bản sao, gọi
`validate_tutor_review_packet(returned, reference=original)` trước khi dùng. Hash
không phải chữ ký hay bằng chứng tác giả; nếu kẻ sửa có thể đổi cả hash và bản
gốc thì không thể xác thực. Đổi nội dung/rubric phải tạo packet mới và chấm lại.

Phiếu trống tái sử dụng `export_tutor_scoring_sheet`; bản CSV/JSONL đó chỉ là giao
diện tiện dụng, **không thay thế packet provenance**. Giữ ID dưới dạng text nếu
dùng spreadsheet; ưu tiên JSONL để tránh tự ép kiểu/formula của spreadsheet.

Điểm trả về nằm trong danh sách riêng. Mỗi record cần các trường sau, sao chép
định danh/hash từ đúng item packet, không ghép theo vị trí:

```text
config, id, mode, payload_hash,
review_status = reviewed,
reviewer_kind = human | judge | fixture,
reviewer = định danh người/judge/fixture,
scores = {correctness, clarity, pedagogy, natural_vi}
```

Không tự điền điểm. Điểm thực phải theo rubric 1–5 và được kiểm bởi API agreement
hiện có; module không thay parser/thuật toán ghép điểm. `reviewer_kind` là khai báo
tường minh của caller, không xác thực con người. Không đổi fixture/model thành
`human`, không đánh dấu `human_reviewed` cho chúng. Hàm
`agreement_records(..., reviewer_kind="fixture")` hỗ trợ kiểm offline riêng.

Sau khi có hai phía thật: `compute_packet_agreement(packet, human_ratings,
judge_ratings, config="C3")`. Hàm yêu cầu đủ đúng tập item của config được chọn,
không trùng, đúng hash và reviewer kind, sau đó gọi `compute_judge_agreement`
với `(id, mode)` gốc. Config chọn tường minh tránh gộp C2/C3 có cùng `(id, mode)`.
Không tự bỏ item thiếu điểm, không gán lỗi response thành điểm xấu.

Kiểm: `.venv/bin/python -m pytest tests/test_tutor_review_packet.py tests/test_tutor_agreement_identity.py`.
