# Inventory tĩnh các lệnh README — AP318

Checker `scripts/check_readme_command_inventory.py` chỉ đọc README và inventory,
stat đường dẫn entrypoint, đọc bằng chứng `.py`/`.md` đã khai báo để đối chiếu hash.
Không import module được trích, không chạy bất kỳ command nào của Markdown,
không đọc key và không truy cập mạng. Chạy checker bằng Python của repo với
`--repo-root .`; exit 0 = PASS, 1 = FAIL (inventory drift/lỗi), 2 = WARN (unknown).
Pytest `tests/test_readme_command_inventory.py` kiểm README hiện hành, không thực thi
các lệnh được trích. Test pass cho inventory có unknown không biến unknown thành PASS.

## Đơn vị và phạm vi kiểm

Mỗi fenced block bash/sh/shell/console/zsh có dòng mở fence, anchor ATX Unicode
(có suffix khi trùng), SHA-256 body sau chuẩn hóa newline LF. Hash README ràng buộc
cả tài liệu. Thay nội dung/vị trí phải được review lại, không tự refresh khi kiểm.
Các fence không có language hoặc ngôn ngữ khác không nằm trong phạm vi shell.
Không hỗ trợ Setext/HTML anchor hoặc shell prompt transcript. Anchor là subset
ATX được mô tả, không khẳng định tương thích toàn bộ GitHub Markdown.

Phân loại block `offline`, `live`, `manual`, `unknown`; block trộn nhiều loại hoặc
có cú pháp chưa hỗ trợ dùng `unknown`, kèm reason và live_risks. Hiện không ép phải
có mẫu ở cả bốn loại. Không suy offline từ tên file hoặc cờ `--dry-run`/`--help`.
Chỉ reviewed source evidence khớp hash mới cho phép offline; đây là kết luận review
thủ công được bảo vệ khỏi drift, không phải phân tích toàn bộ call graph Python.
Live veto bảo thủ có thể báo cả command dry-run; thiếu veto không chứng minh offline.

Kiểm entrypoint cho simple literal Python script, `python -m` với namespace nội bộ,
pytest file và uvicorn module. Không import để tìm module; bên thứ ba như pytest
không được xác minh cài đặt. Không kiểm đầy đủ flags, argument data/config paths,
Python version, dependency, quyền ghi, quota, model weights hoặc tính sẵn có dataset.
Backslash continuation, shell variable/operator, heredoc và executable không hỗ trợ
luôn unknown; không nối nhiều dòng để tạo PASS giả. Vì vậy đường dẫn trên dòng tiếp
diễn chưa được chứng nhận tồn tại. Các simple commands cùng block vẫn được kiểm.
Bracket glob (`[g]`, `[!x]`, POSIX character class) cũng thuộc expansion chưa hỗ trợ;
checker bảo thủ đánh unknown ngay cả khi dấu ngoặc được quote. Live veto kiểm cả
token đã chuẩn hóa bằng shlex (kể cả quote-concatenation) và raw text dự phòng cho
cú pháp unsupported. Tilde expansion (`~`, `~user`, `~+`) cũng luôn unknown,
bảo thủ kể cả khi được quote; checker không mở rộng home directory. Uvicorn
thiếu module target (hoặc bắt đầu ngay bằng option) phải unknown, không PASS.
Block có lỗi kiểm riêng không được gắn `static_verified`.

## static_verified khác executed_verified

`static_verified` chỉ nói cú pháp thuộc subset, entrypoint/evidence đã kiểm và phân
loại đã review; không nói command chạy thành công. Nếu toàn report FAIL, không dùng
nhãn của một block để bỏ qua findings. `executed_verified` luôn null trong checker.
Inventory không phải bằng chứng clone sạch, cài package thành công, notebook Run All,
chạy proxy/demo, tái tạo release, benchmark hay chất lượng model.

README hiện trộn server production, probe local thật, tải package/model/dữ liệu,
dịch API và ví dụ offline. Các block đó không thể tự chạy dưới quyền offline A.
`curl | sh` là tải và thực thi remote installer, cần review riêng; local loopback
không tự đồng nghĩa synthetic. README không được sửa trong AP318 vì có local edits.
Chỉ đóng phần rà tĩnh tuần 8; clone sạch/chạy thật vẫn pending. Khi README đổi,
review commands và evidence rồi cập nhật inventory bằng writer có ownership;
checker không có chế độ tự chấp nhận fingerprint mới.

## Refresh AP6028 (AP318)

Đã rà tĩnh README hiện hành, hash
`5eee19963e321b157aa5d3cb64176d21fafb71fc3c038b1372658a7533e1658d`:
18 shell blocks thay cho 11 blocks cũ. Cập nhật vị trí của 9 blocks không đổi
body, rà lại quickstart/cài đặt đã đổi và 7 blocks thêm mới (Ollama probe,
help tái tạo, proxy, HTTP, demo, Docker). Giữ 17 blocks `unknown`; block audit
bộ chấm duy nhất giữ `offline` với body và source-evidence hash không đổi.
Lý do riêng cho blocks mới ghi cả rủi ro Docker/loopback mà live veto không
nhất thiết phát hiện. Không chạy command được trích, không mở file môi trường,
không thay parser hoặc nới assertion. Checker không còn findings drift nhưng
vẫn trả WARN/exit 2 do unknown; test pass không chứng nhận chạy thật README.
