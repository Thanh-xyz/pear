# AP230 — chẩn đoán Solve đứng yên/chu kỳ (offline)

Chạy từ repo root:

```bash
.venv/bin/python -m examples.chain_stagnation_offline
.venv/bin/python -m eval.chain_stagnation path/to/public-records.jsonl
.venv/bin/python -m pytest tests/test_chain_stagnation.py
```

Helper nhận public records, tái sử dụng validator và chẩn đoán cấu trúc hiện hành;
không sửa schema, evaluator cũ, chain hoặc runner. Identity gồm split/ID/config/mode.
Duplicate identity bị từ chối, không merge. Không so sánh giữa các record, kể cả
cùng ID ở mode/config/split khác. Input được giữ nguyên và output có thứ tự ổn định.

Lịch synthetic khóa trước (không phải thực nghiệm val): A→A có 1 lặp liên tiếp;
A→B→A có 1 quay lại; A→B→C không có finding; None→rỗng không đủ quan sát.
Mỗi lần xuất hiện lại chỉ tạo **một finding**, liên kết lần gần nhất cùng text:
A→A→A có 2 finding nhưng chỉ 1 record có finding. Hai loại finding loại trừ nhau.
“Liên tiếp” tính theo slot Solve, không phải hai call liền nhau vì có Verify ở giữa.
Nếu có slot Solve thiếu/rỗng/lỗi giữa hai text giống nhau, báo quay lại chứ không
báo lặp liên tiếp; coverage vẫn thiếu. Không suy text bị thiếu là một lời giải.

So khớp nguyên văn UTF-8: không strip khi so sánh (strip chỉ để loại text trắng),
không chuẩn hóa Unicode/khoảng trắng, không phát hiện paraphrase hay tương đương toán.
Output chỉ chứa SHA-256 văn bản, vị trí call zero-based, attempt và số liệu coverage;
không chứa Solve/Tutor/final text hay error body. Hash là fingerprint, không bảo đảm
ẩn danh đối với text ngắn dễ đoán. Hash bằng nhau **không chứng minh đúng/sai toán**;
text thay đổi cũng không chứng minh tiến triển. Verify không phải oracle correctness.

`rows` nhóm split/config/mode, tách `n_records`, `n_records_with_findings` và
`n_findings`; `n_consecutive_repeat`/`n_return_to_earlier` đếm occurrence, không đếm record.
`n_sufficient_observation`: cấu trúc hợp lệ và ít nhất 2 Solve có text không trắng,
không error, attempt nguyên dương. `n_complete_observation` còn yêu cầu tất cả
slot Solve quan sát được và total_calls khớp trace. Thiếu total_calls không cản
quan sát cục bộ nhưng không được tính coverage đầy đủ. Sequence lỗi cấu trúc
chỉ được giữ để báo coverage, không so sánh. C0/C1 không có retry Solve nên không
được tính đủ quan sát; một Solve duy nhất cũng không đủ. Không có finding không
đồng nghĩa không đứng yên nếu coverage thiếu. Record rỗng trả bảng rỗng.

Liên hệ checklist tuần 5 (`docs/templates/weeks/week05.md`, context brief dòng
28–31, 38, 44, 62): helper bổ sung bằng chứng đọc trace cho ô **retry Verify →
Solve kèm lỗi** và sửa prompt. Dùng cùng bảng số vòng Verify trung bình/histogram
của evaluator hiện hành, không thay các thống kê đó và không gán correctness từ
số vòng hay repetition. Không thay retry policy, budget hoặc tự dừng chain.
Thực nghiệm trên trace val thật, review toán và tác động prompt vẫn mở.
