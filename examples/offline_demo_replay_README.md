# Replay demo HTML tĩnh (SYNTHETIC)

Đây là phương án dự phòng khi mạng/API lỗi: **replay tĩnh**, không phải API live,
video đã quay, bằng chứng chất lượng toán hay nghiệm thu trình bày thực tế.
Không thay slide renderer hoặc demo production.

Từ thư mục gốc repo, với môi trường `.venv` đã cài dependency:

```bash
.venv/bin/python scripts/render_offline_demo_replay.py --mode both --output /tmp/opencode/demo-replay.html
```

Đường dẫn output bắt buộc do người gọi chọn; thư mục cha phải có sẵn. Renderer
từ chối ghi đè (không có cờ force); chọn tên mới cho lần tiếp theo. Không tự ghi
HTML vào report/results hoặc tracking. CLI chỉ in đường dẫn file đã tạo.
`--mode full` hoặc `--mode hint` tạo riêng mười lượt; mặc định `both` gồm hai
phần độc lập, mỗi phần mười lượt với RAM cache/store mới.

Mở HTML trực tiếp bằng trình duyệt (`file://`), hoặc chuyển riêng file sang máy
trình bày. File chứa toàn bộ CSS/nội dung, không JavaScript/CDN/font ngoài/fetch,
không cần repo, Python, mạng hay server khi **đọc**. Mục lục tĩnh liên kết tới
từng mode/lượt; có đường đến nội dung chính và quay lại mục lục/đầu trang.
Anchor dựa trên vị trí mode/lượt, không dùng ID câu hỏi nên ID lặp vẫn an toàn.
CSS print cho phép bài dài ngắt trang, không giới hạn chiều cao hoặc ẩn câu hỏi,
phản hồi, nhãn mode hay cảnh báo synthetic. Dùng Print của trình duyệt nếu cần;
chưa kiểm trực quan/phân trang trên trình duyệt. Việc **sinh** file vẫn cần repo và dependency.

Renderer gọi lại `examples.demo_tour_offline.run_tour(include_public=True)`;
không chép router/cache/chain. Tour chạy transport ASGI trong tiến trình,
không mở socket/server, không tải model hoặc gọi provider. Mỗi lượt hiển thị
thứ tự, ID, câu hỏi, phản hồi công khai, mode, tier, cached, hash câu hỏi và
cost/latency provider là `unknown` (không đổi thành 0 hoặc timing benchmark).
Câu 10 lặp câu 1 và cache hit theo kết quả tour; difficulty chỉ là metadata
biên tập, không phải gold routing. Mọi phản hồi đều synthetic, không phải lời
giải toán đáng tin cậy. Full/hint dùng đúng answer công khai của example;
không hiển thị nội dung trace nội bộ, kể cả trong full. Text được escape và
hiển thị nguyên văn, không diễn dịch Markdown/HTML hoặc LaTeX bằng thư viện ngoài.

Kiểm offline và chống injection:

```bash
.venv/bin/python -m pytest tests/test_demo_replay_navigation.py tests/test_render_offline_demo_replay.py -q
```

Test chặn socket/model/download/server, tạo file trong `tmp_path`, đối chiếu
mười lượt mỗi mode với transcript công khai, kiểm cache hit, unknown, escape
chuỗi HTML/script, tiếng Việt/ký hiệu toán và từ chối ghi đè. Parser HTML kiểm
anchor duy nhất, fragment phân giải đúng một đích, tài liệu tự chứa và dữ liệu
không tạo tag/thuộc tính thực thi; fixture in-memory kiểm ID/mode lặp và nội dung dài.
Kiểm CSS chỉ là kiểm tĩnh, không phải bằng chứng render hoặc bản in thực. Không thay thế
kiểm tra trực quan bằng trình duyệt hoặc nghiệm thu video/trình bày thực tế.
