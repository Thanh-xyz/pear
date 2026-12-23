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

- [x] **Analyze:** xác định dạng bài, kiến thức/công thức cần dùng, các bước dự kiến. Output JSON `{dang_bai, kien_thuc, ke_hoach}`. _(đóng offline 23/12/2026, review AP5002 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5002/`; không chứng nhận chạy thật/chất lượng model)_
- [x] **Solve:** giải theo kế hoạch, kết thúc bằng "Đáp án:". _(đóng offline 23/12/2026, review AP5002 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5002/`; không chứng nhận chạy thật/chất lượng model)_
- [x] **Verify:** kiểm tra từng bước và thế ngược đáp án (nếu được). Output JSON `{hop_le: bool, loi: "..."}`. Nếu không hợp lệ thì quay lại Solve kèm mô tả lỗi. _(đóng offline 23/12/2026, review AP5002 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5002/`; không chứng nhận chạy thật/chất lượng model)_
- [ ] **Tutor:** từ lời giải đã kiểm tra, viết hướng dẫn kiểu gia sư: gợi ý bước 1, hỏi ngược lại, không đưa đáp án ngay (chế độ `hint`) hoặc lời giải đầy đủ (chế độ `full`).
  - 22/12 chặn Tutor khi chưa Verify (`AP017`, test offline) — chưa tick: chưa chạy C3 thật/rubric Tutor (`AP027` BLOCKED do thiếu `nbconvert` trong .venv).
- [x] Viết `chain.py`: mỗi bước gọi `get_client(tier).generate(...)`, cộng dồn token/cost/latency, ghi **trace** từng bước.
  - 22/12 `AP017`+`AP023` (review độc lập `AP025`/`AP023-R1`): Tutor chỉ chạy khi Verify đạt; C3/C3-mix lỗi → `final_text=None`, `correct=null`, proxy không cache. Offline/synthetic, chưa chạy thật. `data/processed/autopilot/20261222-sol2/artifacts/AP017/report.md`.

## Ngày 2 (T3 22/12): Chạy thử

- [ ] Chạy C0–C2 trên 20 câu khó, đọc trace để sửa prompt (verify có hay báo "hợp lệ" sai không? JSON có hỏng không?).
- [ ] Thử thay đổi: Analyze/Verify dùng **Flash** (rẻ), chỉ Solve dùng Pro. Đây là cấu hình **C2-mix** đáng thử để tối ưu chi phí.

## Ngày 3 (T4 23/12): Chạy chính thức

- [ ] `scripts/run_chains.py` trên **tập khó** (nhãn 2–3, từ val; test để dành cho tuần 6). Có resume.
- [ ] Bảng: accuracy, cost/câu, latency p50/p95, số vòng verify trung bình, cho C0, C1, C2, C2-mix.
- [ ] Đặc biệt xem **nhãn 3** (câu không model nào đúng khi gọi 1 lần): chain cứu được bao nhiêu câu?

## Ngày 4 (T5 24/12): Đánh giá Tutor (định tính)

- [ ] Chọn 20 câu, sinh C3 ở cả 2 chế độ.
- [x] Rubric 1–5 điểm: **Đúng** (toán học), **Rõ ràng**, **Sư phạm** (gợi mở, không lộ đáp án ở chế độ hint), **Tiếng Việt tự nhiên**. _(đóng offline 23/12/2026, review AP5002 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5002/`; không chứng nhận chạy thật/chất lượng model)_
- [ ] Tự chấm + dùng Gemini Pro làm LLM-judge với cùng rubric, rồi so độ đồng thuận (tính tương quan). Ghi chú hạn chế: LLM-judge cùng họ model có thể thiên vị.

## Ngày 5 (T6 25/12): Semantic cache

