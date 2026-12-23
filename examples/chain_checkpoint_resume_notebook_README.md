# Offline checkpoint / resume (AP692)

Mở [`chain_checkpoint_resume_offline.ipynb`](../notebooks/chain_checkpoint_resume_offline.ipynb)
với kernel Python của `.venv`, rồi Restart Kernel → Run All. Chạy từ repo hoặc `notebooks/`.
Chỉ cần dependencies notebook hiện có, không key, không `.env`, không mạng.

- Runner/chain thật, inject client_factory và grader xác định; chặn default client và socket.
- Hai rows tổng hợp `val`, `not_reviewed`; C0/C1; temp riêng `/tmp/opencode/AP692-*`, dọn cuối run.
- Sau flush record đầu: resume không gọi lại cặp đã lưu (4 calls/4 cặp).
- Trước write record thứ hai: response đã có nhưng record chưa ghi; resume gọi lại (5 calls/4 cặp).
- Resume tiếp không thêm calls hoặc đổi bytes. Drift identity/options bị từ chối, giữ nguyên checkpoint.
- Bốn bảng: 32 hàng checkpoint, 9 calls ledger, 4 guard refusals, 8 snapshot hashes.
  JSON MIME output giữ bytes snapshot tổng hợp để regression đối chiếu bảng HTML thực.
- Không có exactly-once generation, không bảo đảm fsync/power loss, không benchmark chất lượng/model.
  Không sửa/xóa checkpoint để vượt guard; thay đổi cấu hình phải dùng đường dẫn output mới.

Kiểm từ repo:

```bash
.venv/bin/python -m pytest tests/test_chain_checkpoint_resume_notebook.py tests/test_chain_checkpoint_fault_injection.py -q
git diff --check
```

Regression khởi tạo kernel sạch bằng interpreter đang chạy pytest; không import fixture tests.
Notebook không thay AP220 và không đóng bằng chứng live/test-once của week05.
