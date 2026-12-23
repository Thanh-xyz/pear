# Tutor hint: triage literal offline (AP225)

Công cụ hỗ trợ checkbox [Tuần 5: Tutor hint không đưa đáp án ngay](../docs/templates/weeks/week05.md#L31)
và chuẩn bị review [20 câu/rubric 1–5, Sư phạm, agreement](../docs/templates/weeks/week05.md#L49-L51).
**Không đóng các checkbox đó**, không chấm sư phạm, không xác nhận hết leak và
không thay điểm rubric. Test chỉ dùng synthetic fixture, không chấm dữ liệu thật.

```python
from eval.tutor_review_packet import load_tutor_review_packet
from eval.tutor_hint_disclosure import triage_tutor_hint_disclosure

original = load_tutor_review_packet("trusted-original.json")
packet = load_tutor_review_packet("returned-packet.json")
triage = triage_tutor_hint_disclosure(packet, reference=original)
# Đọc triage["records"] để thấy coverage; triage["findings"] để rà candidate.
```

API deep-copy rồi gọi validator hiện hữu cho toàn bộ packet trước khi rà. Hash
không xác thực tác giả: truyền `reference` là bản gốc đáng tin để chặn nội dung
đã sửa rồi băm lại. Packet và `review_status` không bị sửa; mọi output luôn
`not_reviewed`, không có rubric score. Không network, API, key, suy luận hay
thay gold. API trả dict có thể lưu JSON riêng, không ghi vào packet.

## Matching `literal-case-sensitive-boundaries-v1`

- Chỉ mode `hint`. `full` có record `out_of_scope/full_mode`, không findings,
  không coi là vi phạm, không tính vào mẫu không thể rà.
- Bỏ whitespace ngoài cùng của gold; không đổi response/question. Gold rỗng
  hoặc thiếu (builder mặc định chuỗi rỗng): `unknown/missing_gold`.
- Grammar v1: tối đa 200 Unicode code point; chỉ chữ/số Unicode và dấu cách ASCII,
  cùng ký hiệu `+ - − * / = < > ≤ ≥ ≠ ≈ ^ ( ) . √ ∞ %`; cần ít nhất một chữ/số
  hoặc `∞`. Hỗ trợ literal như `14`, `-12.5`, `1/2`, `√2`, `α ≥ 0`, `x=12`, `π`.
  LaTeX (`\frac{1}{2}`), `$...$`, ngoặc nhọn/vuông, newline, ký hiệu ngoài
  grammar: `unsupported/unsupported_gold_literal`, kể cả response chứa nguyên văn.
  Đây là giới hạn grammar literal, không phải kiểm biểu thức hợp lệ toán học.
- So khớp nguyên văn, phân biệt hoa/thường, không chuẩn hóa Unicode/whitespace,
  không bỏ LaTeX, không tính tương đương hoặc tách nhiều đáp án.
- Nếu đầu/cuối gold là chữ/số/underscore, ký tự sát ngoài không được là
  chữ/số/underscore. Vì vậy `4` không khớp `14`, `40`, `x4` hay `4x`.
  Với gold bắt đầu bằng số, bỏ ứng viên sát sau dấu `+ - −`; với đầu/cuối số,
  bỏ mảnh số nối qua `. , /` tới chữ số (như `4.5`, `1/4`). Dấu chấm cuối câu
  không kèm chữ số vẫn cho khớp `4.`. Đây không phải tokenizer toán hoàn chỉnh.
- Tìm mọi vị trí hợp lệ. `span=[start,end]` dùng chỉ số Python Unicode code
  point, từ 0, nửa mở trong **response gốc**, không phải byte UTF-8. `matched_text`
  là lát cắt đó; `excerpt_span`/`excerpt` thêm tối đa 40 code point mỗi phía.
- Mỗi finding giữ config/id/mode/payload_hash/packet_hash. Nếu cùng literal
  khớp theo cùng quy tắc trong question, vẫn giữ finding và đặt
  `present_in_question=true`; không bỏ candidate, không kết luận chắc chắn leak.

## Coverage và giới hạn

`n_total`, `n_hint`, `n_eligible` (hint có gold hỗ trợ), `n_unscannable`
(hint unknown/unsupported), `n_out_of_scope` (full), `n_with_candidates`
(số mẫu hint có ít nhất một candidate) và `n_findings` (số vị trí) tách riêng.
`n_total = n_eligible + n_unscannable + n_out_of_scope`. Record `scanned` không
candidate chỉ có nghĩa không tìm literal theo grammar v1, **không phải pass**.

False positive: đáp án trùng dữ kiện đề, phủ định, ví dụ trung gian, ký hiệu
phổ biến; ngữ cảnh 40 ký tự có thể thiếu. False negative: đáp án viết bằng chữ,
biến đổi tương đương, định dạng/LaTeX khác, Unicode khác dạng, whitespace khác,
leak đường giải không chứa gold, ranh giới bảo thủ hoặc gold thiếu/không hỗ trợ.
Reviewer phải đọc packet/ngữ cảnh đầy đủ và chấm riêng theo quy trình hiện hành.

Kiểm: `.venv/bin/python -m pytest tests/test_tutor_hint_disclosure.py tests/test_tutor_review_packet.py`.
