# AP457 — guard từ vựng cho dấu trừ U+2212 (offline)

Chạy từ root repo:

```bash
.venv/bin/python -m pytest tests/test_cache_unicode_minus_guard.py -q
.venv/bin/python -m py_compile src/cache.py
git diff --check
```

`extract_number_signature` giữ dấu `−` U+2212 ngay sát chữ số, kể cả
số nguyên, thập phân chấm/phẩy; dấu phẩy vẫn đổi thành chấm **chỉ trong
chữ ký**. Chọn bảo thủ: `−2`, `-2` ASCII và `2` có ba chữ ký khác nhau.
Không chuẩn hóa câu hỏi, đáp án, hay exact key; exact lookup vẫn chỉ gộp
whitespace và không gọi encoder.

Fixture encoder luôn trả `[1, 0]`: cosine bằng 1, nhưng cặp cùng khuôn
đổi `−2` thành `2` (và chiều ngược lại) bị từ chối khi bật
`require_same_numbers=True`. Đối chứng tắt guard cho semantic hit. Các ca
ASCII, thập phân và nhiều số kiểm hồi quy dấu/thứ tự; ca exact kiểm payload
nguyên văn và encoder bypass qua public `put/get`.

Đây là **guard từ vựng bảo thủ, không chứng minh tương đương toán**.
Không coi en dash/em dash/fullwidth hyphen là dấu âm; không phân tích
phép trừ nhị phân hay biến đổi biểu thức. Ví dụ `5−2` cho `("5", "−2")`,
`5 − 2` cho `("5", "2")`, không đánh giá chúng thành `3`.
Dấu âm cách chữ số (`− 2`) chưa được nhận diện. Các giới hạn này không
cho phép suy rằng hai câu cùng chữ ký có cùng nghĩa/đáp án.

Đối chiếu yêu cầu semantic cache và cặp gần giống đổi số/đáp án tại
`docs/templates/weeks/week05.md:55–56` (ngữ cảnh brief đã trích), regression
này chỉ hoàn thiện ca an toàn offline cho dấu U+2212; **chưa có bộ 100
paraphrase thật**, không nghiệm thu benchmark thật hay tích hợp tuần 6.
Không đổi threshold, runtime pins, gold/split và không gọi API/live model.
