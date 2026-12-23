# T3 — AP024: kiểm toán chỉ đọc readiness tuần 8

Phạm vi: đối chiếu `docs/templates/weeks/week08.md` với tệp nhìn thấy trong repo và `git status --short --branch` tại 20/12/2026. Đây là kiểm kê hiện trạng, không xác nhận chất lượng hay khả năng tái lập.

## Checklist có bằng chứng trong repo

- **README hoàn chỉnh (chưa xác nhận hoàn chỉnh):** có `README.md` và `report/slides_outline.md`; sự tồn tại không chứng minh đủ nội dung theo checklist.
- **Slide:** có bản phác thảo `report/slides_outline.md` (checklist nộp bài vẫn `[ ] Slide`), chưa thấy tệp `.pptx`/PDF ở cấp repo được dò.
- **Báo cáo:** có bản nháp `report/draft.md`; chưa thấy PDF.
- **Pin requirements:** checklist đánh `[x]`; `requirements.txt` hiện có nhưng audit pin không được chạy lại trong lượt này.

## Checklist còn thiếu/chưa có bằng chứng

- `docs/templates/weeks/week08.md`: dự phòng demo video, xoá code thừa và Restart & Run All, kiểm tra key qua lịch sử Git, clone sạch chạy theo README, sửa theo góp ý tuần 7, abstract có số liệu, xuất/kiểm PDF, tập nói hai lần, chuẩn bị trả lời phản biện, nộp bài — đều còn `[ ]` trong checklist.
- `docs/templates/weeks/week08.md` mục Checklist nộp bài: **Báo cáo PDF**, **Slide**, **Video demo**, **Link repo (đã kiểm tra chạy lại được)**, **File kết quả (`report/results/`)** đều `[ ]`. Có outline/nháp không chứng minh các mục phát hành hoặc tái lập này đã hoàn tất.
- Không thấy tệp PDF, `.pptx`, `.mp4` hoặc `.webm` trong dò tìm giới hạn tới cấp repo/tối đa 2 cấp; `report/results/` không có tệp được liệt kê (thư mục có thể không tồn tại).

## Git và tệp đáng chú ý

`git status --short --branch` báo nhánh `feat/week8-offline-prep-and-chunks-67...origin/feat/week8-offline-prep-and-chunks-67`; có nhiều tệp modified và untracked. Các mục liên quan tuần 8 gồm `README.md`, `report/draft.md`, `report/slides_outline.md`, `requirements.txt`, `notebooks/48_continuous_full_labels.ipynb`, `notebooks/kaggle_train_phobert_template.ipynb`, cùng `plans/`, `scripts/`, `src/`, `tests/`, `.opencode/`, `Dockerfile`, `.dockerignore`; nhiều thay đổi khác cũng có ở `docs/templates/` và docs. Danh sách đầy đủ giữ nguyên trong kết quả lệnh status của phiên; report này không nhận quyền sở hữu hay đánh giá các thay đổi đó.

## Notebook có code cell thiếu output

Kiểm tra JSON notebook, cell code có `outputs` rỗng: `notebooks/12_data_registry_v2_release.ipynb` cell 2; `notebooks/48_continuous_full_labels.ipynb` cells 2–6; `notebooks/kaggle_encode_bge_m3.ipynb` cells 2–7, 9–10; `notebooks/kaggle_train_phobert_template.ipynb` cells 2–9. Output rỗng không tự chứng minh lỗi nếu cell không tạo output; chưa chạy Restart & Run All nên không xác nhận trạng thái thực thi.

## Chưa kiểm

Chưa kiểm nội dung đầy đủ/chất lượng README, draft, slide outline; chưa chạy notebook, test hay clone sạch; chưa kiểm Git history hoặc secret; chưa xác minh kết quả trong artifact bên ngoài phạm vi dò tìm. Không kết luận về chất lượng, bảo mật hay khả năng tái lập.
