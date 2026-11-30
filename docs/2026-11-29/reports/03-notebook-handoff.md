# Bàn giao audit pandas và notebook — 29/11/2026

## 1. Mục tiêu, phạm vi và trạng thái

**Triển khai đợt 1: hoàn thành. Chất lượng dữ liệu theo quy tắc tự động: BLOCKED.** Đã có notebook trực quan và CLI dùng chung logic; chưa tải lại nguồn, sửa/loại/quarantine dữ liệu, dịch MATH hoặc gọi model.

- Notebook: `notebooks/00_data_quality.ipynb`, lưu sẵn output, có thể Restart Kernel → Run All.
- Logic audit: `scripts/audit_dataset.py`; test: `tests/test_audit_dataset.py`.
- Môi trường notebook: `requirements-notebook.txt`; đã cài trong `.venv`.
- Báo cáo tự động: [audit_pandas_2026-11-29.md](02-pandas-audit.md).
- Tài liệu được cập nhật: `README.md`, `AGENTS.md`, `docs/2026-11-29/plans/next-steps.md`, `docs/2026-11-29/progress.md`, `docs/2026-11-29/plans/data-pipeline.md`; `.gitignore` loại cache notebook.

## 2. Kết quả trên dữ liệu hiện tại

| Chỉ số | Kết quả |
|---|---:|
| JSON object đọc được / dòng JSON hỏng | 2.096 / 0 |
| ViMathQA / ViGSM8K / VNHSGE / MATH | 900 / 1.000 / 196 / 0 |
| Nhóm ứng viên trùng / dòng dư | 11 / 11 |
| Nhóm xuyên split / nhóm gold khác nhau | 5 / 1 |
| ERROR findings / WARN findings | 14 / 37 |
| Dòng có findings / dòng có ERROR | 38 / 11 |
| Sửa / loại / quarantine đã áp dụng | 0 / 0 / 0 |
| Số câu sạch được chứng nhận | Chưa xác minh |

Một dòng có thể có nhiều findings. **38 dòng bị gắn cờ không có nghĩa 38 gold sai.** Ví dụ 14 WARN về định dạng số cần xác nhận locale, không phải kết luận giá trị sai. Hai ERROR về số lượng/nhãn lựa chọn cùng chỉ vào một dòng có nhãn D lặp.

Dữ liệu vẫn thiếu MATH, provenance cần xác minh và response/nhãn routing. Đủ đầu vào để phát triển pipeline, chọn pilot sau QA; chưa sẵn sàng chốt benchmark hoặc train router từ các nhãn chưa có.

## 3. Quy tắc và khả năng truy vết

- Schema/kiểu dữ liệu, dòng JSON lỗi, ID trùng, split/type/gold hợp lệ, lựa chọn rỗng/nhãn lặp/gold không có trong lựa chọn.
- MCQ chấp nhận 2–4 lựa chọn; hỗ trợ `A.`, `A .`, khoảng trắng Unicode và nhãn không dấu chấm trước lựa chọn số. Không coi phép gán biến `A = 1` là nhãn lựa chọn.
- Khóa trùng dùng `nfc-case-sensitive-intro-whitespace-v1`. Chuyển từ NFKC/casefold dùng trong khám phá ban đầu sang NFC có bảo toàn hoa/thường và số mũ Unicode; kết quả 11/5/1 nhóm hiện tại không đổi.
- Mọi finding có ID, nguồn, split, dòng vật lý, severity, code và detail. Mẫu tự chọn mới có trạng thái `not_reviewed`, không mượn kết luận rà soát cũ.
- Không tự phán đúng/sai toán học, không tìm hết paraphrase/hoán vị lựa chọn, không tự sửa hoặc loại dữ liệu.

**SHA-256 input trước/sau:** `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.

**SHA-256 script:** `b3b67d2d070f484fcafe3d94fc3328d8346e8a69f37a90668886aa2866d6f08f`. Artifact ghi cả phiên bản Python/pandas, thời điểm UTC, seed, danh sách nguồn kỳ vọng và tham số CLI. Git HEAD vẫn là commit nền; code mới đang ở local chưa commit.

Artifact chi tiết ở `data/processed/audits/reproducible/` và `data/processed/audits/notebook/`: `summary.json`, `findings.jsonl`, `duplicate_groups.jsonl`, `review_sample.jsonl`, `report.md`; notebook còn có hai PNG biểu đồ. Các file này nằm ngoài Git.

## 4. Kiểm tra đã thực hiện

- `python -m pip install -r requirements-notebook.txt`: thành công trong `.venv`.
- `.venv/bin/python -m pytest -q -p no:cacheprovider`: **92 passed** (51 cũ + 41 audit).
- Các test audit bao phủ lỗi JSON và dòng vật lý, kiểu dữ liệu, lựa chọn 2–4/đa dòng/khoảng trắng, giữ số/toán tử/chữ hoa/số mũ khi dò trùng, leakage/gold xung đột, giữ chính xác gold dạng chuỗi, mẫu tái lập và bảo vệ input kể cả symlink/hardlink.
- Chạy notebook bằng `nbclient` từ kernel sạch: **22 cell, 11 cell code, không cell lỗi**, có **2 output hình**; đã xem PNG để kiểm tra nhãn, trục, giá trị, legend và clipping.
- CLI và notebook khớp hash, số dòng, phân bố nguồn/split, mọi finding count, nhóm trùng/leakage/gold và hash script.
- Chạy dataset thật phát hiện parser quá chặt gây 4 false-positive `invalid_mcq_gold`; đã thêm test hồi quy cho các định dạng lựa chọn, sửa parser và chạy lại. Kết quả cuối có **0** finding `invalid_mcq_gold`.
- Hash dataset giữ nguyên. `git diff --check` và kiểm link/tài liệu được dùng ở bước bàn giao.

## 5. Cách dùng và mã thoát

Mở notebook, chọn kernel `.venv/bin/python`, Run All. Đổi tham số `SOURCE_FILTER`, `SEVERITY_FILTER`, `CODE_FILTER`, `GROUP_ID` để xem từng trường hợp.

```bash
.venv/bin/python -m scripts.audit_dataset \
  --output-dir data/processed/audits/reproducible \
  --report docs/2026-11-29/reports/02-pandas-audit.md
```

Mã thoát **2** nghĩa là dữ liệu BLOCKED và báo cáo đã xuất; **1** là lỗi chạy; **0** là không có ERROR chặn (vẫn có thể WARN và chưa chứng minh gold đúng). Mẫu được chọn để review không tự trở thành mẫu đã review.

## 6. Vướng mắc, bước tiếp theo và Git

Tiếp theo là đợt 2: tải snapshot đã pin revision, xác minh schema/license và ghi provenance; sau đó lập bảng quyết định sửa/loại cho các mẫu có bằng chứng, xử lý nhóm trùng và chia lại split. Chưa đánh dấu các đợt đó hoàn thành.

Nhánh local: `docs/data-pipeline-plan`. Tiếp tục giữ thay đổi ở local; **chưa commit, push hay merge GitHub** theo yêu cầu. Dataset nguồn không thay đổi.
