# AP305 — notebook quan sát crossover Tutor offline

Notebook: [`../notebooks/tutor_rating_position_bias_offline.ipynb`](../notebooks/tutor_rating_position_bias_offline.ipynb).
Import trực tiếp harness [AP296](tutor_rating_position_bias_offline.py), không chép
quy tắc audit, sửa mapping, packet, rubric hoặc gold. Gate AP296 DONE/PASS và
review AP296-R2 DONE/PASS được kiểm trước khi tạo notebook; R1 cũ BLOCKED đã được sửa.

## Chạy và kiểm

Từ gốc repo (không mạng/model API, không cần credential):

```sh
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/tutor_rating_position_bias_offline.ipynb
.venv/bin/python -m pytest tests/test_tutor_rating_position_bias_notebook.py tests/test_tutor_rating_position_bias_offline.py
git diff --check
```

Run All từ kernel sạch lưu bảng, một figure hai panel, seed 296, packet/mapping/
schedule/policy/result hashes. Test thực thi lại kernel sạch từ `notebooks/`,
đồng thời chạy toàn bộ code cells với kết nối mạng bị chặn. Harness cũng tự
chặn socket khi sinh fixture. Không sửa file fixture, không xuất packet ra đĩa
trong notebook. Test so kết quả với harness và đổi thứ tự returns, kiểm từ chối
mapping/payload hash bị sửa, kiểm bảng mù và dữ liệu thật của đường biểu đồ.

## Quyền xem, mẫu số và hướng delta

Notebook là tài liệu **riêng của coordinator**: bảng lịch A/B chỉ có opaque
review_id và phiếu trắng; mapping dùng ở phần đối soát riêng sau chấm, không
đưa vào bảng mù. Không phân phối notebook/output reconciliation cho reviewer.
Phiếu trắng/mẫu chọn mặc định `not_reviewed`, chỉ returns synthetic có
`reviewer_kind=fixture`. Không nhận là human review hoặc gọi judge.

8 identity = 2 câu synthetic × 2 config × 2 mode; mỗi arm có 32 paired
criterion cells (4 tiêu chí/identity), không phải 32 quan sát độc lập.
Content score 2/3 không đổi giữa hai lịch. Arm content_invariant có delta 0;
early_bonus cộng 1 tại nửa đầu mỗi lịch nên late−early = −1 ở mọi cell.
B−A = −1 ở early-A, +1 ở late-A, trung bình 0 vì triệt tiêu; không được dùng
số 0 này để kết luận không có hiệu ứng vị trí. Bảng giữ identity và hash đầy đủ
cho đối soát, không ghép theo chỉ số dòng returns. Filter `select_pairs` chỉ
lọc bản sao dữ liệu cache theo arm/mode/criterion, không sinh lại phiếu chấm.

Phần này hoàn thiện **kiểm soát quy trình chấm offline** của
[`week05.md:50–51`](../docs/templates/weeks/week05.md), không đóng đánh giá Tutor
thật/20 câu hoặc yêu cầu tương quan human–Gemini. Đáp ứng Run All của week08
trong phạm vi notebook. Không đo bias của người/LLM thật, không tách được
fatigue khỏi period/recall/carryover. Usage/cost và human–judge agreement giữ
null/unknown. Hash phát hiện thay đổi so với reference tin cậy, không xác thực
tác giả. Working tree có thay đổi sẵn được bảo toàn; không cập nhật templates.
