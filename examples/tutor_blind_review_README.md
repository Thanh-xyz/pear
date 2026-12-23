# Phiếu Tutor blind-review — AP242, offline

Chạy từ repo: `.venv/bin/python -m examples.tutor_blind_review_offline`.
Tùy chọn `--output-dir <thư-mục-mới>` xuất `reviewer/sheet.json` và
`private/mapping.json`, mỗi file exclusive-create, không ghi đè. Hai file không
phải một transaction; nếu lần xuất dở dang, giữ bằng chứng và chọn thư mục mới.

API ở `eval/tutor_blind_review.py`:

1. `build_blind_review(packet, seed=242)` validate packet-v1 và trả `(sheet, mapping)`.
2. Chỉ gửi sheet JSON array cho người chấm; giữ packet, seed và mapping riêng,
   ngoài workspace người chấm. Có thể dùng `export_blind_sheet` và
   `export_blind_mapping` để tránh trộn hai loại file.
3. Người chấm giữ nguyên review_id, nội dung, mode và rubric; điền đủ bốn
   `scores` nguyên 1–5, `review_status="reviewed"`, `reviewer_kind` tường minh
   (`human`, `judge`, `fixture`) và `reviewer` không rỗng. Phiếu trống luôn là
   `not_reviewed`, reviewer/kind/điểm null; không tự nhận fixture là human.
4. `import_blind_ratings(packet, mapping, returned_sheet,
   reviewer_kind="fixture", reference_mapping=trusted_mapping)` nhập bằng
   review_id, bất kể thứ tự trả về. Kết quả là packet ratings chứa
   config/id/mode/payload_hash gốc; lọc riêng từng config rồi gọi API
   `agreement_records` hiện hành. Không gộp hai config có cùng id/mode.

Mapping giữ packet_hash, mọi binding gốc và mapping_hash. Validator dựng lại
binding theo packet/seed, từ chối chỉnh mapping kể cả đổi digest nhưng giữ seed;
reference_mapping pin thêm đúng lần xuất. Dùng packet gốc và mapping gốc đáng
tin, không nhận bản thay thế từ người chấm. Hash không phải chữ ký hay xác thực
tác giả; người thay được cả trusted copy vẫn có thể tạo một lần xuất khác.

Sheet không xuất metadata config, model/tier, id gốc, gold hoặc các hash gốc;
review_id là UUID opaque, không ghép từ config/id. Seed tái lập shuffle, không
phải biện pháp bảo mật; không công khai seed/mapping và không dùng lại export
cho nhiều reviewer nếu có nguy cơ họ trao đổi ID. Question/response được giữ
nguyên, không scrub nội dung: văn phong, tên model tự nhắc trong response hoặc
thông tin có sẵn trong đề vẫn có thể lộ cấu hình. **Không blinding tuyệt đối**.
Rubric version cũng nên là tên trung tính, không đặt tên theo model/config.

Chỉ hoàn thành **chuẩn bị phiếu offline** cho week05. Ví dụ có 4 fixture rows,
hai config × hai mode, không có chấm 20 câu thật, không có tương quan
human–judge thật và không thêm metric/rubric/schema packet mới. Model usage/cost
không đo: unknown. Module packet-v1 và chain_eval không bị sửa.
