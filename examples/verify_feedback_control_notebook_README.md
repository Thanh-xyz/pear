# AP282 — giao diện đối chứng Verify feedback offline

Mở [notebook](../notebooks/verify_feedback_control_offline.ipynb), Run All bằng
kernel của `.venv`. Notebook gọi một lần `run_example` của
[AP179](verify_feedback_ablation_offline.py), không đổi chain, lịch response hay scorer.
Socket connect/DNS và default client bị chặn trong phạm vi chạy helper.

12 lượt = 3 ID × 2 config × 2 arm; 52 call giả. Bảng phân biệt phát hiện lỗi,
chuyển feedback, đổi đáp án, Verify và correctness độc lập. `ignore_feedback`
là control không phản ứng dù vẫn nhận lỗi. Ca stubborn nhận lỗi nhưng không sửa;
Verify unknown giữ `None`, không chuyển thành false. Correctness synthetic của ca
unknown vẫn là false theo bảng GOLD riêng của helper, không suy từ Verify null.

Bảng ledger đối soát row/result/trace/call, usage/cost/latency; fixture/scoring hash
tách riêng. Biểu đồ ghi mẫu số 3/nhóm. Chọn ID/config/arm tại cell cuối để đọc prompt,
response, Verify JSON và attempt; `None` lấy mọi giá trị, không gọi lại chain.
Mẫu mặc định `not_reviewed`; seed không áp dụng vì duyệt hết fixture cố định.

Kiểm: `.venv/bin/python -m pytest tests/test_verify_feedback_control_notebook.py tests/test_verify_feedback_ablation_offline.py`.
Test chạy kernel sạch và kiểm HTML/PNG đã lưu, parity, null và filter không mutate.
Artifact bằng chứng nằm trong `data/processed/autopilot/20261222-sol2/artifacts/AP282/`.

**Giới hạn:** mọi response, token và latency đều synthetic; cost thật unknown/null.
Đây không phải loại feedback khỏi prompt hoặc bằng chứng hiệu quả nhân quả trên model thật.
Chỉ minh họa offline week05:30/:38; chưa làm 20 câu khó thật, held-out, benchmark
accuracy/cost/latency thật hoặc so ưu thế C2-mix. Không sửa templates hay gold.
