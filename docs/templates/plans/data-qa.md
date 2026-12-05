# Kế hoạch QA dữ liệu trước model

- Task: DATA-02/03, tuần1; coordinator tự thực hiện, không delegate.
- Run hiện hành: `114217-630176-data-qa-expansion`; ngày 2026-11-30, Asia/Ho_Chi_Minh.
- Đầu vào: version `110020-728050-math-translation-continuation`,2.996 câu, dataset hash `e51e308072b417183100725df85b0c4fac2cd142f2a4b62ee7d5ca55236a6983`.
- Tiếp nối [bàn giao dịch900](../../2026-11-30/reports/110020-728050-math-translation-continuation.md).
- Phạm vi:120 mẫu mới (30 mỗi nguồn,10 mỗi split), loại ID đã có trong sample cũ/decision, một mẫu mỗi nhóm. Source gold VN được giải trước khi đối chiếu gold; MATH chỉ rà dịch, không giả đã kiểm gold. Thêm2 ID quarantine46/46cm ngoài mẫu ngẫu nhiên.

| Bước | Artifact/điều kiện | Trạng thái |
|---|---|---|
|1|Pin input/hash, baseline, sample mặc định not_reviewed|DONE|
|2|Review120 ID với evidence/verdict/hash; tách ngẫu nhiên với2 ID nghi lỗi|DONE|
|3|Correction/gate,build/verify version riêng; rà8 ID thay thế và sửa2 explanation trongv2|DONE|
|4|Notebook05 Run All/visualQA,331 test,hash/link/Git và bàn giao PASS|DONE|

Không gọi API/Ollama, không tạo nhãn routing hoặc suy chất lượng toàn bộ từ mẫu. Source snapshot/legacy/version cũ giữ nguyên. Review bởi cùng trợ lý không là reviewer độc lập/human. [Artifact hiện hành](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/checkpoint.json).

## Phạm vi bổ sung từ kết quả thực

Scan thấy16 dòng có nội dung lựa chọn gold lặp nguyên văn dưới nhãn khác,1 đang chọn. Bổ sung gate quarantine bằng so khớp NFC/khoảng trắng và kiểm lại sau correction; không suy tương đương số/đơn vị. Thêm regression cho không làm mất phân biệt dấu/biến/đơn vị và release chỉ sau sửa lựa chọn.

## Kết quả đợt hữu hạn

120 review (90 source-gold VN,30 translation-only MATH),8 replacement và2 targeted đã có evidence. QA120:100 accept/4 note/14 fix/2 quarantine,21 findings/19ID;replacement6 accept/2 fix. Registry135,version `114217-630176-data-qa-expansion-v2` verifyPASS,Notebook05 clean RunAll0 lỗi/visualQA PASS. Không đồng nghĩa DATA-02/03 toàn project DONE; bước data tiếp ở [next-steps](../next-steps.md). [Report thực thi](../../2026-11-30/reports/114217-630176-data-qa-expansion.md).

**Đóng đợt:**331 test pass/2,09 giây;143/148 baseline file không đổi,5 file đúng phạm vi;registry prefix37/127 giữ nguyên;hai version payload/hash nguyên vẹn;link local/git diff --check PASS. Đã hiệu chỉnh assertion đếm content-changed10→8 vì2 sửa replacement thuộc ID mới;không sửa data để qua kiểm. Chi tiết trong report/handoff-checks. DATA-02/03 project vẫn PARTIAL.
