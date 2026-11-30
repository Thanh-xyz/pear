# Báo cáo audit tự động bằng pandas

**Trạng thái: BLOCKED**, chỉ áp dụng cho các quy tắc tự động. Không chứng nhận gold đúng toán học hay dataset đã sạch.

- Mục tiêu: kiểm cấu trúc, ứng viên trùng, leakage, gold khác nhau trong nhóm và chuẩn bị mẫu review.
- Thời gian UTC: `2026-11-29T05:27:21.015154+00:00`; audit `1.0`; pandas `2.3.3`; Python `3.10.12`.
- SHA-256 script audit: `b3b67d2d070f484fcafe3d94fc3328d8346e8a69f37a90668886aa2866d6f08f`.
- Input: `/home/thanh/Documents/1.Projects/Nlp-project/data/processed/dataset.jsonl`; SHA-256 trước/sau: `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.
- Dòng không rỗng: **2096**; JSON object đọc được: **2096**; dòng hỏng: **0**.
- Số dòng sửa/loại: **0/0**. Số câu sạch: **chưa xác minh**.
- Normalizer: `nfc-case-sensitive-intro-whitespace-v1`; giữ hoa/thường, số, toán tử và số mũ Unicode.

## Phân bố

| Nguồn | Train | Val | Test | Khác | Tổng |
|---|---:|---:|---:|---:|---:|
| vigsm8k | 670 | 165 | 165 | 0 | 1000 |
| vimathqa | 603 | 148 | 149 | 0 | 900 |
| vnhsge | 131 | 32 | 33 | 0 | 196 |

## Findings

**14 ERROR + 37 WARN**, trên **38 dòng**. Một dòng có thể có nhiều findings.
Findings cấp file (line 0): **0**, không tính thành dòng dữ liệu.

| Quy tắc | Số findings |
|---|---:|
| conflicting_gold | 2 |
| cross_split_duplicate | 10 |
| duplicate_choice_label | 1 |
| duplicate_question | 22 |
| embedded_choice_marker | 1 |
| invalid_choice_count | 1 |
| number_locale_review | 14 |

- Nhóm trùng: **11**, dòng dư: **11**.
- Nhóm xuyên split: **5**; nhóm gold khác nhau: **1**.
- Nguồn kỳ vọng chưa có: `math_vi`.
- Cột/giá trị provenance thiếu: `raw_id, original_split, source_revision`; chưa xác minh sidecar/license.

Chi tiết theo ID/dòng trong `findings.jsonl` và `duplicate_groups.jsonl` cùng thư mục artifact của lần chạy.

### Tối đa 20 findings đầu tiên

| Dòng | ID | Mức | Quy tắc |
|---:|---|---|---|
| 6 | vigsm8k-test-146 | WARN | number_locale_review |
| 71 | vigsm8k-train-3033 | WARN | number_locale_review |
| 165 | vigsm8k-train-919 | WARN | number_locale_review |
| 167 | vimathqa-vimathqa_test_v1-1064 | WARN | embedded_choice_marker |
| 178 | vimathqa-vimathqa_test_v1-448 | ERROR | cross_split_duplicate |
| 178 | vimathqa-vimathqa_test_v1-448 | WARN | duplicate_question |
| 291 | vimathqa-vimathqa_train_v1-560 | ERROR | cross_split_duplicate |
| 291 | vimathqa-vimathqa_train_v1-560 | WARN | duplicate_question |
| 417 | vigsm8k-test-642 | WARN | number_locale_review |
| 472 | vigsm8k-train-1381 | WARN | number_locale_review |
| 511 | vigsm8k-train-1858 | WARN | number_locale_review |
| 513 | vigsm8k-train-1868 | WARN | number_locale_review |
| 582 | vigsm8k-train-2531 | WARN | number_locale_review |
| 586 | vigsm8k-train-2564 | WARN | number_locale_review |
| 764 | vigsm8k-train-4846 | WARN | number_locale_review |
| 865 | vigsm8k-train-6029 | WARN | number_locale_review |
| 927 | vigsm8k-train-6636 | WARN | number_locale_review |
| 996 | vigsm8k-train-7438 | WARN | number_locale_review |
| 1076 | vimathqa-vimathqa_test_v1-619 | WARN | duplicate_question |
| 1084 | vimathqa-vimathqa_test_v1-700 | WARN | duplicate_question |

## Mẫu rà soát và giới hạn

Đã chọn **30** mẫu, tối đa **10** mỗi nguồn, seed **20261129**. Tất cả được đánh dấu **not_reviewed**; việc chọn mẫu không phải đã kiểm nội dung. Không suy tỉ lệ lỗi dân số từ số findings tự động.

Mẫu trong `review_sample.jsonl`. Notebook hiển thị bảng, biểu đồ và ID để đối chiếu. Các lỗi ngữ nghĩa cần rà soát có bằng chứng; audit không tự sửa đáp án, không dò hết paraphrase và không chứng nhận đủ dữ liệu để train router.

## Bước tiếp theo

Xác minh các ERROR/nhóm trùng, nguồn/provenance và gold; ghi quyết định sửa/loại trước khi build/chia lại split. Chưa tải nguồn, dịch MATH, gọi model hoặc tạo nhãn trong lệnh audit.
