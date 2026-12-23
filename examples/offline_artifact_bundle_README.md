# Offline artifact bundle integrity (AP197 / week 8)

Chỉ kiểm gói artifact đã có; không chạy notebook, tạo gói nộp bài, tải URL,
render HTML hay gọi model/API. Không thay đổi notebook hoặc README chính.

```bash
.venv/bin/python scripts/check_offline_artifact_bundle.py \
  --bundle-root /path/to/artifact-run \
  --manifest /path/to/artifact-run/manifest.json
```

Notebook 69 dùng `artifact_manifest.json`; notebook 72 và 74 dùng `manifest.json`.
Phải chỉ định đúng file, không tự tìm manifest hoặc đoán schema. Manifest phải nằm
trong root; đường dẫn CLI tương đối tính từ cwd. API Python:

```python
from scripts.check_offline_artifact_bundle import validate_bundle
result = validate_bundle('/path/to/artifact-run', '/path/to/artifact-run/manifest.json')
```

Schema duy nhất: JSON object `{"table.csv": "<64 hexadecimal SHA-256 characters>"}`.
Không chấp nhận duplicate key; tên dùng `/`, tương đối root. Chặn absolute path
(kể cả Windows), traversal, thành phần rỗng, symlink ở mọi cấp (kể cả symlink nội
bộ), file không thường. Linux/POSIX descriptor-relative `O_NOFOLLOW` chống việc
đổi symlink giữa kiểm tên và mở file; không theo symlink khi liệt kê ngoài manifest.

Không mở tên `.env*`, đường dẫn có secret/credential/api_key/apikey, các thư mục
auth phổ biến (`.secrets`, `.ssh`, `.aws`, `.config`, `.codex`, `.opencode`, v.v.),
hoặc đuôi khóa `.pem/.key/.p12/.pfx`. Áp dụng cả root và manifest; chính sách
tên bảo thủ này không thể phát hiện bí mật đặt trong file tên tùy ý. Chỉ dùng
trên thư mục artifact riêng, không dùng root chứa credential. File ngoài manifest
chỉ liệt kê tên, không đọc nội dung; thư mục secret không được duyệt sâu.

Output JSON gồm status, entries, counts và unverified. `checked` là số file thực
sự hash, bao gồm `mismatch`; `missing`, `mismatch`, `invalid` đếm riêng. Mỗi entry
giữ trạng thái riêng dù gặp nhiều loại lỗi. Status ưu tiên INVALID_MANIFEST,
INVALID_BUNDLE, MISSING, MISMATCH rồi OK. Exit 0 = OK, 1 = lỗi bundle,
2 = manifest/CLI không hợp lệ. `unverified` không được tính là đã kiểm;
manifest tự nó không nằm trong inventory ngoài manifest. Manifest rỗng có thể
OK nhưng checked=0, không chứng minh đã kiểm bất kỳ artifact nào.

Hash **chỉ chứng minh nhất quán với manifest được cung cấp**, không chứng minh
metric đúng, nguồn tin cậy, chữ ký/xác thực hoặc kết quả held-out. Không kiểm
ngữ nghĩa PNG/CSV/notebook. Đây không phải snapshot nguyên tử: không sửa bundle
trong lúc kiểm; thao tác đọc có thể cập nhật filesystem atime nhưng không ghi
nội dung hay mtime. Validator không bảo đảm giới hạn tài nguyên cho bundle thù
địch rất lớn. Đóng phần tooling integrity offline phục vụ repo/báo cáo tuần 8,
**không tick nghiệm thu Run All, đánh giá held-out hoặc nộp bài**.
