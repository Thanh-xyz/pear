# T5 — Report numbers check

- Thời điểm chạy: 2026-12-20 (Asia/Ho_Chi_Minh; thời gian cụ thể không được ghi lại).
- Lệnh: `.venv/bin/python scripts/check_report_numbers.py --json --strict --reports report/draft.md report/slides_outline.md` (chạy đúng một lần; exit code 2).
- Tag PENDING/TODO: tổng 112 — `report/draft.md`: 95 (TEST 51, VAL 44); `report/slides_outline.md`: 17 (TEST 11, VAL 5, TODO/other 1). Phân loại gộp: TEST 62, VAL 49, other 1.
- Liên kết ảnh hỏng: 0. Checker không tìm thấy liên kết ảnh để kiểm (checked 0).
- Đối chiếu số với `report/results/`: **không đối chiếu được** vì thư mục không tồn tại. Khớp 0, lệch 0; số này là số mục được kiểm và phát hiện, không phải kết quả đối chiếu.
- Kết luận checker: `FAIL`; tag PENDING/TODO còn lại. Không sửa báo cáo, script hoặc dữ liệu kết quả.
