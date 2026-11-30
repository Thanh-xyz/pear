# Hợp đồng subagent: <task_id>

- Đọc trước: docs/templates/README.md, docs/templates/progress.md, docs/templates/next-steps.md và docs/templates/weeks/<tuần>.md
- Task ID chung / tuần / trạng thái ban đầu trong templates: <điền>
- Vai trò / parent / reviewer: <điền>
- Mục tiêu và trạng thái ban đầu: <queued>
- Input/version/hash và kết quả trước cần đọc: <điền>
- Được đọc: <file/nguồn cụ thể; không secret>
- Được ghi, writer độc quyền: <file hoặc chỉ đọc>
- Không được làm: <mở rộng phạm vi, API/Git, sửa dữ liệu...>
- Artifact riêng/run-id: <đường dẫn được giao>
- Kiểm tra bắt buộc / không lặp lại kiểm tra nào: <điền>
- Giới hạn lượt/token/time hoặc điều kiện dừng: <điền; không tự lập daemon>
- Network/API project: <mặc định không gọi; nếu có, ghi nguồn/provider/endpoint/model, dữ liệu gửi, số request/token và trần chi phí được giao>
- Tiêu chí hoàn tất và mẫu kết quả: <PASS/WARN/BLOCKED có bằng chứng>
- Xung đột/phụ thuộc cần trả parent: <điền>

Bạn không làm việc một mình. Không revert người khác, không tự spawn, không đọc key hoặc nâng quyền. Nếu file ngoài ownership đổi hoặc hash input không khớp, báo parent trước khi ghi.

## Checkpoint templates bắt buộc

Mỗi khi có kết quả mới, kể cả partial/fail/blocked, gửi templates_delta ngay cho parent: task_id/tuần, trạng thái trước-sau, đạt/chưa đạt, số liệu/phạm vi, bằng chứng/ID/hash và checkbox cần đổi. Coordinator kiểm và cập nhật templates ngay, không chờ cuối phiên; không ghi file tracking chung ngoài ownership, reviewer vẫn read-only.
