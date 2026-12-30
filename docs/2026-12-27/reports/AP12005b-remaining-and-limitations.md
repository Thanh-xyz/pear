# Báo cáo: Checklist còn lại và hạn chế (AP12005b)

- Ngày địa phương/UTC/run-id: 2026-12-27 / chưa ghi UTC / AP12005b
- Task ID/tuần và phạm vi thực chạy: AP12005b, tổng hợp ô chưa tick week01–week07; phân loại a–e và soạn mục “Hạn chế / Hướng phát triển”. Không tick checklist, không chạy lại pipeline/model/audit/test/notebook.
- Trạng thái theo bằng chứng: WARN — tổng hợp từ checklist và trạng thái được trích trong `docs/templates/progress.md`; không xác minh lại artifacts nguồn.
- Theo dõi chung: coordinator quản lý `docs/templates/progress.md` và `docs/templates/next-steps.md`; report này không sửa tracking.

## Việc đã thực hiện và artifact

Đọc checklist `docs/templates/weeks/week01.md` … `week07.md`, đoạn trạng thái đầu của progress/next-steps, `docs/templates/weeks/week08.md:11-13`, và mẫu `docs/templates/forms/report.md`. `docs/2026-12-27/reports/AP12005-remaining-and-limitations.md` đã tồn tại nên ghi bản mới riêng tại report này, không ghi đè. Có **89 ô checklist chưa tick** (week01: 13, week02: 14, week03: 7, week04: 16, week05: 13, week06: 14, week07: 12); không tính dòng mô tả trạng thái có nhắc `[ ]` như một ô. Mỗi ô được gán đúng một nhóm dưới đây; các dòng con trong checklist ghép trong một ô giữ chung phân loại.

Phân loại: (a) API live/quota/provider; (b) Kaggle hoặc tải file; (c) cần người; (d) offline làm được; (e) bỏ hẳn/không nên thực hiện theo thiết kế hiện hành. Nhóm (e) chỉ áp dụng cho yêu cầu cũ đã được thay thế hoặc bất khả thi theo thiết kế, không phải xóa checkbox.

| Tuần | (a) API live | (b) Kaggle/tải | (c) người | (d) offline | (e) bỏ hẳn |
|---|---|---|---|---|---|
| 01 | §1:81,87,92; §2:126,132–134 | — | §1:44,174,260,269; §2:133 | §1:89,91 | — |
| 02 | §2:324–325,378 | — | §2:363 | §2:351,359–362,369,373–374,379,381 | — |
| 03 | — | §3:110 | §3:111 | §3:87,91,102–104 | — |
| 04 | §4:31,34–35,39,42,44 | §4:20,25 | — | §4:26–27,43,50–51,55,57–58 | — |
| 05 | §5:31,38–39,43–45,49,51,56,58 | — | — | §5:62–63,65 | — |
| 06 | §6:36,49,52–54 | — | §6:59–60,62 | §6:22,41–44,55 | — |
| 07 | §7:29 | — | §7:45–47,54 | §7:13–14,27,51–53,55 | — |

**Cách đọc phân loại / ưu tiên:** Các mã sau dấu § là số dòng trong file `docs/templates/weeks/weekNN.md`; các mã theo sau là ô chưa tick tương ứng. Một ô nhiều dòng checklist con (week02:369; week06:49; week07:14) được phân loại theo việc hoàn tất chính. “API live” bao gồm gọi model thực và đo trên API/provider; “offline” gồm phân tích/viết/test dữ liệu hoặc code đã có, không gọi API/tải thêm. Không có ô nào đủ bằng chứng để đề xuất “bỏ hẳn” toàn bộ; các ô cũ về tổng kết tuần/hash test hay công việc quá hạn vẫn là đầu việc báo cáo/đối chiếu, không tự loại.

## Kết quả và kiểm chứng

