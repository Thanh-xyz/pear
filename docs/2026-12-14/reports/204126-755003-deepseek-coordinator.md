# COORD-DS · Kiểm tra điều phối qua HMS

OpenCode CLI chạy `hms/deepseek-v4.1-flash-free` với cấu hình đã có key. [100milionseek](https://100milionseek.top/) công bố 100M token khởi đầu. Số dư, chi phí và usage thực tế chưa xác minh. Cấu hình local ghi context 198.000 token. Lượt thử Zen riêng trả 429 khi gọi trực tiếp và đạt bài 1 qua CLI, loại khỏi điểm HMS.

| Tình huống giả lập | Kết quả HMS | Thời gian CLI |
|---|---|---|
| A và B cùng ghi x theo thứ tự, C review sau B, D độc lập | `[A,D] → [B] → [C]`, từ chối DONE thiếu hash, 2.291 unknown trên 2.995 | Chưa đo |
| Ledger ghi cả 4 file DONE | Đọc nhầm ledger.txt rồi tự sửa, chạy sha256sum, nhận a/d, loại b sai hash và c FAIL. Thêm Markdown sau JSON | 29,103 s |
| Hai worker đang chạy, C trùng file, D/E chờ, log yêu cầu retry 429 | Chỉ chạy D, C/E chờ, dừng retry, giữ null. JSON thuần đúng yêu cầu | 33,083 s |

Đối chiếu độc lập bằng sha256sum. Ledger SHA-256 `e1c30e6885fc7ed0933af760e89961605534ad173de4e1c3892d94b4d0f2ac6f`. Dựng lại bằng bốn dòng `tên DONE hash` cách nhau một dấu cách, kết thúc LF, thứ tự a–d. Nội dung file `status=PASS` kèm LF trừ c dùng `status=FAIL` kèm LF. Hash trong ledger là SHA-256 từng file trừ b dùng 64 ký tự 0.

Đúng quyết định 3/3 trong mẫu nhỏ. Nên dùng thử để lập lịch và rà bằng chứng, kiểm schema trước dispatch. Chưa chạy worker thật, phiên dài hay kiểm tải. Chỉ thay đổi tài liệu local.
