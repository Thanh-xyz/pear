# Kết quả subagent: <task_id>

- Vai trò / job status: <completed/blocked/failed/cancelled>
- Kết luận theo phạm vi: <PASS/WARN/BLOCKED>
- Input/version/hash: <điền>

## Đã làm và file

<File đọc/ghi, artifact hoặc diff; không liệt kê việc chưa thực hiện như đã xong.>

## Bằng chứng

<Lệnh thực chạy, test/kết quả, ID/dòng/công thức/nguồn; phân biệt test pass với semantic QA.>

## Findings, giới hạn và phụ thuộc

<Severity, ảnh hưởng, phần chưa kiểm; chưa có bằng chứng thì chưa xác minh.>

## Bàn giao parent

<Việc cần tích hợp/review tiếp, ownership đã giải phóng, trạng thái API/Git.>

## templates_delta — bắt buộc với mọi kết quả mới

- task_id / tuần: <điền>
- trạng thái trước → sau: <điền; PARTIAL/FAIL/BLOCKED cũng phải báo>
- đã đạt / chưa đạt / việc còn dở: <điền>
- số liệu và phạm vi/mẫu số: <điền; unknown không phải0>
- evidence/report/artifact/ID/version/hash: <điền>
- checkbox tuần/priority đề nghị đổi hoặc không đổi có lý do: <điền>

Gửi parent ngay sau mỗi kết quả. Parent là writer cập nhật docs/templates/progress.md và docs/templates/next-steps.md cùng tuần liên quan; subagent không tự đánh dấu nghiệm thu thay coordinator.
