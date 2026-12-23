# AP572 — snapshot và lifecycle của fixture replay (offline)

Chạy từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest tests/test_tutor_judge_replay_snapshot_isolation.py -q
```

Suite tạo packet Tutor synthetic bằng builder/validator hiện có, dùng trực tiếp
`FixtureJudgeClient` và `replay_tutor_judge`; không thay adapter bằng mock, không
đọc key, không gọi API.

## Bằng chứng được bổ sung

- Bốn trường hợp caller thay thế, thêm, xóa entry hoặc làm cả ba sau constructor:
  lịch snapshot vẫn cho cùng toàn bộ kết quả như lịch gốc. Entry được thêm là một
  identity hợp lệ của packet nhưng thiếu trong snapshot, không phải key tùy ý.
- Hai client từ cùng lịch cho toàn bộ records và summary bằng nhau. Replay lặp
  cùng client không tiêu hao lịch; calls tích lũy riêng. Replay hoặc sửa container
  calls của một instance không sửa instance khác; client mới bắt đầu calls rỗng.
- Packet 5 item trộn success, response_error, exception và missing identity cho
  5 record, 2 success và 3 error. Item hợp lệ cuối vẫn được xử lý sau cả ba lỗi.
- Packet và mapping input giữ nguyên qua replay; exception gốc không bị gắn
  traceback. Marker bí mật giả trong error/exception không xuất hiện trong kết
  quả. Usage/cost giữ `None`; `reviewer_kind=fixture`, `review_status=not_reviewed`.

## Liên hệ checklist và giới hạn

Các ô `docs/templates/weeks/week05.md:50–51` yêu cầu rubric bốn tiêu chí 1–5,
tự chấm, Gemini Pro judge và so đồng thuận có nêu thiên vị. Suite này **chỉ bổ
sung bằng chứng kiểm plumbing offline** và giới hạn tái lập của lịch response cố
định. Đây **không** phải rating người thật, Gemini judge thật hay bằng chứng đồng
thuận thực nghiệm; không tự tick các ô đó. Điểm fixture là dữ liệu synthetic,
success chỉ có nghĩa transport/parser chạy thành công, không phải Tutor đúng.

Tái lập được kiểm trong cùng môi trường Python, cùng packet và lịch cố định;
không chứng minh tính quyết định của provider/model thật, độ ổn định qua phiên
bản thư viện, concurrency hay bảo mật toàn diện. `calls` vẫn là lịch sử mutable
và tích lũy của từng instance, không phải audit log bất biến. Không sửa production,
rubric, routing, gold/split hoặc file pin; không mở rộng sang preflight identity/
kiểu response đã được giao ở task khác.
