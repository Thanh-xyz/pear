# AP698 — walkthrough prompt thực AP323 (OFFLINE)

Mở [notebook](../notebooks/verify_feedback_handoff_offline.ipynb). Từ root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/verify_feedback_handoff_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_verify_feedback_handoff_notebook.py tests/test_verify_feedback_handoff_offline.py -q
```

[Helper trình bày](../notebooks/verify_feedback_handoff_view.py) chỉ gọi
`examples.verify_feedback_handoff_offline.run_example`; không sao chép renderer,
chain hoặc oracle AP323. Không đổi runtime, gold hay prompt production.

## Đọc output

- 4 cặp cấu hình × 2 invocation A/B × 7 calls = 56 calls. Mỗi cặp dùng chung
  RecordingFactory, reset script giữa invocation; không dùng chung factory giữa cặp.
- Bảng invocation đối soát 7 calls mỗi invocation. Ledger 56 dòng có pair,
  invocation, step, attempt, tier, số thứ tự call trên transport và SHA-256 prompt.
- A1/A2/B1/B2 đếm nguyên chuỗi feedback trong từng prompt. Solve 1 chưa có lỗi;
  Solve 2 chỉ lỗi 1; Solve 3 chỉ lỗi 2. Marker invocation kia bằng 0/56 prompts.
- Prompt mở bằng details/pre được escape cả label và body; JSON/ngoặc/tiếng Việt
  không bị diễn giải lại. `literal_question_slot_count` chứng minh `{question}`
  bên trong feedback còn nguyên.
- Regression đọc cả bảng HTML hiển thị và MIME JSON của output đã lưu **và** output
  Run All kernel sạch; đối chiếu từng dòng/hash/count với ledger AP323 chạy độc lập,
  đồng thời unescape 56 prompt để so nguyên văn, không chỉ tin assertion helper.
- Fixture hash in trong notebook; seed không áp dụng vì script cố định.
  Mẫu tự chọn `not_reviewed`; usage/cost unknown/null.

## Giới hạn

Scripted Verify từ chối hai lần rồi chấp nhận, kể cả đáp án cuối sai 2+3.
Chỉ chứng minh bàn giao nội dung và cô lập invocation, **không** chứng minh Verify
phát hiện lỗi hay model sửa toán thành công. Không tái tạo ablation AP282/AP646,
không API/live call. Chỉ truy nguyên OFFLINE week05:30; thực nghiệm week05:38 vẫn mở.

Xem [hợp đồng AP323](verify_feedback_handoff_README.md).
