# Tuần 4 (14/12 – 20/12): Router nâng cao (R4–R7)

> **Trạng thái:** IN_PROGRESS (trọn bộ mã nguồn offline R4–R7 DONE — `phobert.py`, `llm_router.py`, `cascade.py`, `threshold.py`) — đã triển khai và kiểm thử offline toàn bộ 4 router Tuần 4 (`src/routers/phobert.py`, `src/routers/llm_router.py` với 6/6 few-shot `train` và 0 rò rỉ held-out, `src/routers/cascade.py`, `src/routers/threshold.py`), đóng đủ 5 findings từ `qa_reviewer` độc lập (`338/338` targeted pytest PASS, 13/12/2026) và đã có benchmark chẩn đoán R6/R7 trên `train438` OOF; chưa có checkpoint PhoBERT Kaggle thật, chưa chạy R5 live và chưa chấm bảng tổng hợp R1–R7 chính thức trên `val` (chờ phủ nhãn `val`). [Report R4/R5+RunChains](../../2026-12-13/reports/160719-346238-label-chunks61-63-and-week4-5-run-chains-r4-r5-offline-prep.md) · [Report R6/R7](../../2026-12-13/reports/135650-895960-pr13-r6-r7-diagnostic-train438-and-chunk54-block.md). Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** hoàn thiện bảng so sánh tất cả router trên val; chọn ra 1–2 router tốt nhất đưa vào proxy.

**Code cần viết:**
```
notebooks/02_phobert_kaggle.ipynb   # R4 (chạy trên Kaggle)
src/routers/phobert.py              # load model đã train, predict trên CPU
src/routers/llm_router.py           # R5
src/routers/cascade.py              # R6
src/routers/threshold.py            # R7: chọn τ theo ngân sách
```

---

## Ngày 1–2 (T2–T3 14–15/12): R4 PhoBERT trên Kaggle

- [ ] Notebook Kaggle (bật GPU T4, Internet ON):
  - Model: `vinai/phobert-base-v2`. Đầu vào cần **tách từ** (PhoBERT yêu cầu word-segmented, dùng `py_vncorenlp` hoặc `underthesea.word_tokenize`). Max length 256.
  - Head: multi-label 3 output (P(local đúng), P(flash đúng), P(pro đúng)), loss BCE, `pos_weight` theo tỉ lệ lớp.
  - Train 3–5 epoch, lr 2e-5, batch 16, early stopping theo AUC trên val.
  - So sánh thêm: `xlm-roberta-base` (không cần tách từ) hoặc `bge-m3` fine-tune.
- [ ] Xuất model + tokenizer, tải về `models/phobert_router/`.
- [ ] `src/routers/phobert.py`: inference trên **CPU**, đo latency/câu. PhoBERT-base trên CPU khoảng 30–80ms; nếu quá chậm thì dùng ONNX hoặc quantize int8.
- [ ] Đánh giá bằng simulator, so với R2/R3.

## Ngày 3 (T4 16/12): R5 LLM-as-router

- [ ] Prompt cho Flash-Lite (hoặc Flash, thinking tắt): đưa đề bài vào, yêu cầu trả về JSON `{"difficulty": 1-5, "reason": "..."}`, kèm 6 ví dụ few-shot lấy từ train (2 dễ, 2 vừa, 2 khó).
- [ ] Ánh xạ difficulty sang tầng (1–2 → local, 3 → Flash, 4–5 → Pro). Hoặc dùng difficulty làm score để quét ngưỡng.
- [ ] Chạy trên val (~500 lượt gọi, rẻ). Ghi lại **chi phí và latency của chính router**. Đây là điểm yếu cần phân tích: router tốn thêm 1 lượt gọi API.
- [ ] Thử thêm: cho chính model local tự chấm độ khó (0đ nhưng chậm).

## Ngày 4 (T5 17/12): R6 Cascade

- [ ] Cách A (self-consistency): local sinh k = 3 lời giải (temperature 0.7). Nếu ≥ 2/3 đáp án trùng nhau thì chấp nhận, ngược lại chuyển lên Flash. Ở Flash làm tương tự để quyết định có chuyển lên Pro không.
  ⚠ Cần gọi thêm model: local miễn phí nhưng chậm gấp k lần. Chạy trên **val** và tập **mẫu 200 câu** nếu thời gian không cho phép.
- [ ] Cách B (verify): model rẻ tự kiểm tra lời giải ("Lời giải trên có đúng không? Trả lời CÓ/KHÔNG"), rồi chuyển lên tầng trên nếu KHÔNG.
- [ ] Cách C (lai): router dự đoán (R3/R4) đưa thẳng câu khó lên Pro, câu còn lại mới đi cascade. Tránh lãng phí local cho câu chắc chắn khó.
- [ ] Ghi latency cộng dồn: cascade thường rẻ nhưng **latency cao** với câu bị chuyển nhiều tầng. Đây là trade-off cần nêu trong báo cáo.

## Ngày 5 (T6 18/12): R7 Ngưỡng & chọn router

- [ ] Hàm chọn τ theo ràng buộc: (a) "tối đa accuracy với ngân sách ≤ X$/1000 câu"; (b) "chi phí nhỏ nhất với acc ≥ 95% B2".
- [ ] Hiệu chỉnh xác suất (calibration: Platt / isotonic) trên val. Vẽ reliability diagram.
- [ ] **Bảng tổng hợp trên val** (R1–R7): AUC, APGR, CPT50, CPT80, acc và cost ở τ tối ưu, latency router.
- [ ] Chọn **router chính** (dự kiến R3 hoặc R4, kèm cascade C) cho proxy.

## Ngày 6–7 (T7–CN 19–20/12): Củng cố

- [ ] Cập nhật Pareto v2 với tất cả router.
- [ ] Ghi chú phương pháp R4–R7 vào `docs/templates/notes/methods.md`.
- [ ] Chọn **tập câu khó** cho tuần 5: các câu trong val + test có nhãn 2 hoặc 3 (dự kiến 200–300 câu).
- [ ] docs/templates/progress.md.

---

## Bàn giao cuối tuần 4

| Bàn giao | Tiêu chí |
|---|---|
| PhoBERT router | AUC trên val, latency CPU |
| R5, R6, R7 | Có trong bảng tổng hợp |
| Bảng router đầy đủ trên val | 7 router + baseline |
| Router chính được chọn | Ghi lý do trong docs/templates/progress.md |

## Nếu bị trễ

Bỏ R5 (giữ R6 vì là RQ2). PhoBERT có thể thay bằng fine-tune nhanh `bge-m3` + head; nếu vẫn trễ thì để thành "hướng phát triển".

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.
