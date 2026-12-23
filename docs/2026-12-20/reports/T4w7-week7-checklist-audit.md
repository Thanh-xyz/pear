# T4w7 — Kiểm toán checklist tuần 7 (đề xuất tick)

Phạm vi chỉ đọc: checklist `docs/templates/weeks/week07.md`; không thay đổi checkbox. Dữ liệu notebook được kiểm chứng là chẩn đoán nội bộ `train532` (0 val/test), nên kết quả trên đó không được xem là held-out. Bằng chứng chính: `docs/2026-12-13/reports/181610-118668-label-chunks70-72-notebooks03-04-train532-and-heldout-eval-cli.md`; artifacts trong `data/processed/audits/2026-12-13/nb03-error-analysis-train532/` và `nb04-ablation-train532/`. Hash SHA-256: `eval/error_analysis.py` 9274be34dc5804ad07f425cc397921fba874ab57a21fa3c4cf9bb944350b2037; `eval/ablation.py` abb4dbeec5038ec3b7df6652656945696388271712d8a2c68b481a7c7789ae; `notebooks/03_error_analysis.ipynb` 3b6aaadc53d0cee3b47f605c766accb5f69add783b5ae60674cdfd334e28b70d; `notebooks/04_ablation.ipynb` e58768a3468b5a3d2c032b6c13e2aa32ca1b6d854bdeceda0e47e22cab772235.

| Tuần | Ô | Nhóm | Bằng chứng/đường dẫn | Còn thiếu |
|---|---|---|---|---|
| 7 | Ma trận nhầm lẫn trên test | B | `notebooks/03_error_analysis.ipynb`; PNG `data/processed/audits/2026-12-13/nb03-error-analysis-train532/figures/confusion_matrix.png`; chẩn đoán 532 dòng | Ma trận trên test đóng băng |
| 7 | Tính tỉ lệ under-route/over-route theo nguồn | B | Cùng notebook; `error_rates_by_source.png`; train532: under 131 (24,62%), over 92 (17,29%), over-route modeled cost $0.015944 | Số liệu held-out theo nguồn |
| 7 | Xem tay 30 câu under-route | B | `error_review_sample_not_reviewed.jsonl`, 30 mẫu, `review_status=not_reviewed` | Nhận xét review tay |
| 7 | Xem tay 20 câu over-route | B | Cùng JSONL, 20 mẫu, `review_status=not_reviewed` | Nhận xét review tay |
| 7 | Phân tích non-monotonic | B | Notebook/reports: train532 local_ok_pro_wrong 2/532; local_ok_flash_wrong 3/532; flash_ok_pro_wrong 1/532 | Giải thích từng trường hợp trên test |
| 7 | Ablation kích thước train 10/25/50/100% | B | `nb04-ablation-train532/train_size_ablation.csv`; inner split 400/132; local AUC 0,5700→0,6829, APGR 0,7174→0,7335 | Kết quả val/test, kết luận đủ nhãn |
| 7 | Ablation feature | B | `feature_ablation.csv`; manual 22 features local_auc 0,5503/APGR 0,6976; tfidf binary 0,6829/0,7335 | So sánh xác nhận val/test |
| 7 | So sánh router 2 tầng/3 tầng | B | `tier_count_comparison.csv`; train diagnostic: tau 0,5 tiết kiệm mô phỏng 51,04% | Đánh giá held-out |
| 7 | Tổng quát hóa leave-one-source-out | B | `loso_ablation.csv`; train diagnostic APGR math_vi 0,7616; vnhsge 0,7403; vigsm8k 0,7376; vimathqa 0,7182 | Kết quả trên dữ liệu đánh giá chốt |
| 7 | Độ nhạy giá Pro -50% (nếu có thời gian) | B | `price_sensitivity_ablation.csv`; diagnostic 0,5× tau*=0,65 | Xác nhận val/test hoặc ghi rõ không làm |
| 7 | Ngày 3: chương 1–4 | B | `report/draft.md` có cấu trúc 8 chương và nội dung chương 1–4 | Bản hoàn thiện/đối chiếu cuối |
| 7 | Ngày 4: chương 5–6 | B | `report/draft.md`; chương 6 còn placeholder pending val/test | Điền kết quả val/test, hoàn thiện |
| 7 | Ngày 5: chương 7–8, tóm tắt, phụ lục | B | `report/draft.md` có chương 7–8 và phụ lục; kết quả held-out pending | Hoàn thiện số liệu/kết luận |
| 7 | Báo cáo khớp report/results/*.csv | B | Có framework/artifacts diagnostic ở `data/processed/audits/2026-12-13/nb04-ablation-train532/`; không có CSV trong `report/results/` được tìm thấy | CSV kết quả chính và đối chiếu số liệu |
| 7 | Hình có caption, đơn vị, font đọc được | B | Report 13/12 ghi 6 PNG notebook được kiểm trực quan; report draft hiện diện | Chưa xác minh toàn bộ hình trong bản báo cáo cuối/caption và đơn vị |
| 7 | Trích dẫn đầy đủ | B | Draft có chương liên quan và dẫn nguồn trong nội dung | Chưa kiểm toán tính đầy đủ của toàn bộ trích dẫn |
| 7 | Nhờ bạn đọc thử chương 1 và 6 | C | Không tìm thấy biên bản/nhận xét đọc thử trong phạm vi đã dò | Bằng chứng người đọc và phản hồi |
| 7 | Cập nhật docs/templates/progress.md | C | File có thay đổi trong Git working tree nhưng không có bằng chứng nội dung cập nhật cho checklist/đợt này | Xác nhận cập nhật tương ứng sau audit |
| 7 | Notebook phân tích lỗi + ablation, ≥4 phân tích có hình/bảng | A | `notebooks/03_error_analysis.ipynb`, `04_ablation.ipynb`; report 13/12 xác nhận clean Run All, 6 PNG; ablation có 5 bảng CSV và 4 PNG | Chưa có val/test; tiêu chí artifact offline đạt |
| 7 | Bản nháp báo cáo đủ 8 chương | A | `report/draft.md`: hiện diện tiêu đề chương 1–8 và phụ lục; SHA-256 nêu trên | Nội dung kết quả held-out còn pending; chỉ xác nhận đủ chương |

## Tổng hợp

| Tuần | A | B | C | Tổng |
|---|---:|---:|---:|---:|
| 7 | 2 | 16 | 2 | 20 |

Nhóm A chỉ xác nhận artifact/tiêu chí cấu trúc hiện có, không xác nhận chất lượng kết luận held-out. Nhóm B có code/test hoặc artifact diagnostic nhưng thiếu dữ liệu val/test, review hoặc nghiệm thu cuối. Nhóm C không thấy bằng chứng sau phạm vi dò; riêng progress.md đang modified nhưng không thể quy thay đổi đó cho cập nhật checklist này.
