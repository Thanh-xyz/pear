# Tutor judge replay — chỉ kiểm chức năng offline

Chạy từ repo: `.venv/bin/python -m examples.tutor_judge_replay_offline`.
Ví dụ tự tạo hai payload tổng hợp full/hint cùng ID `001`, không đọc val/test.
Đây **không phải đánh giá Tutor, không phải human review**, không đóng ô chạy
LLM-judge thật của tuần 5. Không có CLI/provider/key/live fallback.

`replay_tutor_judge(packet, client=FixtureJudgeClient(schedule), reference=original)`
nhận packet AP069 đã khóa. Client bắt buộc, không default; chỉ nhận đúng concrete
fixture client, không nhận live client, subclass hoặc callback tùy ý. Schedule ánh
xạ `(config, id, mode, payload_hash)` sang `FixtureResponse(text, error=None)` hoặc
exception giả. Không ghép bằng thứ tự. Đổi thứ tự packet cần tạo packet mới với
hash mới; thay thứ tự mà không cập nhật hash phải bị từ chối.

Toàn packet và reference tùy chọn được validate trước call đầu; packet gốc không
bị sửa. Hash chỉ kiểm tính toàn vẹn; reference cần được giữ độc lập đáng tin cậy,
không phải chữ ký/xác thực tác giả. Mỗi item gọi prompt/parser rubric hiện có đúng
một lần (parser chỉ khi response không lỗi). Không retry. `client.calls` ghi identity
và prompt cho kiểm chức năng; không có telemetry API thật.

Output có records giữ config/id/mode/payload_hash/packet_hash/rubric_version,
status và mẫu số total/success/error. Exception, thiếu schedule, response.error
(kể cả text chứa rubric hợp lệ) và rubric sai đều cho scores=null, không thành
điểm 0 hay bài toán sai. Không lưu exception body; usage/cost=null (unknown).

Mọi record giữ reviewer_kind=fixture và review_status=not_reviewed. Thành công
chỉ là plumbing/parser thành công, không phải review nội dung. Không đổi kind
hay status để đưa fixture vào human/judge của compute_packet_agreement; wrapper
sẵn có từ chối cả hai phía. Packet luôn not_reviewed. Gọi judge thật cần brief
class B riêng có provider/endpoint/model, phạm vi dữ liệu, trần lượt/token/chi phí;
cần human độc lập và lưu ý thiên vị judge cùng họ model. Adapter không chứng minh
chất lượng sư phạm, agreement thật hay hoàn tất checklist đánh giá.
