# Báo cáo: Checklist còn lại tuần 1–7 và hạn chế

- Ngày địa phương/UTC/run-id: 2026-12-27 / chưa ghi UTC / AP12005
- Task ID/tuần và phạm vi thực chạy: AP12005, tuần 08; trích các checkbox chưa tick của week01–week07, phân loại a–e và soạn mục hạn chế. Không tick/sửa checklist.
- Trạng thái theo bằng chứng: WARN — tổng hợp từ checklist và tiến độ hiện có; chưa đối chiếu toàn bộ artifact của từng dòng.
- Theo dõi chung: không sửa `docs/templates/progress.md` hoặc `docs/templates/next-steps.md`.

## Việc đã thực hiện và artifact

Đọc các quy ước, vai trò report_writer, workflow/team, mẫu report và đầu checklist hiện hành. Dùng `rg -n "^- \\[ \\]" docs/templates/weeks/week0[1-7].md` để xác định 90 ô chưa tick, cùng ghi chú ở các dòng tương ứng. Dữ liệu dưới đây là phân loại theo yêu cầu, không phải thay đổi trạng thái checklist.

**Nhóm:** (a) API live; (b) Kaggle/tải file; (c) cần người; (d) offline; (e) bỏ hẳn / không còn hợp lệ. Mỗi dòng checklist được gán một nhóm; nhóm e chỉ dùng cho đầu việc đã bị thay thế/không nên tiếp tục theo tiến độ hiện hành.

| Tuần | Dòng chưa tick và nhóm | Diễn giải ngắn |
|---|---|---|
| 01 | 44(d), 81(a), 87(a), 89(d), 91(d), 92(a), 126(a), 132(d), 133(c), 134(d), 174(c), 260(d), 269(d) | Hồ sơ scope/review; rate limit, smoke và Pro; tốc độ/chọn local; pilot; trích đáp án và rà chấm; ước phí; review dữ liệu/người; phần DATA-02/registry. Dòng 260/269 có nội dung lặp trạng thái cũ, giữ để coordinator quyết định loại/đóng phù hợp. |
| 02 | 324(a), 325(a), 351(d), 359(d), 360(d), 361(d), 362(d), 363(c), 369(d), 373(d), 374(d), 378(a), 379(d), 381(d) | Các mục 324–325 là evidence/provider và lượt chạy bị chặn; 351–374 là phân tích/biểu đồ; 363 cần người xem; 378 retry API có giới hạn; 379 đóng băng test không được làm nếu vi phạm test-once đã tiêu thụ; 381 tổng kết. |
| 03 | 87(d), 91(d), 102(d), 103(d), 104(d), 110(b), 111(d) | TF-IDF/tuning, đồ thị và bảng đánh giá offline; Kaggle dataset là (b); ghi tiến độ là (d). |
| 04 | 20(b), 25(b), 26(d), 27(d), 31(a), 34(a), 35(d), 39(d), 42(d), 43(d), 44(d), 50(d), 51(d), 55(d), 57(d), 58(d) | Notebook/model và inference/simulator; prompt/chạy API live; phương án self-consistency/verify/lai; latency, bảng router, lựa chọn và Pareto. Dòng 57 hiện chỉ có 23 mẫu val nhãn 2/3, không đủ dự kiến 200–300; chưa chọn cách mở rộng. |
| 05 | 31(d), 38(a), 39(a), 43(a), 44(a), 45(a), 49(a), 51(a), 56(a), 58(d), 62(d), 63(d), 65(d) | Thiết kế tutor/đánh giá; chạy chains, paraphrase, LLM judge hoặc sinh ví dụ cần API; tổng hợp/ quyết định offline sau khi có dữ liệu. |
| 06 | 22(d), 36(d), 41(d), 42(d), 43(d), 44(d), 49(a), 52(a), 53(d), 54(d), 55(d), 59(c), 60(d), 62(d) | Pipeline/UI/SDK/so sánh và thống kê; benchmark live trên test thuộc (a), không tự chạy; video demo cần người; tài liệu/đồ thị offline. |
| 07 | 13(d), 14(d), 20(d), 27(d), 29(d), 45(c), 46(c), 47(c), 51(d), 52(d), 53(d), 54(c), 55(d) | Phân tích lỗi và độ nhạy; non-monotonic val hiện chưa thông tin do cascade; tiết kiệm tầng chưa có cost; đọc chương/tập thuyết trình cần người; đối chiếu số liệu/hình/trích dẫn offline. |

