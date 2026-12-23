# AP141 — numeric signature cho chữ số viết liền (offline)

## Phạm vi sửa

`src/cache.py` nhận toàn bộ dãy chữ số dù nằm sau chữ cái hoặc `_`.
Ví dụ `x2`, `a_2`, `2x`, `12cm` đều có signature chứa chữ số;
`x12` phải cho `("12",)`, không phải hậu tố `("2",)`.
Vì vậy `x12/x22` cũng bị từ chối dù hậu tố giống nhau.
Không sửa `normalize_math_text`, threshold mặc định 0.95 hay dataset.

Chính sách là lexical, bảo thủ: chữ số trong tên biến, chỉ số, mã định danh
và cạnh đơn vị đều có ý nghĩa đối với guard. Dãy chữ số được giữ theo thứ tự,
dấu âm ASCII và decimal comma/dot giữ quy tắc cũ (comma thành dot).
Phân số vẫn là các thành phần số riêng; LaTeX không được diễn giải thành AST.
Không chuẩn hóa tương đương đại số, không phân biệt đầy đủ vai trò biến/đơn vị,
không tuyên bố bảo toàn mọi biểu thức toán. Các chuỗi khác toán học nhưng có
cùng signature vẫn có thể semantic-hit nếu encoder cho điểm đủ cao.

## Regression synthetic

`tests/test_cache_attached_numbers.py` dùng encoder cố định `[1, 0]` để mọi
cặp có cosine 1. Tám cặp: `x2/x3`, `a_2/a_3`, `2x/3x`, `12cm/13cm`,
`x12/x13`, `x12/x22`, `a_12/a_22`, `x123/x223`.
Guard bật phải miss và ghi nhận mismatch; exact-hit không đổi và paraphrase
cùng số vẫn hit. Guard tắt chỉ dùng trong test đối chứng synthetic để minh họa
rủi ro; không thay cấu hình production. Bảy kiểm tra signature bổ sung bao phủ
ký hiệu viết liền với decimal, âm, phân số, LaTeX và nhiều dãy chữ số.

```bash
.venv/bin/python -m pytest tests/test_cache_attached_numbers.py tests/test_cache_number_guard_example.py
```

Yêu cầu tuần 5 dòng 55–56 trong brief được bổ sung ở **mức regression**,
không phải chứng nhận cache an toàn toàn bộ. Ô checklist thật vẫn mở đến khi
có đánh giá trên cặp đã review; cần coordinator/reviewer kiểm độc lập.
AP110 và ma trận integer/decimal/fraction/negative/LaTeX hiện có được giữ nguyên.
