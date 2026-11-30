# Bàn giao: chuẩn hóa tài liệu, quy chuẩn phiên và model

- Ngày địa phương: **29/11/2026**, Asia/Ho_Chi_Minh; thời gian ghi `2026-11-29T13:11:51.134695+07:00`.
- Run-id: `131151-132211-session-handoff`; nhánh local `docs/data-pipeline-plan`.
- Kế hoạch: [session-docs-models.md](../../templates/history/session-docs-models.md). Quy chuẩn: [WORKFLOW v1.0](../../WORKFLOW.md).
- **Trạng thái triển khai: hoàn thành** cho refactor tài liệu/quy chuẩn/adapter. **Dữ liệu vẫn BLOCKED** để chốt benchmark; inference/giá/quota chưa được xác minh.

## 1. Những gì đã làm

1. Di chuyển 15 tài liệu kế hoạch, checklist tuần, report và progress vào `docs/2026-11-29/`; giữ index ở `docs/README.md` và index ngày. Không giữ bản nội dung trùng ở đường dẫn cũ.
2. Thêm `docs/WORKFLOW.md`, ba template plan/report/day-index và cập nhật `AGENTS.md` làm entrypoint cho phiên sau: đọc trạng thái trước, bảo toàn thay đổi, có plan/report và chỉ làm local.
3. Thêm `src/reporting.py`: ngày/giờ Việt Nam, tên run-id mới, tránh ghi đè. CLI/notebook dùng chung, report ở thư mục ngày; artifact JSON/PNG theo cùng run-id trong `data/`.
4. Đưa key từ file template sang `.env` riêng tư và giữ bản gốc trong vùng bị ignore; `.env.example` chỉ còn placeholder. Key Gemini cập nhật sau đó đã được kiểm lại. Không đọc hay trích xuất file xác thực nội bộ Codex/ChatGPT.
5. Thêm provider `openai_compatible` dùng Responses API và model `reference` lấy cấu hình/key qua biến môi trường. Model này không tham gia định nghĩa nhãn 0/1/2 của ba tầng chính.
6. Giá provider chưa biết được giữ `null`/`unknown`, kể cả trong summary/kiểm setup; không quy thành miễn phí. Token reasoning được tách khỏi tổng output trước khi dùng công thức chi phí hiện tại.

## 2. Kết quả kết nối — tách rõ các mức kiểm

| Provider | Key nạp | Catalog | Model cấu hình | Sinh nội dung | Giá/quota |
|---|---|---|---|---|---|
| Gemini | Có, từ `.env` | HTTP 200, 65 model | Flash/Pro 2.5 đều có | Chưa chạy | Chưa xác minh |
| Provider tham chiếu đang cấu hình | Có, từ `.env` | HTTP 200 | Có `gpt-6.1-sol` trong catalog provider | Chưa chạy; chỉ test mock adapter | Chưa xác minh |
| Ollama | Không dùng API key | Chưa kiểm lại trong phiên này | Giữ cấu hình local cũ | Chưa chạy | Chưa đo tốc độ |

Lần Gemini trước khi người dùng cập nhật key trả `API_KEY_INVALID`; lần mới HTTP 200 đã thay thế trạng thái chặn đó. Không kết luận quota inference/billing từ việc catalog thành công. Catalog provider bên thứ ba chỉ xác nhận ID họ công bố, không tự xác thực model weights hay chất lượng.

Cấu hình Codex người dùng cung cấp dùng endpoint bên thứ ba và bearer token của provider; có thể chuẩn bị client API cho chính endpoint đó. Việc đăng nhập Codex bằng ChatGPT hoặc có token phiên không được coi là API key dùng ở bất kỳ endpoint nào. Đã dùng biến môi trường cho provider theo hướng dẫn auth/config chính thức; chưa lấy thông tin đăng nhập nội bộ.

## 3. Kiểm chứng

- `python -m pytest -q -p no:cacheprovider`: **110 passed** — 92 trước + 7 test reporting + 11 test provider/cost.
- Test provider dùng mock: endpoint/auth đúng, không theo redirect, thiếu key không gửi request, parse output/usage, không tính trùng reasoning, giá/usage thiếu không báo 0, không ghi error body có token.
- Test reporting: ngày Việt Nam khi UTC khác ngày, tên có thứ tự, đường dẫn hợp lệ, tránh ghi đè và từ chối thời điểm không có múi giờ.
- Notebook chạy từ kernel sạch: 11 cell code không lỗi, hai figure output; kết quả khớp CLI. Report tự động mới, không thay nội dung ba report lịch sử đã đánh số.
- Audit vẫn có 2.096 câu, 11 nhóm trùng, 5 nhóm xuyên split và 1 nhóm gold khác nhau. Không sửa/loại/quarantine dòng.
- SHA-256 dataset trước/sau: `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.
- Kiểm link/path, `git diff --check`, template không có key và Git ignore cho `.env`/vùng backup được thực hiện khi chốt bàn giao.

Report audit CLI: [130944-363100-data-audit.md](130944-363100-data-audit.md); notebook: [130945-838313-data-audit.md](130945-838313-data-audit.md). Metadata preflight không có secret ở `data/processed/audits/2026-11-29/131151-132211-session-handoff/provider-preflight.json`.

## 4. File và cách dùng

- Điểm bắt đầu phiên: `AGENTS.md` → `docs/WORKFLOW.md` → `docs/README.md` → README/progress/plan/report gần nhất của ngày.
- Mẫu dùng chung: `docs/templates/plan.md`, `report.md`, `day-index.md`.
- Notebook: `notebooks/00_data_quality.ipynb`; CLI audit: `python -m scripts.audit_dataset` (mã 2 là chất lượng BLOCKED, không phải lỗi chạy).
- Model tham chiếu: `configs/models.yaml:reference`, `src/llm_client.py:ResponsesClient`. Key/base URL/model riêng trong `.env`; không đưa giá trị vào report.
- Khi chủ động gọi `python -m scripts.check_setup --tiers reference`, đó là inference có thể phát sinh chi phí; phiên này chưa chạy lệnh này.

## 5. Phần còn lại và bàn giao kế tiếp

Ưu tiên tiếp theo: snapshot nguồn đã pin revision, xác minh schema/license/provenance; sau đó quyết định sửa/loại có bằng chứng, nhóm trùng và chia split. Giữ chưa chốt benchmark/chưa labeling lớn cho tới khi QA đạt yêu cầu. Nếu cần so sánh thêm model reference, phải đo inference và xác minh giá/quota riêng trước khi kết luận chi phí.

Các thay đổi còn ở local; **chưa commit, push hoặc merge GitHub**. Key thật không được đưa vào file được theo dõi; bản gốc cấu hình chỉ ở vùng riêng tư bị ignore.

## Tham chiếu kỹ thuật đã đối chiếu

- Auth Codex: `https://developers.openai.com/codex/auth`.
- Custom provider/env_key: `https://developers.openai.com/codex/config-reference`.
- Responses API: `https://platform.openai.com/docs/api-reference/responses/create`.
