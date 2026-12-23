# AP148 — Tutor packet agreement offline

Mở `notebooks/67_tutor_packet_agreement_offline.ipynb` và Run All từ kernel sạch.
CLI tương đương (từ repo root):

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/67_tutor_packet_agreement_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_tutor_packet_agreement_notebook.py tests/test_tutor_review_packet.py tests/test_tutor_agreement_identity.py
```

Fixture xác định seed 148: 4 identities C3, gồm 3 full và 1 hint, chỉ 3 ID
khác nhau (`001` khác `1`). Không có inference, LLM-judge, human review hoặc
nghiệm thu 20 câu thật. Ratings có `reviewer_kind=fixture`; đi qua
`agreement_records` rồi `compute_judge_agreement`, không giả mạo kind human để
gọi wrapper. Packet vẫn `not_reviewed`, hash không chứng minh nguồn tác giả.

Mỗi lần chạy tạo thư mục timestamp riêng dưới
`data/processed/autopilot/20261222-sol2/artifacts/AP148/`, sử dụng run-id từ
`src.reporting.new_report_run` nhưng không ghi chỉ mục/report chung ngoài scope.
Có packet exclusive-create, ratings riêng, JSON/CSV agreement, checks và PNG.
Giữ packet tham chiếu tin cậy ngoài vùng reviewer sửa được khi dùng thực tế.

Bảng rubric lấy từ module; mẫu số `n_identities` là số item theo mode,
`n_pairs` theo criterion bằng số item, overall bằng số item nhân bốn tiêu chí.
Null thống kê không xác định giữ trong JSON (pandas hiện NaN), không fill 0.
QWK cho constant giống nhau giữ quy ước module là 1; không hiểu là tương quan
đã được xác lập. Empty, singleton và constant được minh họa riêng.
`filter_agreement(mode, criterion)` chỉ lọc bảng cached, trả copy.

Sáu ca từ chối: thay nội dung, hash rating, hash packet, packet thay thế đã
rehash so với reference, duplicate identity, ratings thiếu. Đảo thứ tự không
đổi kết quả. Kiểm thử so bảng thực trong notebook với API, không chép thống kê.
Ghi chú bias cùng họ model lấy từ module, không đo bias thật bằng fixture.
