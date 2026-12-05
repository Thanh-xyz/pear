# Báo cáo chất lượng dữ liệu — 29/11/2026

**Mục tiêu:** kiểm hiện trạng và xác định mức sẵn sàng cho pilot, tạo nhãn và huấn luyện router. **Trạng thái:** BLOCKED để chốt benchmark; đủ số lượng để phát triển pipeline và chọn pilot sau khi làm sạch.

**Đã làm:** kiểm cấu trúc toàn bộ 2.096 dòng bằng Python/pandas, dò trùng nâng cao, rà soát toán học bởi trợ lý trên 30 câu (10/nguồn) và một số mẫu nghi lỗi. **Chưa làm:** sửa/loại/quarantine dữ liệu, tải lại nguồn, dịch MATH, gọi model hay tạo nhãn. Không có kiểm định độc lập bởi người.

## 1. Dấu vết và phạm vi

- Dataset: `data/processed/dataset.jsonl`.
- SHA-256 trước và sau: `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.
- Code nền: `ac905e27493d75add2f744578f449e0db6af2692`; nhánh local `docs/data-pipeline-plan`.
- pandas: `2.3.3`; đọc JSONL với `lines=True`, cột ID/question/gold dạng string, `convert_dates=False`.
- Seed chọn mẫu: `20261129`; nguồn theo thứ tự `vimathqa`, `vigsm8k`, `vnhsge`; `random.Random(seed).sample(..., 10)` trên thứ tự dòng hiện có.
- Thời điểm ghi báo cáo UTC: `2026-11-29T05:10:18.114425+00:00`.
- Số dòng sửa: **0**; số dòng loại: **0**; chưa công bố số câu sạch. File dataset gốc giữ nguyên hash.
- Dữ liệu máy đọc được tại `data/processed/audits/2026-11-29/`: `summary.json`, `duplicate_groups.jsonl`, `manual_review_sample.jsonl` (nằm ngoài Git).

## 2. Quy mô và độ phủ

| Nguồn | Train | Val | Test | Tổng |
|---|---:|---:|---:|---:|
| vigsm8k | 670 | 165 | 165 | 1000 |
| vimathqa | 603 | 148 | 149 | 900 |
| vnhsge | 131 | 32 | 33 | 196 |
| **Tổng** | **1.404** | **345** | **347** | **2.096** |

Có 1.096 câu MCQ và 1.000 câu gold số; **0 câu MATH/đáp án expr**, toàn bộ trường level hiện thiếu. Việc phân loại nguồn dễ/khó trong kế hoạch chưa phải nhãn routing thực tế. VNHSGE chỉ có 33 câu test, nên một câu sai làm thay đổi khoảng 3,03 điểm phần trăm accuracy riêng nguồn này.

Chưa có `data/responses/{local,flash,pro}.jsonl` hoặc `data/processed/labels.jsonl`. Chưa đủ dữ liệu có nhãn để train router ngay, dù đã có đủ câu hỏi để bắt đầu chuẩn bị pipeline.

## 3. Kiểm cấu trúc

- Không có dòng JSON hỏng, ID trùng, trường bắt buộc thiếu, question/gold rỗng, split/answer_type không hợp lệ trong các phép kiểm đã chạy.
- Gold MCQ thuộc A–D và có nhãn lựa chọn tương ứng; gold số parse được. Việc này không xác minh tính đúng toán học.
- ViMathQA: 782 câu có 4 nhãn lựa chọn theo dòng, 70 câu có 3, 48 câu có 2. Không tự kết luận câu có ít hơn 4 lựa chọn là lỗi.
- VNHSGE: 195 câu có 4 nhãn, một câu có 5 nhãn do D bị lặp (`vnhsge-MET_Math_IE_2023_23`, dòng 1738).
- Rà từ khóa tham chiếu hình/bảng đã định nghĩa không phát hiện ứng viên mới; không coi đây là bằng chứng mọi câu đều độc lập với hình.
- Snapshot đang thiếu metadata revision/license/raw_id; chưa xác minh lại provenance từ upstream.

## 4. Trùng lặp và rò rỉ giữa các split

Kiểm cơ bản trước đây chỉ gộp khoảng trắng/chữ hoa nên không thấy trùng. Kiểm sâu dùng Unicode NFKC, casefold, quy dải dấu gạch tương đương, bỏ câu dẫn cố định và khoảng trắng, **giữ chữ số và ký hiệu toán**. Kết quả: **11 nhóm / 11 dòng dư**, trong đó **5 nhóm xuyên split** (2 train–test, 3 train–val) và **1 nhóm gold mâu thuẫn**. Đây là kết quả của quy tắc hiện tại, không phải bảo đảm đã tìm hết paraphrase trùng.

| Nhóm | ID | Split | Gold | Mâu thuẫn |
|---|---|---|---|---|
| D01 | `vimathqa-vimathqa_train_v1-159`, `vimathqa-vimathqa_test_v1-644` | train/val | C, C | Không |
| D02 | `vimathqa-vimathqa_train_v1-3881`, `vimathqa-vimathqa_train_v1-4308` | train | C, C | Không |
| D03 | `vimathqa-vimathqa_test_v1-619`, `vimathqa-vimathqa_train_v1-1342` | train | B, B | Không |
| D04 | `vimathqa-vimathqa_train_v1-6112`, `vimathqa-vimathqa_train_v1-6713` | train | A, A | Không |
| D05 | `vimathqa-vimathqa_test_v1-917`, `vimathqa-vimathqa_test_v1-949` | train | C, C | Không |
| D06 | `vimathqa-vimathqa_train_v1-1535`, `vimathqa-vimathqa_train_v1-3807` | train | B, B | Không |
| D07 | `vimathqa-vimathqa_train_v1-560`, `vimathqa-vimathqa_train_v1-3382` | test/train | C, C | Không |
| D08 | `vimathqa-vimathqa_train_v1-524`, `vimathqa-vimathqa_test_v1-4` | train/val | C, D | Có |
| D09 | `vimathqa-vimathqa_test_v1-700`, `vimathqa-vimathqa_train_v1-894` | train | D, D | Không |
| D10 | `vimathqa-vimathqa_train_v1-6781`, `vimathqa-vimathqa_test_v1-85` | train/val | A, A | Không |
| D11 | `vimathqa-vimathqa_test_v1-448`, `vimathqa-vimathqa_train_v1-4223` | test/train | B, B | Không |

Dò theo stem còn tạo ứng viên khác lựa chọn; không tự gộp các ứng viên đó vì có thể là bài khác nhau. Cần xử lý trùng và chia theo nhóm trước khi chốt split mới.

## 5. Lỗi có bằng chứng

| ID / dòng snapshot | Phát hiện | Hành động đề xuất, chưa áp dụng |
|---|---|---|
| `vimathqa-vimathqa_test_v1-4` / 1926 | 5 thửa/10 giờ ⇒ 18 giờ được 9 thửa (C), nhưng gold D (13). Bản trùng ở train `...train_v1-524` / 1435 có gold C. | Xác nhận/sửa gold theo bảng quyết định; khử trùng trước chia split. |
| `vnhsge-MET_Math_IE_2022_48` / 1723 | Gold B (6), lời giải kết 7; kiểm số hữu tỉ cho a=-3..3 cho ít nhất 7 giá trị đủ điều kiện. | Đối chiếu nguồn, xử lý gold mâu thuẫn trước khi nhận vào bản sạch. |
| `vigsm8k-train-1264` / 464 | 21×12 inch, 100 điểm ảnh/inch² ⇒ 25.200, khác gold 2.520.000. | Kiểm bản gốc để phân biệt lỗi dịch với gold; chưa sửa bằng phỏng đoán. |
| `vimathqa-vimathqa_test_v1-1064` / 167 | Lựa chọn B mất dấu nhân, nhãn D lẫn đề. | Review/sửa có dấu vết hoặc quarantine. |
| `vnhsge-MET_Math_IE_2023_23` / 1738 | Nhãn D xuất hiện hai lần, cùng nội dung khác cách viết. | Chuẩn hóa lựa chọn với test hồi quy, giữ bản gốc. |
| `vigsm8k-train-7178` / 970 | Gold 1 đúng; lời giải ghi 1152/1536=0.5 thay vì 0.75. | Ghi lỗi riêng lời giải; không coi lời giải là gold đáng tin tự động. |
| `vnhsge-MET_Math_IE_2023_42` / 1745 | Gold C (14) phù hợp; một bước bình phương mất ký hiệu trong lời giải. | Review lỗi ký hiệu lời giải; không tự loại gold đúng. |

Trong mẫu 30 câu: **27 mẫu chưa thấy lỗi trong phạm vi đã đọc, 1 mẫu gold mâu thuẫn, 2 mẫu lời giải có lỗi**. Đây là số quan sát trong mẫu cân bằng theo nguồn, không phải tỉ lệ lỗi toàn bộ dataset. Các mẫu kiểm thêm do nghi lỗi không được gộp vào mẫu ngẫu nhiên.

## 6. Danh sách mẫu đã rà soát

Chi tiết đề/gold/lời giải và nhận xét trong `manual_review_sample.jsonl`. Các mã `no_issue_observed` chỉ có nghĩa chưa phát hiện lỗi trong lần đọc này.

| ID | Nguồn | Kết quả |
|---|---|---|
| `vimathqa-vimathqa_train_v1-1216` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-3451` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-6594` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-1817` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_test_v1-126` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-6015` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-2194` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-3` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-1942` | vimathqa | no_issue_observed |
| `vimathqa-vimathqa_train_v1-832` | vimathqa | no_issue_observed |
| `vigsm8k-train-7178` | vigsm8k | explanation_error |
| `vigsm8k-test-544` | vigsm8k | no_issue_observed |
| `vigsm8k-train-841` | vigsm8k | no_issue_observed |
| `vigsm8k-test-229` | vigsm8k | no_issue_observed |
| `vigsm8k-train-5482` | vigsm8k | no_issue_observed |
| `vigsm8k-train-1099` | vigsm8k | no_issue_observed |
| `vigsm8k-train-3804` | vigsm8k | no_issue_observed |
| `vigsm8k-train-3871` | vigsm8k | no_issue_observed |
| `vigsm8k-train-710` | vigsm8k | no_issue_observed |
| `vigsm8k-train-2116` | vigsm8k | no_issue_observed |
| `vnhsge-MET_Math_IE_2020_25` | vnhsge | no_issue_observed |
| `vnhsge-MET_Math_IE_2021_30` | vnhsge | no_issue_observed |
| `vnhsge-MET_Math_IE_2022_48` | vnhsge | gold_conflict |
| `vnhsge-MET_Math_IE_2022_43` | vnhsge | no_issue_observed |
| `vnhsge-MET_Math_IE_2022_3` | vnhsge | no_issue_observed |
| `vnhsge-MET_Math_IE_2019_22` | vnhsge | no_issue_observed |
| `vnhsge-MET_Math_IE_2022_12` | vnhsge | no_issue_observed |
| `vnhsge-MET_Math_IE_2023_42` | vnhsge | explanation_notation_error |
| `vnhsge-MET_Math_IE_2019_17` | vnhsge | no_issue_observed |
| `vnhsge-MET_Math_IE_2023_13` | vnhsge | no_issue_observed |

## 7. Đủ dữ liệu cho việc gì?

| Bước | Đánh giá |
|---|---|
| Viết/kiểm pipeline pandas và báo cáo | Đủ dữ liệu đầu vào ngay. |
| Pilot 30 câu/tầng | Đủ số câu; phải chọn tập đã QA và cần model/API sẵn sàng. |
| Chạy tạo nhãn quy mô lớn | Chưa nên: cần xử lý trùng/gold, chốt version và pilot. |
| Baseline TF-IDF/embedding | Có thể làm thử trên bộ 3 nguồn sau QA và sau khi có nhãn; xem phân bố lớp thực tế. |
| Đánh giá toàn bộ phạm vi 4 nguồn / MATH / chaining bài khó | Chưa đủ: thiếu 900 MATH và chưa có nhãn/response. |
| Kết luận chất lượng router hoặc PhoBERT | Chưa có bằng chứng; phải dựa vào kết quả theo nhãn/nguồn và tập đánh giá đã chốt. |

**Việc tiếp theo:** triển khai audit pandas tái chạy được và snapshot provenance, rồi xử lý quyết định sửa/loại, nhóm trùng và split. Theo [kế hoạch dữ liệu](../../templates/plans/data-pipeline.md).

## 8. Bàn giao lần này

Thêm kế hoạch/báo cáo/quy ước reporting và cập nhật nhật ký; không thay code xử lý, config dữ liệu hay dataset. Kiểm tra tài liệu, link, số liệu báo cáo và hash đầu vào; không chạy lại pytest vì không đổi code. Không commit/push/merge GitHub trong đợt này.
