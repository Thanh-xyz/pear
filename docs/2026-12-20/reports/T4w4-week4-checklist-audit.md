# T4w4 — kiểm toán checklist tuần 4 (chỉ đọc)

Phân loại theo bằng chứng repo; B nếu chỉ có code/test hoặc chưa chắc có artifact thực. Không tick checklist, không chạy train/API.

| Tuần | Ô | Nhóm | Bằng chứng/đường dẫn | Còn thiếu |
|---|---|---|---|---|
| Tuần 4 — R4 | Notebook Kaggle GPU T4/Internet; tokenizer, head, train/compare | B | `notebooks/kaggle_train_phobert_template.ipynb`; offline guard/tests, không có run Kaggle xác minh | Train thật và so sánh val |
| Tuần 4 — R4 | Xuất model + tokenizer `models/phobert_router` | C | Không thấy checkpoint thật trong `models/phobert_router` | Artifact model/tokenizer |
| Tuần 4 — R4 | Inference CPU + latency/câu | B | `src/routers/phobert.py`; AP018: 65/65 test pass, `latency_ms=unknown` | Checkpoint thật và latency CPU |
| Tuần 4 — R4 | Đánh giá simulator so R2/R3 | B | Router/tests offline; chưa có đánh giá held-out val | Kết quả simulator val |
| Tuần 4 — R5 | Prompt JSON và 6 few-shot train | B | `src/routers/llm_router.py`; report R4/R5 ghi offline prep | Kết quả prompt thực/live |
| Tuần 4 — R5 | Ánh xạ difficulty sang tầng/quét ngưỡng | B | Code R5/offline tests được nêu trong report R4/R5 | Kết quả trên dữ liệu thật |
| Tuần 4 — R5 | Chạy val ~500; cost/latency router | B | Report 18/12: heldout val 493 chưa đủ nhãn | Val đủ nhãn, đo cost/latency |
| Tuần 4 — R5 | Thử local model tự chấm | B | Không thấy kết quả chạy; xếp B do có code routing/offline | Thử nghiệm và số liệu thực |
| Tuần 4 — R6 | Cách A self-consistency k=3 | B | `src/routers/cascade.py`; diagnostic chỉ train438 OOF | Chạy val và latency/cost |
| Tuần 4 — R6 | Cách B verify | B | Cascade code/tests; không có kết quả held-out xác minh | Chạy verify trên val/mẫu thật |
| Tuần 4 — R6 | Cách C hybrid R3/R4 + cascade | B | Report R6/R7: train438 OOF diagnostic, 0 val/test | Đánh giá val thật |
| Tuần 4 — R6 | Ghi latency cộng dồn | B | Train438 report: mean 23.93s vs 21.78s predictive, không phải val | Latency val và kết luận thực nghiệm |
| Tuần 4 — R7 | Chọn τ theo budget/accuracy | B | `src/routers/threshold.py`; train438 OOF diagnostic có sweep | Chọn τ/đo trên val |
| Tuần 4 — R7 | Calibration Platt/isotonic + reliability diagram val | B | Code/tests `eval/plots.py`; AP010 11 pass, real_val_brier unknown | Calibration và plot val thật |
| Tuần 4 — R7 | Bảng R1-R7 trên val đầy đủ | B | Report 18/12 nêu heldout val 493 chưa đủ nhãn | Bảng đủ chỉ số val |
| Tuần 4 — R7 | Chọn router chính và lý do | B | Diagnostic train438 không phải quyết định val chính thức | Quyết định dựa trên val |
| Tuần 4 — Củng cố | Pareto v2 tất cả router | B | Có Pareto R2/R3/R6/R7 train438 diagnostic | Pareto R1-R7 trên val |
| Tuần 4 — Củng cố | Ghi phương pháp R4-R7 vào notes/methods.md | B | Report 13/12 nêu R6/R7 methods; chưa xác minh đủ R4-R7 | Đối chiếu đủ phương pháp |
| Tuần 4 — Củng cố | Tập câu khó tuần 5 từ val+test nhãn 2/3 | B | Report heldout ghi 57/987, chưa đủ val/test | Tập lọc đủ nhãn + provenance |
| Tuần 4 — Củng cố | Cập nhật progress | B | Không kiểm templates theo yêu cầu; không lấy checklist làm bằng chứng | Xác minh trạng thái hiện hành |
| Tuần 4 — Bàn giao | PhoBERT AUC val và latency CPU | B | 65/65 offline tests; checkpoint/latency unknown | AUC val và latency thật |
| Tuần 4 — Bàn giao | R5/R6/R7 trong bảng tổng hợp | B | Có code/diagnostic nhưng chưa có bảng val R1-R7 | Bảng tổng hợp val |
| Tuần 4 — Bàn giao | Bảng router đầy đủ val, 7 router + baseline | B | Report 18/12: val 493 chưa đủ nhãn | Kết quả val đầy đủ |
| Tuần 4 — Bàn giao | Router chính + lý do trong progress | B | Chưa xác minh progress; không suy diễn lựa chọn | Bằng chứng lựa chọn và lý do |

## Tổng theo tuần

| Tuần | A | B | C | Tổng ô |
|---|---:|---:|---:|---:|
| Tuần 4 | 0 | 23 | 1 | 24 |
