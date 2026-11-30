# Báo cáo: phân biệt lỗi Gemini với free tier/quota

- Ngày: 30/11/2026, Asia/Ho_Chi_Minh; run-id `091625-200492-gemini-error-diagnosis` do `src.reporting.new_report_run` sinh.
- Mục tiêu: giải thích request gửi được nhưng trả lỗi, xác minh liệu có bằng chứng do free tier.
- Tiếp nối [đợt gold/MATH](084517-838098-gold-math-preparation.md) và [plan](../../templates/next-steps.md).
- Trạng thái: **PASS chẩn đoán read-only + probe tối giản; BLOCKED generation bởi 503; billing tier/quota project chưa xác minh**.

## Quan sát

- Log dịch trước đó: model 2.5 Flash trả 404 model không còn khả dụng cho người dùng mới; model 3.8 Flash trả 504 deadline exceeded hai lượt. Không có 429 trong ba lượt gọi được lưu.
- Kiểm client hiện tại: SDK google-genai 2.33.0; endpoint origin `https://generativelanguage.googleapis.com`, không dùng Vertex hoặc biến môi trường override endpoint/proxy được kiểm. Key nạp từ GEMINI_API_KEY; không in giá trị.
- Không thay key/model/code. Gọi **đúng một request REST** đến model `gemini-3.8-flash`, prompt `Reply with OK only.`, output tối đa 128 token, thinking LOW, connect timeout 5 giây/read timeout 20 giây, zero retries ở transport requests.
- Kết quả: **HTTP 503 / UNAVAILABLE**, elapsed đo thực **0.475 giây**. Provider báo model đang có nhu cầu sử dụng cao, yêu cầu thử lại sau. Không có text hoặc usage metadata; cost thực unknown/null.
- [Payload không có key và kết quả probe](../../../data/processed/audits/2026-11-30/091625-200492-gemini-error-diagnosis/diagnostic.json). SDK retry stop quan sát hiện tại là stop_after_attempt(1); probe REST tách riêng với ba lượt generate của batch cũ. Không chạy lại batch20/900.

## Diễn giải và giới hạn

- Theo [API errors chính thức](https://aistudio.google.com/docs/api-errors), 429 là nhóm rate/quota, 503 là service unavailable/overload, 504 là không hoàn tất trong deadline. HTTP response lỗi chứng minh server đã trả response, chưa phải generation thành công.
- [Trang model 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash#pricing) hiện có Free Tier cho request text Standard. Vì vậy chưa có cơ sở khẳng định model này bắt buộc key trả phí mới dùng được.
- [Rate limits](https://aistudio.google.com/docs/rate-limits) áp dụng theo project, không phải riêng từng API key; cần xem quota/tier đang hoạt động trong AI Studio của đúng project/model.
- Kết quả REST 503 với prompt rất ngắn, cùng key/model/endpoint **ủng hộ giả thuyết tình trạng phục vụ/capacity của model**, không chứng minh free tier bị chặn. Chưa xác định nguyên nhân gốc của hai 504 trước; chưa kiểm billing hoặc active quotas, không suy ra project free/paid từ định dạng key/catalog.
- Không đề nghị bật billing chỉ dựa vào các lỗi này; trước hết đối chiếu cùng project/key/model/API với lượt gọi thành công của người dùng.

## Kiểm chứng và bước tiếp

- Không sửa code/config/notebook/dataset. Không rerun pytest hoặc notebook vì chỉ đọc và ghi chẩn đoán/tài liệu.
- Đối chiếu 40 protected hash từ baseline đợt gold/MATH (raw + legacy + version trước); kết quả ghi trong handoff-checks.
- Kiểm 37 link local đạt; `git diff --check` PASS; 40 protected hash giữ nguyên.
- Khi service sẵn sàng, probe nhỏ thành công rồi resume đúng manifest batch20; review từng bản dịch trước khi mở rộng900. Free/paid là trạng thái cần xác minh riêng tại project, không kết luận từ lỗi503.
- Chỉ local trên `docs/data-pipeline-plan`; không stage/commit/push/merge, giữ các thay đổi có sẵn. Bộ dữ liệu/nhãn routing không thay đổi.
