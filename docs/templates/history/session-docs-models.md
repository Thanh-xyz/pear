# Kế hoạch phiên: chuẩn hóa tài liệu, quy trình và kết nối model

> **BẢN LƯU LỊCH SỬ:** giữ nội dung của tài liệu trước khi gom cấu trúc. Không cập nhật tiến độ tại đây; xem [tiến độ chung](../progress.md) và [nhiệm vụ hiện hành](../next-steps.md).

**Ngày:** 29/11/2026, Asia/Ho_Chi_Minh. **Phạm vi bổ sung theo yêu cầu:** gom plan/report theo ngày, lập quy chuẩn mọi phiên, nạp Gemini key và chuẩn bị model tham chiếu qua provider đang cấu hình. Tiếp nối [kế hoạch dữ liệu](../plans/data-pipeline.md).

| Bước | Artifact / tiêu chí | Trạng thái |
|---|---|---|
| 1 | Gom 15 tài liệu vào thư mục ngày; có index và link đúng | đã di chuyển; kiểm link ở bước bàn giao |
| 2 | WORKFLOW, AGENTS và mẫu plan/report/day-index cho phiên sau | đã viết và đọc lại; có AGENTS làm entrypoint |
| 3 | Key ở .env bị ignore, template sạch, bản gốc riêng tư | đã thực hiện; không in secret |
| 4 | Provider Responses API tùy chọn, giá chưa rõ là unknown, không đổi nhãn 3 tầng | đã thêm adapter và test mock |
| 5 | Kiểm tra lại Gemini catalog sau khi người dùng cập nhật key | đã kiểm lại HTTP 200, 65 model; không gọi sinh nội dung |
| 6 | Toàn bộ test, notebook Run All, đối chiếu audit/hash, báo cáo bàn giao | 110 test pass; notebook Run All/đối chiếu hash thành công; đang chốt report/link |

Catalog reference đã trả model ID cấu hình. Chưa thực hiện generation, chưa xác minh giá/quota/chất lượng. Không chạy dịch MATH, labeling hoặc benchmark trong phiên này. Giữ local, không commit/push/merge.

Báo cáo kết phiên theo [WORKFLOW](../../WORKFLOW.md), lưu cùng thư mục ngày và cập nhật index/progress/next steps.
