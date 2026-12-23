# AP323 — hợp đồng handoff Verify → Solve (offline)

Chạy từ root repo, không cần key, không gọi API:

```bash
.venv/bin/python -m examples.verify_feedback_handoff_offline
.venv/bin/python -m pytest tests/test_verify_feedback_handoff_offline.py
```

Example gọi **run_chain thật** với `client_factory` giả ghi mọi prompt/tier thực
nhận trong `generate`. Fake chỉ trả chuỗi phản hồi cố định; không tự cài lại chain.
Mỗi invocation có Analyze, ba Solve, ba Verify: từ chối hai lần bằng hai marker
lỗi khác nhau, rồi chấp nhận. Mỗi cấu hình đôi dùng chung một factory cho câu A
rồi B. Bốn cặp C2/C2, C2/C2-mix, C2-mix/C2, C2-mix/C2-mix bao phủ cả chuyển
cấu hình lẫn giữ cấu hình: tổng 8 invocation, 56 prompt.

## Hợp đồng được kiểm

Theo code hiện hành `src/chains/chain.py`, biến `feedback` được **thay thế** sau
mỗi Verify từ chối, không tích lũy lịch sử: Solve 1 chưa có feedback, Solve 2 có
nguyên văn lỗi 1, Solve 3 chỉ có nguyên văn lỗi 2. Đây là mô tả implementation
hiện hành, không tự đặt chính sách mới về việc nên tích lũy lịch sử.

Oracle độc lập ghép các dòng slot của template, không gọi renderer của chain.
Đối chiếu toàn bộ prompt, không chỉ số lần gọi: đề, kế hoạch, feedback tiếng Việt
có JSON lồng ngoặc và `{question}` phải giữ nguyên; Verify chỉ nhận lời giải
tương ứng ngay trước nó. Kiểm tier của từng call/trace: C2 dùng solve tier;
C2-mix Analyze/Verify dùng aux tier, Solve vẫn dùng solve tier. Tag A/B và nội dung
kế hoạch/lời giải/feedback không được lẫn invocation; snapshot A không đổi sau B.
Các negative control làm hỏng bản sao ledger phải bị oracle từ chối: feedback cũ,
tích lũy, mất feedback, lẫn câu, sai tầng, lời giải cũ, render lại ngoặc nhọn.

## Giới hạn và ánh xạ week05:30

Kiểm phần **hợp đồng offline** của week05:30: Verify trả JSON `{hop_le, loi}`;
`hop_le=false` dẫn về Solve cùng mô tả lỗi mới nhất. Ledger cũng hỗ trợ đọc trace
theo yêu cầu week05:38. Không đóng ô thực nghiệm week05:30, không kiểm năng lực
Verify kiểm từng bước/thế ngược, không chứng minh mô hình sửa được lỗi.
Phản hồi chấp nhận là script, thậm chí lời giải cuối cố ý không đúng 2+3; không
báo accuracy, ablation hiệu quả feedback hoặc chất lượng mô hình. Usage/cost là
unknown/null, không phải chi phí thực bằng 0. Chỉ thêm example/regression,
không sửa runtime hoặc prompt hiện hành.
