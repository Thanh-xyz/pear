# Tuần 7 (04/01 – 10/01): Phân tích lỗi, Ablation, Viết báo cáo

> **Trạng thái:** IN_PROGRESS (offline prep + diagnostic notebooks DONE — 13/12/2026). Đã triển khai & kiểm thử offline [eval/error_analysis.py](../../../eval/error_analysis.py) (22 tests), [eval/ablation.py](../../../eval/ablation.py) (26 tests), cập nhật [methods.md](../notes/methods.md), dựng bản nháp 8 chương [report/draft.md](../../../report/draft.md), và chạy Clean Run All 0 lỗi 2 notebook [03_error_analysis.ipynb](../../../notebooks/03_error_analysis.ipynb) + [04_ablation.ipynb](../../../notebooks/04_ablation.ipynb) trên chẩn đoán `train532` (`0 val/test`, 6 PNG đã kiểm trực quan; **409/409 targeted pytest PASS** trên 18 suites). Xem [Report Chunks 70–72+NB03/04+HeldoutCLI](../../2026-12-13/reports/181610-118668-label-chunks70-72-notebooks03-04-train532-and-heldout-eval-cli.md). Các checkbox bên dưới vẫn giữ nguyên `[ ]` vì chưa có kết quả đánh giá tập `test`, review tay 30/20 câu thực tế và bản báo cáo đã điền số liệu held-out. Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** hiểu **vì sao** router đúng/sai; viết xong bản nháp báo cáo hoàn chỉnh.

**Code / tài liệu:** `notebooks/03_error_analysis.ipynb`, `notebooks/04_ablation.ipynb`, `report/` (LaTeX/Overleaf hoặc Word theo yêu cầu môn).

---

## Ngày 1 (T2 04/01): Phân tích lỗi router

- [ ] Ma trận nhầm lẫn (tầng dự đoán × nhãn thật) trên test.
- [ ] Hai loại lỗi, **chi phí khác nhau**:
  - **Under-route** (câu khó gửi xuống tầng rẻ): làm **mất chất lượng**
  - **Over-route** (câu dễ gửi lên Pro): làm **mất tiền**
  → Tính tỉ lệ từng loại theo nguồn.
- [ ] Xem tay 30 câu under-route: có điểm chung không (câu ngắn nhưng khó? đánh đố? cần tính toán nhiều bước?).
- [ ] Xem tay 20 câu over-route.
- [ ] Phân tích các câu "non-monotonic" (local đúng, Pro sai): vì sao?

## Ngày 2 (T3 05/01): Ablation

- [ ] **Kích thước dữ liệu train:** train router với 10/25/50/100% train set → AUC/APGR. Tức là cần bao nhiêu nhãn là đủ?
- [ ] **Feature:** embedding chỉ dùng một mình / + feature thủ công / + nguồn dữ liệu.
- [ ] **Số tầng:** router 2 tầng (Flash/Pro) so với 3 tầng (local/Flash/Pro). Tầng local đóng góp bao nhiêu phần tiết kiệm?
- [ ] **Tổng quát hóa giữa các nguồn:** train trên 3 nguồn, test trên nguồn còn lại (leave-one-source-out). Router có bị "học thuộc nguồn" không?
- [ ] (Nếu có thời gian) Độ nhạy với giá: nếu giá Pro giảm 50% thì τ tối ưu thay đổi thế nào?

## Ngày 3–5 (T4–T6 06–08/01): Viết báo cáo

Dàn ý (tận dụng `docs/templates/notes/*`):

1. **Mở đầu:** bối cảnh gia sư AI, chi phí/latency, mục tiêu, đóng góp (3–4 gạch đầu dòng)
2. **Cơ sở lý thuyết & liên quan:** LLM routing (RouteLLM, Hybrid LLM), cascade (FrugalGPT), CoT / self-consistency / prompt chaining, PhoBERT
3. **Dữ liệu:** 4 nguồn, quy trình dịch MATH, quy trình tạo nhãn, thống kê (bảng + hình từ EDA)
4. **Kiến trúc hệ thống:** sơ đồ proxy, các tầng, log
5. **Phương pháp:** R1–R7, C0–C3, cache
6. **Thực nghiệm:** thiết lập (model, giá, phần cứng), metric, kết quả val, **kết quả test** (bảng chính + Pareto), RQ1–RQ3
7. **Phân tích:** lỗi, ablation, chain, cache, trade-off latency của cascade
8. **Kết luận & hướng phát triển:** tích hợp vào hệ thống chung, router online learning từ feedback, hỗ trợ ảnh/hình học
- **Phụ lục:** prompt đầy đủ, hyperparameter, ví dụ trace

- [ ] Ngày 3: chương 1–4
- [ ] Ngày 4: chương 5–6
- [ ] Ngày 5: chương 7–8, tóm tắt, phụ lục

## Ngày 6–7 (T7–CN 09–10/01): Rà soát

- [ ] Kiểm tra mọi số liệu trong báo cáo khớp với file kết quả (`report/results/*.csv`), không chép tay.
- [ ] Tất cả hình có caption, trục có đơn vị, font đọc được.
- [ ] Trích dẫn đầy đủ.
- [ ] Nhờ một bạn đọc thử chương 1 và chương 6.
- [ ] docs/templates/progress.md.

---

## Bàn giao cuối tuần 7

| Bàn giao | Tiêu chí |
|---|---|
| Notebook phân tích lỗi + ablation | ≥ 4 phân tích có hình/bảng |
| Bản nháp báo cáo | Đủ 8 chương |

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.
