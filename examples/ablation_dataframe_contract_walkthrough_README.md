# AP712 — Ma trận hợp đồng DataFrame (offline)

Mở [notebook](../notebooks/ablation_dataframe_contract_walkthrough_offline.ipynb).
Logic trình bày nằm ở [view](../notebooks/ablation_dataframe_contract_walkthrough_view.py);
quyết định chấp nhận/từ chối đến trực tiếp từ ba API trong `eval/ablation.py`.

65 ca synthetic: 31 cột trùng (kể cả cột không dùng, `family`, `origin`),
25 kiểu container sai (None/list/dict/ndarray/Series) và 9 đối chứng hợp lệ
(mặc định, tên tùy biến/legacy thiếu id/question, DataFrame subclass).
Hai API ghép cặp kiểm cả train/eval; LOSO chỉ có một đối số DataFrame.
Seed 42; không nhãn thật, không mạng, không model fit thật.

Ledger ghi factory/fit/evaluate, index và nhóm thực sự đi qua callback.
Đối chứng kiểm cả thành viên lẫn thứ tự dòng của toàn nhóm; callback cố ý
sửa bản copy để kiểm caller không đổi. Snapshot SHA-256 dùng pickle chỉ để
băm đối tượng trong bộ nhớ (không đọc/unpickle file); phụ thuộc phiên bản pandas/Python.
Không dùng hash này làm chuẩn trao đổi liên phiên bản.

Bảng đầy đủ 65 dòng, lỗi chuẩn hóa, hash trước/sau và ledger đều có trong
output HTML/JSON đã lưu. Mọi mẫu vẫn `not_reviewed`. Không có biểu đồ;
mẫu số là số ca, không phải số dòng dữ liệu hay số findings audit.
Đây là lớp **schema**, không phải leakage nội dung/ID: phần đó đã có AP701.
Chỉ đóng công cụ notebook hỗ trợ week07:24,25,28, không đóng ablation chính thức.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/ablation_dataframe_contract_walkthrough_offline.ipynb
.venv/bin/python -m pytest tests/test_ablation_dataframe_contract_walkthrough_notebook.py tests/test_ablation_duplicate_columns.py tests/test_ablation_frame_type_preflight.py -q
.venv/bin/python -m py_compile notebooks/ablation_dataframe_contract_walkthrough_view.py
git diff --check
```