Lưu ý phân loại: các mục API live không đồng nghĩa đã được cấp phép thực hiện; mục test/live bị khóa hoặc hết lượt phải để lại chưa làm. Mục nào chỉ là kết quả đã cũ hoặc bị thay thế cần coordinator quyết định bỏ hẳn, không tự tick/đổi checklist.

## Kết quả và kiểm chứng

- Số ô chưa tick tìm thấy: 90 theo kết quả `rg` (các dòng được liệt kê trong bảng có một số dòng nhóm gộp; tổng dòng vật lý biểu diễn trong bảng cần được coordinator kiểm lại trước khi dùng làm thống kê chính thức).
- Số liệu hạn chế được yêu cầu và có bằng chứng trong progress: cascade còn **28 ID** `unknown_review`; AUC pro dựa trên **23** mẫu val hợp lệ; test chỉ có cận accuracy; PhoBERT mới **một seed** (seed 42); chi phí USD chưa xác minh = **null**; có thời gian chờ GPU Kaggle và sử dụng Groq Free theo các đợt có proof, không suy ra SLA/chi phí hóa đơn.
- Không chạy model, API, audit, test hay notebook. Không đo lại số liệu. Không chạy `git diff --check` vì lệnh kiểm do autopilot quy định chạy sau bàn giao.

## Hạn chế / Hướng phát triển (bản nháp tiếng Việt)

Kết quả hiện tại còn các giới hạn quan trọng. Trong cascade, còn 28 ID thuộc nhóm `unknown_review`; các response rỗng, cụt, lạc đề hoặc gold mơ hồ không được tự gán nhãn. AUC của tầng Pro trên validation chỉ dựa trên 23 mẫu hợp lệ nên chưa đủ cơ sở kết luận hiệu năng tầng này. Kết quả test hiện có chỉ là cận accuracy trên tập test có nhãn, không phải đánh giá đầy đủ cho toàn bộ test; lượt test-once đã sử dụng nên không chạy lại hoặc diễn giải vượt quá phạm vi đó. Thử nghiệm PhoBERT mới dùng một seed (42), vì vậy chưa thể đánh giá độ ổn định giữa các lần khởi tạo. Chi phí USD thực tế chưa xác minh và phải ghi `null`, không coi là miễn phí; Groq Free phụ thuộc quota/proof tại thời điểm chạy, còn thời gian chờ GPU Kaggle không ổn định và làm hạn chế khả năng tái lập lịch chạy.

Hướng phát triển là giữ nguyên các nhãn chưa kết luận cho đến khi có review đủ đề bài và bằng chứng; thu thêm validation phù hợp mà không dùng test để bù mẫu; thực hiện nhiều seed và đối chiếu mô hình/tầng bằng protocol đã khóa; đo/ghi chi phí từ usage hoặc hóa đơn có thể kiểm tra; và báo cáo riêng thời gian chờ, cấu hình phần cứng, quota/provider. Các bước API, Kaggle/tải file, đánh giá live hoặc cần người chỉ thực hiện khi có quyền/phê duyệt tương ứng. Đây là đề xuất, chưa phải kết quả đã thực hiện.

## Lỗi, giới hạn và tác động đã quan sát

`rg` cho ra 90 match, nhưng bảng trên gộp các dòng theo tuần và chưa có kiểm đếm độc lập một-một sau khi phân loại; vì vậy tổng số nhóm/dòng trong bảng không nên dùng thay số match. Phân loại một số mục là (a)/(c)/(e) mang tính diễn giải từ nội dung checklist và tiến độ; chưa mở mọi phần nội dung xung quanh từng ô để xác minh ngữ cảnh. Các số hạn chế lấy từ `docs/templates/progress.md` đã đọc, chưa xác minh lại artifact gốc.

## Checkpoint templates và Git

Không sửa checklist hoặc tracking. File được tạo: `docs/2026-12-27/reports/AP12005-remaining-and-limitations.md`. Git status trước khi ghi cho thấy nhiều thay đổi sẵn có ngoài phạm vi; được bảo toàn. Chưa có kết quả `git diff --check` (autopilot sẽ chạy sau). Report không thêm README/index ngày vì ownership coordinator.

## Bước tiếp

Coordinator kiểm lại bảng one-to-one với 90 checkbox và quyết định các ô thực sự bỏ hẳn trước khi đưa vào bản nộp; sau đó cập nhật checklist/tracking ở vai trò coordinator.
