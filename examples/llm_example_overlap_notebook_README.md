# AP260 — giao diện kiểm chứng AP218 offline

Mở `notebooks/86_llm_example_overlap_offline.ipynb`, chọn kernel Python của `.venv`,
Restart & Run All từ repo root hoặc `notebooks/`. Logic trình bày trong
`notebooks/llm_example_overlap_offline.py`; quy tắc duy nhất được import từ
`eval.llm_example_overlap.validate_example_overlap`, không sửa validator.

Hỗ trợ week04 dòng 31: kiểm provenance cấu trúc sáu mẫu train, 2 dễ/2 vừa/2 khó,
và tín hiệu giao nhau ID/nội dung chính xác/nhóm trong phạm vi caller cung cấp.
Hỗ trợ week08 dòng 33: bằng chứng chuẩn bị Run All offline, không phải đánh giá router.
Không đọc dataset thật, nhãn val/test, few-shot thật, không chọn prompt hoặc sửa gold/split.

Chín fixture synthetic xác định: sạch, va chạm ID, câu hỏi, nhóm, kết hợp,
ID evaluation không hợp lệ, provenance không hợp lệ, phạm vi rỗng, nhóm unknown.
SHA-256 dùng UTF-8 JSON canonical (`sort_keys=True`, `ensure_ascii=False`,
`separators=(',', ':')`); digest input snapshot hợp lệ được kiểm ở caller.
Validator vẫn báo `snapshot_digest_verified=False`, không giả vờ tự xác minh bytes.

Bảng summary tách số findings, số ID example/evaluation đã biết bị ảnh hưởng,
mẫu số examples/evaluation và group coverage. Với lỗi gate, ID không được helper
phát ra không bị suy diễn là ID sạch. Bảng provenance child findings tách riêng,
không cộng hai lần vào biểu đồ. FAIL dự kiến là dữ liệu bằng chứng, không phải lỗi
kernel; ngoại lệ bất ngờ được để propagate. Mọi hàng mặc định `not_reviewed`.

Cell cuối cho sửa `finding_kind`, `record_id`, `scenario` (None = tất cả,
chuỗi rỗng là giá trị lọc chính xác). Lọc trả bản sao của cache, không gọi lại audit.
Nội dung, nhóm và hashes được hiển thị để rà soát; việc xem không ghi trạng thái review.

Giới hạn: exact equality không phát hiện diễn đạt lại, tương đương toán học hoặc
trùng ngữ nghĩa. Thiếu nhóm và scope rỗng không chứng nhận sạch. Kết quả synthetic
không đóng nghiệm thu provenance cho sáu few-shot thật và không thay AP188/AP201.
Các scenario lặp lại cùng fixture không phải mẫu độc lập của dataset.

Kiểm: `.venv/bin/python -m pytest tests/test_llm_example_overlap_notebook.py tests/test_llm_example_overlap.py -q`.