- [x] `src/cache.py`: lưu (embedding câu hỏi, câu trả lời, tier). Tìm cosine lớn nhất bằng numpy (hoặc FAISS nếu lớn). Nếu ≥ θ thì trả lời từ cache. _(đóng offline 23/12/2026, review AP5002 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5002/`; không chứng nhận chạy thật/chất lượng model)_
- [ ] Chọn θ: tạo **cặp paraphrase** bằng Flash cho 100 câu (đổi cách diễn đạt, giữ số) và **cặp gần giống nhưng khác số** (đổi một con số, đáp án đổi!). Đo tỉ lệ hit đúng và hit sai theo θ.
  ⚠ Với bài Toán, đổi 1 con số là đổi đáp án, nên θ phải rất cao, **hoặc** kết hợp so khớp chuỗi các con số trong đề. Đây là một phát hiện đáng viết vào báo cáo.
- [ ] Đo latency khi hit (dự kiến < 50ms) và khi miss.

## Ngày 6–7 (T7–CN 26–27/12): Tổng hợp

- [ ] Đồ thị: accuracy vs cost cho C0–C3 trên tập khó; histogram số vòng verify.
- [ ] Quyết định cấu hình chain đưa vào proxy (dự kiến C2-mix cho tầng Pro).
- [x] Ghi chú vào `docs/templates/notes/methods.md` (chain + cache). _(đóng offline 23/12/2026, review AP5002 CLOSE: `data/processed/autopilot/20261222-sol2/artifacts/AP5002/`; không chứng nhận chạy thật/chất lượng model)_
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

## Ghi chú tiến độ autopilot (22/12/2026, worker xingchiapi `gpt-6.1-sol`)

> Toàn bộ là kết quả **offline/synthetic**, không gọi API thật và chưa có nhãn val/test mới. Chưa tick ô nào cần chạy thật. Chi tiết mỗi task: `data/processed/autopilot/20261222-sol2/artifacts/<AP>/` và `tasks/<AP>/result.json`.

| Task | Nội dung | Trạng thái | Ghi chú |
|---|---|---|---|
| AP017+AP023 | Chặn Tutor khi chưa Verify; sửa test resume | done, review PASS/WARN | đã tick `chain.py` ở trên |
| AP031 | JSON Verify chặt hơn | done, review PASS | chỉ offline |
| AP028 | Notebook cache correct-entry precision | done, review WARN | worker tự cài `nbconvert` vào `.venv` (ngoài phạm vi) |
| AP038 | Xác thực schema Analyze | **blocked** (sửa 3 file test ngoài phạm vi); review `AP090` WARN LOW: assertion Verify→Tutor không nới lỏng, nhưng delta riêng của AP038 chưa chứng nhận được | chưa tick |
| AP039 | Semantic cache nhất quán khi ghi lỗi/đồng thời | **blocked** (cổng phạm vi); kết quả worker 80 test pass | chưa review độc lập |
| AP040 | Ghép điểm Tutor theo ID hai phía | **blocked** (cổng phạm vi); kết quả worker 96 test pass | chưa review độc lập; ô rubric Tutor vẫn mở |

### Bổ sung đợt 2 (22/12/2026, ghi lúc chạy)

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP052 | Làm nghiêm JSON rubric Tutor trước khi tính độ đồng thuận | chờ chạy |
| AP055 | Bảng so sánh chain ghép cặp theo ID với mẫu số minh bạch | done, review PASS |
| AP057 | Chặn chain tiếp tục khi Solve hoặc Verify lỗi dù response chứa nội dung hợp lệ | **blocked** (cổng/worker); worker PASS, chưa có phân xử độc lập; AP057-R1=BLOCKED |
| AP061 | Làm nghiêm JSONL và vector đầu vào của cache evaluator | **blocked** (cổng/worker); worker PASS, chưa có phân xử độc lập |
| AP063 | Bảng chain tách split và mode không trộn hint với full | **blocked** (cổng/worker); worker PASS, chưa có phân xử độc lập |
| AP066 | Chẩn đoán Verify chấp nhận sai với mẫu số minh bạch | done, review PASS |
| AP068 | Packet provenance cho cặp kiểm tra semantic cache | đang running |
| AP069 | Packet chấm Tutor khóa nội dung theo ID và hash | chờ chạy |

> Offline/synthetic, chưa tick ô cần chạy thật. Task `blocked` chờ phân xử độc lập `AP091`–`AP093`; `AP092` kết luận `AP039` BLOCKED (sửa `proxy/pipeline.py` ngoài write_scope queue), `AP040`/`AP042` WARN.

**Phân xử độc lập 22/12 (`AP092`):** `AP039` **BLOCKED** (sửa `proxy/pipeline.py` ngoài write_scope queue; 80 test pass), `AP040` WARN (96 pass). `AP038`: `AP090` WARN LOW.

<!-- AUTOPILOT-STATUS:BEGIN -->
### Bảng trạng thái hợp nhất autopilot (cập nhật lúc ghi; thay thế các trạng thái cũ ở trên)

> Offline/synthetic. Task `done` = qua cổng; review độc lập ghi trong ngoặc. Chưa tick ô cần chạy thật.

| Task | Nội dung | Trạng thái |
|---|---|---|
| AP011 | Audit an toàn số học và mẫu số của cache evaluator | done, gate PASS (worker WARN, không cần review) |
| AP012 | Audit trace và cộng dồn chi phí của chain evaluator | done, gate PASS (worker WARN, không cần review) |
| AP017 | Chặn Tutor dùng lời giải chưa qua Verify | blocked, chưa có phân xử độc lập (worker PASS) |
| AP018 | Ràng buộc resume của runner chain với fingerprint | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP019 | Làm nghiêm ingestion và JSON round-trip của chain evaluator | done, review WARN (AP019-R2) |
| AP020 | Bổ sung precision tính đúng entry cho cache evaluator | done, review PASS (AP020-R1) |
| AP027 | Notebook offline cho chain C0–C3 và rubric Tutor | blocked, chưa có phân xử độc lập (worker BLOCKED) |
| AP028 | Notebook cache có correct-entry precision và cảnh báo synthetic | done, review WARN (AP028-R1) |
| AP031 | Làm nghiêm JSON Verify để không chấp nhận phản hồi mơ hồ | done, review PASS (AP031-R2) |
| AP038 | Xác thực schema Analyze trước khi chuyển sang Solve | blocked, chưa có phân xử độc lập (worker PASS) |
| AP039 | Bảo toàn tính nhất quán semantic cache khi ghi lỗi và chạy đồng thời | BLOCKED (AP092: sửa proxy/pipeline.py ngoài write_scope queue) |
| AP040 | Ghép điểm Tutor theo định danh hai phía, không ghép ngầm theo vị trí | WARN (AP092) |
| AP052 | Làm nghiêm JSON rubric Tutor trước khi tính độ đồng thuận | chờ chạy |
| AP055 | Bảng so sánh chain ghép cặp theo ID với mẫu số minh bạch | done, review PASS (AP055-R1) |
| AP057 | Chặn chain tiếp tục khi Solve hoặc Verify lỗi dù response chứa nội dung hợp lệ | blocked, chưa có phân xử độc lập (worker PASS) |
| AP061 | Làm nghiêm JSONL và vector đầu vào của cache evaluator | blocked, chưa có phân xử độc lập (worker PASS) |
| AP063 | Bảng chain tách split và mode không trộn hint với full | blocked, chưa có phân xử độc lập (worker PASS) |
| AP066 | Chẩn đoán Verify chấp nhận sai với mẫu số minh bạch | done, review PASS (AP066-R1) |
| AP068 | Packet provenance cho cặp kiểm tra semantic cache | done, review PASS (AP068-R1) |
| AP069 | Packet chấm Tutor khóa nội dung theo ID và hash | done, review PASS (AP069-R1) |
| AP097 | Phân rã chi phí và độ trễ chain theo bước và tầng | done, review WARN (AP097-R1) |
| AP103 | Minh họa cache chọn nhầm entry khi thêm distractor | blocked, chưa có phân xử độc lập (worker PASS) |
| AP104 | Bootstrap ghép nhóm cho so sánh cấu hình chain | done, review PASS (AP104-R1) |
| AP109 | Chẩn đoán quỹ đạo sửa lời giải qua các vòng Verify | done, review PASS (AP109-R2) |
| AP110 | Kiểm biến hình cache cho công thức và số thay đổi | done, review PASS (AP110-R1) |
| AP113 | Chuẩn hóa telemetry chain trước khi cộng dồn | done, review PASS (AP113-R1) |
| AP116 | Notebook CI ghép nhóm cho so sánh chain | done, review PASS (AP116-R2) |
| AP117 | Notebook phân rã chi phí chain theo bước, tầng và retry | done, review WARN (AP117-R1) |
| AP119 | Regression chống rò trạng thái giữa các lần chạy chain | done, review PASS (AP119-R1) |
| AP120 | Ví dụ đo lookup cache theo kích thước và tách hit/miss | done, review PASS (AP120-R1) |
| AP125 | Notebook kiểm tra Verify sai và quỹ đạo retry theo scope | done, review WARN (AP125-R1) |
| AP128 | Ví dụ khóa lựa chọn cache trên synthetic validation rồi replay holdout | done, review WARN (AP128-R1) |
| AP133 | Ví dụ ghép cặp C2 và C2-mix bằng lịch client giả khóa trước | done, review PASS (AP133-R1) |
| AP139 | Notebook cứu và làm mất đáp án đúng ở nhóm nhãn 3 | blocked, chưa có phân xử độc lập (worker PASS) |
| AP141 | Bảo vệ cache trước số viết liền biến và đơn vị | done, review PASS (AP141-R1) |
| AP144 | Xác thực ngân sách retry chain trước mọi lời gọi | blocked, chưa có phân xử độc lập (worker PASS) |
| AP148 | Notebook kiểm provenance và đồng thuận rubric Tutor | blocked, chưa có phân xử độc lập (worker WARN) |
| AP149 | Ví dụ nối packet review cache với evaluator bằng ID và hash | done, review PASS (AP149-R1) |
| AP153 | Bảo toàn placeholder dạng văn bản trong prompt Analyze–Solve–Verify–Tutor | done, review PASS (AP153-R1) |
| AP155 | Nối packet Tutor với judge replay có định danh và lỗi riêng từng mẫu | done, review PASS (AP155-R1) |
| AP158 | Notebook review provenance cặp cache trước khi xuất evaluator | blocked, chưa có phân xử độc lập (worker WARN) |
| AP164 | Notebook kiểm lỗi judge replay trên packet Tutor khóa trước | done, review PASS (AP164-R1) |
| AP170 | Ví dụ ghép cặp C3 hint–full và tách chi phí viết lại Tutor | done, review PASS (AP170-R1) |
| AP173 | Đồng bộ thay thế entry cache giữa exact lookup và semantic lookup | done, review PASS (AP173-R1) |
| AP179 | Ablation offline về đóng góp của feedback Verify | done, review PASS (AP179-R1) |
| AP182 | Kiểm biến hình cho bootstrap chain ghép nhóm | done, review PASS (AP182-R1) |
| AP184 | Chuẩn hóa lỗi exception tại Solve Verify và Tutor | blocked, chưa có phân xử độc lập (worker PASS) |
| AP185 | Regression hình học cosine của semantic cache | blocked, chưa có phân xử độc lập (worker PASS) |
| AP189 | Quét ngân sách Verify bằng lịch phản hồi synthetic khóa trước | done, review PASS (AP189-R1) |
| AP193 | Kiểm đóng góp của kế hoạch Analyze bằng đối chứng synthetic khóa trước | done, review PASS (AP193-R1) |
| AP196 | Kiểm biên độ kết luận correctness khi quan sát còn thiếu | done, review PASS (AP196-R1) |
| AP200 | Cô lập entry cache khỏi sửa đổi từ phía caller | blocked, chưa có phân xử độc lập (worker PASS) |
| AP203 | Đối chứng Verify bỏ sót lời giải đúng bằng oracle synthetic | blocked, chưa có phân xử độc lập (worker PASS) |
| AP208 | Minh họa tail latency chain khi các bước chậm cùng xuất hiện | done, review PASS (AP208-R1) |
| AP209 | Kiểm rủi ro cache khi encoder đổi hệ tọa độ embedding | done, review PASS (AP209-R1) |
| AP211 | Đo độ nhạy đồng thuận Tutor với thiên lệch chấm điểm và trần rubric | done, review WARN (AP211-R1) |
| AP212 | Đối chứng lỗi đáp án phát sinh riêng ở bước viết lại Tutor | done, review PASS (AP212-R1) |
| AP220 | Fault injection checkpoint chain khi gián đoạn giữa hai cấu hình | done, review PASS (AP220-R1) |
| AP225 | Tạo packet rà dấu hiệu lộ đáp án trong Tutor hint mà không tự chấm rubric | done, review PASS (AP225-R1) |
| AP230 | Chẩn đoán lời giải đứng yên và chu kỳ lặp trong retry chain | done, review PASS (AP230-R1) |
| AP236 | Đối chứng cache với phủ định và đổi quan hệ nhưng giữ nguyên số | done, review PASS (AP236-R1) |
| AP237 | Phân tầng hiệu ứng chain theo nguồn để tránh kết luận từ tỷ trọng lệch | done, review PASS (AP237-R1) |
| AP241 | Ước lượng bất định cache theo nhóm câu hỏi gốc | done, review PASS (AP241-R1) |
| AP242 | Tạo phiếu chấm Tutor che cấu hình và khôi phục định danh | done, review PASS (AP242-R1) |
| AP246 | Notebook rà chu kỳ Solve và lời giải đứng yên theo trace | done, review WARN (AP246-R1) |
| AP250 | Notebook bất định cache theo nhóm câu hỏi gốc | done, review PASS (AP250-R1) |
| AP251 | Notebook quy trình chấm Tutor che cấu hình | blocked, chưa có phân xử độc lập (worker WARN) |
| AP257 | Notebook đối chiếu hiệu ứng chain theo nguồn và tỷ trọng chuẩn | blocked, chưa có phân xử độc lập (worker PASS) |
| AP258 | Notebook lợi ích cache theo tần suất lặp và đơn vị mẫu số | blocked, chưa có phân xử độc lập (worker WARN) |
| AP264 | Notebook truy nguyên đáp án đổi riêng tại Tutor | blocked, chưa có phân xử độc lập (worker WARN) |
| AP265 | Notebook tail latency chain với bước chậm đồng thời | blocked, chưa có phân xử độc lập (worker PASS) |
| AP269 | Notebook truy nguyên đối chứng nội dung kế hoạch Analyze | done, review WARN (AP269-R1) |
| AP270 | Notebook phân biệt cache đổi encoder một phía và đồng bộ hai phía | done, review PASS (AP270-R1) |
| AP275 | Notebook biên correctness khi log hai cấu hình thiếu quan sát | done, review PASS (AP275-R1) |
| AP276 | Notebook minh họa tương quan Tutor không đồng nghĩa điểm chấm bằng nhau | blocked, chưa có phân xử độc lập (worker WARN) |
| AP278 | Notebook phản ví dụ cache giữ nguyên số nhưng đổi nghĩa đề | blocked, chưa có phân xử độc lập (worker WARN) |
| AP282 | Notebook phân biệt phát hiện lỗi, truyền feedback và sửa được lời giải | blocked, chưa có phân xử độc lập (worker WARN) |
| AP283 | Notebook lợi ích biên của ngân sách retry Verify | blocked, chưa có phân xử độc lập (worker WARN) |
| AP284 | Notebook kiểm khóa chính sách cache trên val synthetic trước replay | blocked, chưa có phân xử độc lập (worker WARN) |
<!-- AUTOPILOT-STATUS:END -->
