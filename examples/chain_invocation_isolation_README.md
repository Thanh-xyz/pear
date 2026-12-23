# AP119 — cô lập invocation của chain (offline)

Chạy bằng `.venv/bin/python -m pytest tests/test_chain_invocation_isolation.py tests/test_chains.py`.

Bổ sung phần kiểm vòng đời **offline** của thiết kế `docs/templates/weeks/week05.md:28–31`:
Analyze JSON cấp kế hoạch riêng cho Solve; Verify chuyển feedback của **câu hiện tại**
về Solve; Tutor chỉ nhận lời giải đã được Verify chấp nhận của invocation hiện tại.
Không kiểm lại toàn bộ schema AP038, ma trận lỗi AP057 hoặc phân tích quỹ đạo AP109.

Test gọi public `run_chain`, dùng cùng fake client trong A→B và một fake mới cho B
độc lập; fake ghi tier/prompt theo invocation. Marker riêng cho đề, kế hoạch, lời giải,
feedback và lỗi chứng minh không mang dữ liệu A sang B. Đồng thời kiểm feedback B
được đưa vào lần Solve thứ hai và Tutor dùng lời giải thứ hai, không dùng lời giải cũ.

Ma trận: 10 đường A→B × 4 profile telemetry = **40 test**:

- Verify retry rồi thành công → câu mới;
- Analyze lỗi → câu mới;
- Verify lỗi (kể cả payload có verdict true) → câu mới;
- hết hai vòng Verify → câu mới;
- hint → full;
- C3-mix → C2, C0, C1 (ba đường riêng);
- Solve lỗi → câu mới;
- Tutor lỗi → câu mới.

Các lần chạy cũng thay solve/aux tier và ngân sách retry (1→2). Profile B gồm
known, toàn null, toàn 0 và mixed (token/cost unknown độc lập với latency 0).
Số call, vòng Verify, attempt, token, cost và latency được kiểm trực tiếp chỉ trên B;
không coi response lỗi là verdict false hay nhãn routing. Snapshot A phải giữ nguyên
sau B; toàn bộ result/trace và prompt B phải bằng fresh B. Result hiện không có
timestamp/UUID nên không cần bỏ trường không xác định; nếu bổ sung sau này chỉ nên
chuẩn hóa trường clock/ID đó, không bỏ trường quyết định hay telemetry.

Không dùng API, key, dữ liệu thật, driver cascade hoặc resume. Default client và
socket bị chặn trong fixture. Không sửa production hay các test hiện hữu.
Không đánh giá chất lượng toán/hint, không tuyên bố tăng accuracy, không thay đổi
hợp đồng resume AP018/AP023 ở dòng 43 và không chứng nhận toàn bộ tuần 5 hoàn tất.
