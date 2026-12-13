# Tuần 5 (21/12 – 27/12): Prompt Chaining + Semantic Cache

> **Trạng thái:** IN_PROGRESS (trọn bộ mã nguồn offline Tuần 5 DONE — `src/chains/`, `src/cache.py`, `scripts/run_chains.py`) — đã triển khai và kiểm thử offline `src/chains/` (`C0–C3`, `C2-mix`, 4 prompt tiếng Việt LaTeX-safe), `src/cache.py` (`SemanticCache` với `require_same_numbers=True`, đo 1.000 vector `bge-m3`: `p50=0,094 ms` / `p95=0,127 ms`) và `scripts/run_chains.py` (resumable runner nhãn 2–3, guard `--confirm-live-test`, đóng đủ 5 findings từ `qa_reviewer` độc lập, **338/338 targeted pytest PASS**, 13/12/2026); chưa chạy live trên tập khó `val` (nhãn 2–3), chưa chấm rubric Tutor 20 câu và chưa đo hit đúng/sai trên cặp paraphrase thật. [Report RunChains+R4/R5](../../2026-12-13/reports/160719-346238-label-chunks61-63-and-week4-5-run-chains-r4-r5-offline-prep.md) · [Report Chains+Cache](../../2026-12-13/reports/140117-340108-chains-c0-c3-and-math-safe-cache-offline-prep.md). Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** trả lời RQ3: chuỗi prompt cải thiện câu khó bao nhiêu, tốn thêm bao nhiêu. Thêm semantic cache.

**Code cần viết:**
```
src/chains/prompts/            # analyze.txt, solve.txt, verify.txt, tutor.txt
src/chains/chain.py            # các cấu hình C0–C3
src/cache.py                   # semantic cache
scripts/run_chains.py          # chạy các cấu hình chain trên tập khó, ghi log
```

---

## Ngày 1 (T2 21/12): Thiết kế chain

Thiết kế 4 cấu hình (cùng model Pro, hoặc thêm Flash để so sánh):

| Mã | Mô tả | Số lượt gọi |
|---|---|---|
| C0 | Zero-shot: chỉ hỏi thẳng, chỉ yêu cầu "Đáp án:" | 1 |
| C1 | CoT một prompt (prompt hiện tại trong `src/prompts.py`) | 1 |
| C2 | **Analyze → Solve → Verify(↺ tối đa 2)** | 3–5 |
| C3 | C2 + **Tutor**: viết lại theo kiểu sư phạm | 4–6 |

- [ ] **Analyze:** xác định dạng bài, kiến thức/công thức cần dùng, các bước dự kiến. Output JSON `{dang_bai, kien_thuc, ke_hoach}`.
- [ ] **Solve:** giải theo kế hoạch, kết thúc bằng "Đáp án:".
- [ ] **Verify:** kiểm tra từng bước và thế ngược đáp án (nếu được). Output JSON `{hop_le: bool, loi: "..."}`. Nếu không hợp lệ thì quay lại Solve kèm mô tả lỗi.
- [ ] **Tutor:** từ lời giải đã kiểm tra, viết hướng dẫn kiểu gia sư: gợi ý bước 1, hỏi ngược lại, không đưa đáp án ngay (chế độ `hint`) hoặc lời giải đầy đủ (chế độ `full`).
- [ ] Viết `chain.py`: mỗi bước gọi `get_client(tier).generate(...)`, cộng dồn token/cost/latency, ghi **trace** từng bước.

## Ngày 2 (T3 22/12): Chạy thử

- [ ] Chạy C0–C2 trên 20 câu khó, đọc trace để sửa prompt (verify có hay báo "hợp lệ" sai không? JSON có hỏng không?).
- [ ] Thử thay đổi: Analyze/Verify dùng **Flash** (rẻ), chỉ Solve dùng Pro. Đây là cấu hình **C2-mix** đáng thử để tối ưu chi phí.

## Ngày 3 (T4 23/12): Chạy chính thức

- [ ] `scripts/run_chains.py` trên **tập khó** (nhãn 2–3, từ val; test để dành cho tuần 6). Có resume.
- [ ] Bảng: accuracy, cost/câu, latency p50/p95, số vòng verify trung bình, cho C0, C1, C2, C2-mix.
- [ ] Đặc biệt xem **nhãn 3** (câu không model nào đúng khi gọi 1 lần): chain cứu được bao nhiêu câu?

## Ngày 4 (T5 24/12): Đánh giá Tutor (định tính)

- [ ] Chọn 20 câu, sinh C3 ở cả 2 chế độ.
- [ ] Rubric 1–5 điểm: **Đúng** (toán học), **Rõ ràng**, **Sư phạm** (gợi mở, không lộ đáp án ở chế độ hint), **Tiếng Việt tự nhiên**.
- [ ] Tự chấm + dùng Gemini Pro làm LLM-judge với cùng rubric, rồi so độ đồng thuận (tính tương quan). Ghi chú hạn chế: LLM-judge cùng họ model có thể thiên vị.

## Ngày 5 (T6 25/12): Semantic cache

- [ ] `src/cache.py`: lưu (embedding câu hỏi, câu trả lời, tier). Tìm cosine lớn nhất bằng numpy (hoặc FAISS nếu lớn). Nếu ≥ θ thì trả lời từ cache.
- [ ] Chọn θ: tạo **cặp paraphrase** bằng Flash cho 100 câu (đổi cách diễn đạt, giữ số) và **cặp gần giống nhưng khác số** (đổi một con số, đáp án đổi!). Đo tỉ lệ hit đúng và hit sai theo θ.
  ⚠ Với bài Toán, đổi 1 con số là đổi đáp án, nên θ phải rất cao, **hoặc** kết hợp so khớp chuỗi các con số trong đề. Đây là một phát hiện đáng viết vào báo cáo.
- [ ] Đo latency khi hit (dự kiến < 50ms) và khi miss.

## Ngày 6–7 (T7–CN 26–27/12): Tổng hợp

- [ ] Đồ thị: accuracy vs cost cho C0–C3 trên tập khó; histogram số vòng verify.
- [ ] Quyết định cấu hình chain đưa vào proxy (dự kiến C2-mix cho tầng Pro).
- [ ] Ghi chú vào `docs/templates/notes/methods.md` (chain + cache).
- [ ] docs/templates/progress.md.

---

## Bàn giao cuối tuần 5

| Bàn giao | Tiêu chí |
|---|---|
| `src/chains/` + prompts | Có trace từng bước |
| Bảng C0–C2(-mix) trên tập khó | acc / cost / latency |
| Đánh giá Tutor 20 câu | Rubric + LLM-judge |
| `src/cache.py` + phân tích θ | Bảng hit đúng/sai |

## Nếu bị trễ

Bỏ LLM-judge (chỉ tự chấm). Cache giảm xuống mức tối giản (chỉ khớp chính xác sau khi chuẩn hóa chuỗi).
Tuần 5 trùng dịp Giáng sinh: nên đặt các lượt chạy chain qua đêm.

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.
