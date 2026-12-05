# DATA-05 — rà gold nguồn MATH theo batch

- Tuần 01; coordinator tự thực hiện, không delegate. Run `134215-339462-math-gold-review`; seed `2026113005`.
- Input `114217-630176-data-qa-expansion-v2`: 2.996 câu, MATH900; dataset SHA `c283933abcbd0a058974554302156cdd06f24a92de9831a151ec94b01cd865dd`.
- Phạm vi hữu hạn: 28 ID mới, mỗi cặp level2–5 × 7 topic một ID; yêu cầu phủ train/val/test theo vòng lặp định trước. Không lấy mẫu theo gold hoặc độ dễ, không suy tỷ lệ lỗi toàn900.
- Giải trên đề EN/VI đã che gold/explanation/raw trước khi đối chiếu; lưu lời giải và hash đóng băng. Review cùng trợ lý, không độc lập/human.
- Registry chỉ append quyết định có ID/revision/content hash/evidence; chưa rõ giữ unresolved/quarantine, không đoán gold. Không inference/API/Ollama/nhãn routing.

|Bước|Tiêu chí|Trạng thái|
|---|---|---|
|1|Pin hash/baseline và chọn mẫu not_reviewed có seed/level/topic/split|DONE|
|2|Lưu lời giải blind trước khi mở gold; so sánh và ghi evidence/verdict|DONE|
|3|Append quyết định, build version riêng và verify|DONE|
|4|Notebook06 clean Run All, biểu đồ/kiểm chứng/test/hash/link/Git/report/templates|DONE|

DATA-05 toàn pool vẫn PARTIAL nếu chỉ hoàn thành batch28; 900 gold trước phiên đều not_reviewed.

## Kết quả hữu hạn

Batch28 DONE:28 gold khớp,25accept/3note,0 sửa gold/content;3NOTE/3ID tách riêng. Registry163;version `134215-339462-math-gold-review` verifyPASS;347test/Notebook06 cleanRunAll8,059giây/visualQA/hash/link/Git PASS. DATA-05 toàn pool **PARTIAL28/900**,còn872 vàreview độc lập còn thiếu. [Report](../../2026-11-30/reports/134215-339462-math-gold-review.md) · [Handoff](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json). Phần việc tiếp ởnext-steps;không chuyển model.
