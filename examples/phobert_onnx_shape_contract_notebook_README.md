# AP703 — ONNX shape contract offline

[Notebook](../notebooks/phobert_onnx_shape_contract_offline.ipynb) bổ sung bằng chứng offline
cho [week04 dòng 26](../docs/templates/weeks/week04.md#L26): inference CPU R4.
Không đóng ô đánh giá simulator dòng 27, không lặp preprocessing/padding/manifest.

Notebook import `PhoBERTRouter` từ production, đi qua loader ONNX thật với tokenizer/session
giả chỉ dùng NumPy, metadata ba input và dtype int32/int64. Không cần torch hoặc
onnxruntime thật; import framework thật và các kết nối socket thông thường bị chặn,
có probe xác minh guard. File ONNX tạm chỉ là placeholder, không được parse.

7 request, mỗi request 3 ID synthetic (không phải dữ liệu người dùng): rank sai,
metadata chiều âm, chiều token tĩnh sai, chiều batch tĩnh sai, batch cuối thiếu,
hai case chiều động None/symbol. Bảng lưu counts tokenize/run tương ứng
0/0, 0/0, 1/0, 1/0, 2/1, 2/2, 2/2. Counts tính trên cả request đến khi lỗi/trả kết quả.
Batch cuối lỗi không có tính nguyên tử: batch đầu (2 hàng) đã chạy trước lỗi;
request không trả score một phần. Metadata bị từ chối trước **tokenization**, không
phải trước khi tạo tokenizer/session.

Case hợp lệ kiểm feed (batch rows, token count) = (2,2), (1,2), kiểm giá trị tensor,
dtype và sigmoid; giải mã ID từ score để đối soát thứ tự syn-03, syn-01, syn-02.
Seed 703 và SHA-256 canonical JSON bao gồm inputs/cases/params lưu trong output.
Mọi mẫu giữ `not_reviewed`. Regression đọc cả JSON rich output và bảng HTML pandas
đã lưu, rồi replay cell code để đối chiếu hash/kết quả, không chỉ tìm chuỗi source.

Chạy từ repo root (nbconvert tạo kernel sạch và lưu output):

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/phobert_onnx_shape_contract_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_phobert_onnx_shape_contract_notebook.py tests/test_phobert_onnx_static_shape_contract.py -q
git diff --check
```

Chưa đo latency/model thật, chất lượng, ONNX graph export hay runtime interoperability:
unknown. Bằng chứng này chỉ xác minh hợp đồng shape ở Python boundary; không thay
thế test với checkpoint thật, không tuyên bố hiệu năng hoặc độ chính xác R4.
