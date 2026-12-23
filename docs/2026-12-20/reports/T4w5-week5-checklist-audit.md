# T4w5 — Kiểm toán checklist tuần 5 (20/12/2026)

Phạm vi đối chiếu: từng ô checkbox trong `docs/templates/weeks/week05.md` (22 ô). Phân loại A cần artifact/số liệu thực đáp ứng chính ô đó; B là code/test/offline prep hoặc bằng chứng chỉ một phần; C không thấy bằng chứng. Không chạy training/API và không sửa checklist.

| Tuần | Ô | Nhóm | Bằng chứng/đường dẫn | Còn thiếu |
|---|---|---|---|---|
| 5 | Analyze prompt và JSON output | B | `src/chains/prompts/analyze.txt`; offline prep report 140117; tests mock | Chưa xác minh output inference thật |
| 5 | Solve prompt, kết thúc “Đáp án:” | B | `src/chains/prompts/solve.txt`; chain offline | Chưa có response thật |
| 5 | Verify prompt, JSON và vòng sửa | B | `src/chains/prompts/verify.txt`; `src/chains/chain.py`; test offline | Chưa đo verify sai/hỏng JSON trên val |
| 5 | Tutor hint/full | B | `src/chains/prompts/tutor.txt`; C3 trong chain; mock tests | Chưa sinh/chấm Tutor thật |
| 5 | chain.py gọi client, cộng usage/latency, trace | B | `src/chains/chain.py`; `StepTrace`; offline tests | Chưa có trace inference thật |
| 5 | Chạy C0–C2 trên 20 câu khó | B | `scripts/run_chains.py`, `tests/test_run_chains.py`; report 160719: 338/338 targeted tests | Chưa chạy 20 câu val; không có trace thực |
| 5 | Thử C2-mix Flash/Pro | B | C2-mix trong `src/chains/chain.py`; report 140117 | Chưa benchmark live/đo chi phí |
| 5 | Runner chính thức trên tập khó val 2–3 | B | `scripts/run_chains.py`; report 160719 nói chưa chạy live trên val | Chưa có run/resume trên tập val |
| 5 | Bảng accuracy/cost/latency/verify cho C0,C1,C2,C2-mix | B | Schema/logic runner và test offline | Chưa có metric CSV từ val |
| 5 | Phân tích nhãn 3 và rescue | B | Logic/metric trong runner offline | Chưa có kết quả nhãn 3 thật |
| 5 | Sinh C3 trên 20 câu ở hai chế độ | B | C3 full/hint trong code và tests | Chưa chạy trên 20 câu thật |
| 5 | Rubric 1–5 cho Tutor | B | Không thấy bảng chấm; report 140117 xác nhận chưa đánh giá rubric | Thiếu đánh giá 20 câu |
| 5 | Tự chấm + Gemini judge và tương quan | C | Không tìm thấy artifact đánh giá | Thiếu điểm hai bên và tương quan |
| 5 | SemanticCache lưu embedding/answer/tier, cosine threshold | B | `src/cache.py`, `tests/test_cache.py`; report 140117 | Có benchmark vector, chưa có cache eval trên paraphrase thật |
| 5 | Paraphrase 100 câu và câu đổi số; hit đúng/sai theo θ | B | Test synthetic/mock trong `tests/test_cache.py`; report 140117 | Chưa có cặp paraphrase thật/threshold report |
| 5 | Latency cache hit/miss | A | Report 140117: 1.000 vector `bge-m3`, 100 truy vấn CPU 1 luồng; p50=0,094 ms, p95=0,127 ms | Chưa thấy số đo miss riêng; số liệu là lookup vector benchmark |
| 5 | Đồ thị accuracy vs cost C0–C3 và histogram vòng verify | B | Có code chain/plot/test offline, không thấy artifact đồ thị chain thực | Thiếu dữ liệu val và đồ thị thực |
| 5 | Quyết định cấu hình chain đưa vào proxy | C | Không tìm thấy quyết định/artifact được xác minh | Chưa có kết quả benchmark để quyết định |
| 5 | Ghi phương pháp vào `docs/templates/notes/methods.md` | C | Không có bằng chứng được tìm thấy trong phạm vi dò | Chưa có ghi chú methods xác minh |
| 5 | Cập nhật `docs/templates/progress.md` | B | Checklist header và report 140117/160719 ghi trạng thái offline prep | Chưa xác minh cập nhật cho kết quả benchmark tuần 5 |
| 5 | Bàn giao `src/chains/` + prompts có trace | B | `src/chains/`, prompt files, tests; report 140117 | Code/trace offline; chưa có trace live |
| 5 | Bảng C0–C2(-mix) trên tập khó | B | Runner và test có khung xuất kết quả | Thiếu acc/cost/latency thực |
| 5 | Tutor 20 câu rubric + LLM-judge | C | Không thấy artifact chấm; report 140117 ghi chưa đánh giá | Thiếu rubric/LLM judge/tương quan |
| 5 | Cache + phân tích θ bảng hit đúng/sai | B | `src/cache.py`, test; report 140117 benchmark lookup | Chưa có bảng hit đúng/sai trên cặp paraphrase thật |

## Tổng theo tuần

| Tuần | A | B | C | Tổng |
|---|---:|---:|---:|---:|
| 5 | 1 | 18 | 3 | 22 |

Ghi chú: các dòng B thể hiện code, test hoặc benchmark phụ trợ, không chứng minh hiệu quả chain trên val. Report 140117 nêu 0 gọi API cloud/0 đụng val-test; report 160719 xác nhận C0–C3 live val và Tutor/paraphrase thật chưa làm. Không có `report/results/` tại đường dẫn repo được dò. Checklist chưa được tick.