Các dữ kiện nền được giao và ghi trong trạng thái hiện hành (không chạy lại): PhoBERT Kaggle đã chạy; AUC val local **0,7053**, Flash **0,6577**, Pro **0,5923**. Pro chỉ có **23** mẫu val hợp lệ, nên AUC tầng này chưa đủ để kết luận. Đo Kaggle CPU: fp32 p50 **111 ms**, int8 p50 **63 ms**; xác suất fp32/int8 có chênh tối đa được ghi là 0,191 nhưng chưa có kiểm AUC/accuracy int8. Hard set val có **23** câu nhãn 2/3. AP12001 ghi 0 trường hợp non-monotonic quan sát được trên val do thiết kế cascade chỉ gọi tầng trên khi tầng trước sai; **không** chứng minh không có lỗi non-monotonic. Cascade còn **28 ID** chưa kết luận theo trạng thái ghi ở progress. Test chỉ có cận accuracy, không có đánh giá đầy đủ; không được chạy test lần nữa. Chỉ có **một seed** cho PhoBERT. Chi phí USD chưa xác minh: **null**. Groq Free và thời gian chờ GPU là ràng buộc vận hành; không suy diễn quota/chi phí hiện tại từ report này.

## Hạn chế / Hướng phát triển

Kết quả cascade chưa thể xem là nhãn hoàn chỉnh: còn 28 ID chưa kết luận (các response rỗng/cụt/lạc đề hoặc gold mơ hồ theo ghi nhận hiện hành); cần giữ trạng thái chưa xác minh, không tự gán nhãn 3. PhoBERT có kết quả val nhưng AUC Pro dựa trên 23 mẫu, checkpoint được chọn theo val, và mới có một seed; do đó chưa đủ cơ sở so sánh chắc chắn giữa tầng/model hay khái quát hóa. Đo CPU Kaggle cho thấy p50 fp32 111 ms và int8 63 ms, nhưng khác phần cứng local và chưa đo bằng `src/routers/phobert.py`; sai khác xác suất tối đa 0,191 khiến không nên đưa int8 vào sử dụng trước khi đo lại chất lượng.

Tập hard val chỉ có 23 câu nhãn 2/3, thấp hơn quy mô dự kiến 200–300; có thể dùng tập con val có nhãn ≥1 (ước khoảng 260 theo progress) cho thử nghiệm chain rẻ, nhưng cần chốt định nghĩa trước và giữ riêng 23 câu khó nhất. Kết quả AP12001 bằng 0 là hệ quả cơ chế cascade, không phải bằng chứng monotonicity; cần dùng dữ liệu train chẩn đoán có đủ kết quả cả ba tầng nếu muốn đo hiện tượng này, tuyệt đối không chạy lại test-once. Test hiện chỉ hỗ trợ cận accuracy; không suy thành metric đầy đủ hoặc kết luận hơn kém có ý nghĩa thống kê.

Nhiều mục còn phụ thuộc API live, quota Groq Free hoặc cấp phát GPU Kaggle; thời gian chờ GPU đã là rủi ro thực tế và có thể làm chậm tiến độ. Mục cần người gồm đọc thử/nộp/ghi hình và các phần duyệt trực tiếp; worker không thể thay thế xác nhận của người. Chi phí USD hiện chưa xác minh (**null**), nên không tuyên bố mức tiết kiệm tiền. Hướng phát triển ưu tiên là chốt phạm vi hard set, hoàn tất phần offline trước, chỉ mở các lượt API/Kaggle khi có quota và giới hạn rõ, rồi bổ sung đánh giá lặp nhiều seed, kiểm định int8 và đo latency theo implementation mục tiêu; mọi số liệu mới phải gắn artifact/hash và không tiêu lại lượt test.

## Checkpoint templates và Git

Không thay đổi `docs/templates/**`, index hoặc tracking. `templates_delta` được gửi coordinator; trạng thái trước/sau checklist không đổi, các việc vẫn chưa tick. Git status trước khi ghi đã có nhiều thay đổi/untracked của phiên khác, gồm `docs/templates/progress.md`, `docs/templates/next-steps.md`, week04/week07, report cũ và các artifact khác; được bảo toàn, không stage/commit/push. File do task này tạo duy nhất: `docs/2026-12-27/reports/AP12005b-remaining-and-limitations.md`. Chưa chạy `git diff --check` (autopilot sẽ tự chạy theo brief); hash report sau ghi chưa xác minh.
