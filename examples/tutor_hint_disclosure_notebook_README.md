# AP404 — Giao diện triage literal offline

[Notebook](../notebooks/tutor_hint_disclosure_offline.ipynb) gọi trực tiếp
`eval.tutor_hint_disclosure.triage_tutor_hint_disclosure`, không chép thuật toán
dò chuỗi hoặc thay grammar. Xem [hợp đồng matching](tutor_hint_disclosure_README.md).

Chạy từ repo bằng kernel `.venv`:

```bash
.venv/bin/python -m pytest tests/test_tutor_hint_disclosure_notebook.py tests/test_tutor_hint_disclosure.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/tutor_hint_disclosure_offline.ipynb --inplace
```

Fixture v1 cố định có 7 item (ID/gold chuỗi): 6 hint, 1 full, 4 eligible,
2 unscannable (gold thiếu và LaTeX ngoài grammar), 2 item có candidates,
3 findings. Có tiếng Việt trước span, literal đã có trong đề, đáp án tương đương
`1/2` → `0.5` không khớp, và `Yes` → `yes` không khớp phân biệt hoa thường.
Không random sampling nên seed không áp dụng. Hash fixture, scanner, packet và
payload hiện trong output/artifact; hash không chứng minh tác giả.

Đổi `STATUS_FILTER`/`MODE_FILTER` rồi chạy cell filter để xem subset; None là
tất cả. Preview giới hạn 20 dòng. Coverage toàn packet không thay theo filter.
Mỗi finding được kiểm `response[start:end] == matched_text`, offset Python
Unicode code point nửa mở, không phải byte. Bảng giữ cả `present_in_question`
và `payload_hash`/`packet_hash`; đối chiếu bằng identity đầy đủ, không vị trí.

Mỗi Run All lưu output notebook và tạo artifact timestamp mới bằng
`src.reporting.new_report_run` dưới `data/processed/audits/`: manifest, triage,
coverage và span checks. Không ghi ngược packet, không tạo điểm rubric hay
ratings. Tất cả `review_status` giữ `not_reviewed`. Notebook chỉ dùng bảng,
không có figure cần QA ảnh. Tests chặn socket network và kiểm cả cell xuất.

Để áp dụng packet thật, dùng `load_tutor_review_packet` với bản cần rà và bản
gốc tin cậy độc lập; gọi triage với `reference=original`, giữ nguyên logic
production. Không áp dụng assertions số lượng của fixture vào dữ liệu thật;
không dump dataset hoặc phân phối notebook chứa gold như blind sheet.

**Candidate không phải verdict; findings không phải số câu lỗi.** Full là
out_of_scope; unknown/unsupported không phải scan sạch. Không khớp literal không
chứng minh không lộ đáp án (tương đương, lời giải, Unicode/whitespace khác...).
Excerpt có thể thiếu ngữ cảnh; người rà phải xem bằng chứng đầy đủ. Task chỉ
chuẩn bị giao diện sư phạm tuần 5; chưa chấm 20 câu thật, chưa tự chấm hoặc
LLM-judge, chưa đóng các ô rubric/agreement.
