# Diễn tập gói trình bày SYNTHETIC offline (AP325)

[Ví dụ tạo/đọc](portable_presentation_bundle_offline.py) và
[kiểm thử](../tests/test_portable_presentation_bundle_offline.py) chỉ tạo dữ liệu
tổng hợp: hai câu cộng tự viết, `synthetic: true`, usage/cost `null` (unknown).
Không chép repo, `.env`, ledger, nhãn hay dữ liệu thật. Không cần backend, model,
API hoặc mạng. Gói mới có đúng bốn file: `README.md`, `docs/guide.md`,
`data/examples.json`, `manifest.json`. Manifest ánh xạ ba đường dẫn tương đối
POSIX sang SHA-256; không tự hash manifest.

## Công cụ nằm ở đâu?

**Đây không phải ứng dụng tự chứa.** Reader, Python venv và các validator vẫn
thuộc môi trường repo; chúng không được mang vào gói. Reader dùng thư viện chuẩn
và root được truyền tường minh, không tìm dữ liệu theo cwd hay tự tìm repo.
Validator có sẵn chỉ kiểm đọc/hash, không chạy nội dung gói. Hash không chứng minh
tính xác thực nếu ai đó viết lại cả manifest. Reader không thay validator và chỉ
dành cho gói synthetic tin cậy do ví dụ tạo ra.

## Chạy kiểm thử tối thiểu

Từ repo đã cài dependencies:

```bash
.venv/bin/python -m pytest tests/test_portable_presentation_bundle_offline.py
```

Mọi bundle của kiểm thử chỉ sinh trong `pytest tmp_path`. Test copy sang đường
dẫn có dấu cách/tiếng Việt, đổi cwd sang nơi không liên quan; gọi validator hiện
có bằng root/manifest tuyệt đối trước/sau copy, kiểm hash, nội dung, liên kết.
Hai bản sao độc lập lần lượt bị sửa và thiếu file: phải trả `MISMATCH` (checked
3/3, mismatch 1) và `MISSING` (checked 2/3, missing 1). Không coi file thiếu là
đã được hash. Test CLI còn chạy reader bằng đường dẫn script tuyệt đối và Python
isolated mode từ cwd ngoài repo.

## Giao diện thủ công

Ví dụ dưới dùng đường dẫn repo tuyệt đối do người chạy đặt, không chép repo vào
bundle. Chọn thư mục gói **chưa tồn tại**; `create` từ chối ghi đè. Đây là hướng
dẫn, không phải khẳng định đã chạy nghiệm thu thủ công:

```bash
REPO=/absolute/path/to/Nlp-project
BUNDLE='/tmp/opencode/gói trình bày synthetic'
"$REPO/.venv/bin/python" "$REPO/examples/portable_presentation_bundle_offline.py" create --bundle-root "$BUNDLE"
cd /tmp/opencode
"$REPO/.venv/bin/python" "$REPO/scripts/check_offline_artifact_bundle.py" --bundle-root "$BUNDLE" --manifest "$BUNDLE/manifest.json"
"$REPO/.venv/bin/python" "$REPO/examples/portable_presentation_bundle_offline.py" read --bundle-root "$BUNDLE"
```

Liên kết trong README/guide của bundle đều tương đối và được kiểm lại sau copy
bằng [link checker hiện có](../scripts/check_document_links.py), không thêm checker.

## Phạm vi tuần 08

Đóng góp phần chuẩn bị phương án offline (week08:28), tài liệu tái tạo/chạy
(week08:32) và diễn tập mang artifact sang nơi mới (week08:36).
**Không** thay nghiệm thu clone sạch, chạy toàn bộ README/proxy-demo, quay video
hoặc tập thuyết trình. Không thay định nghĩa routing/ba tầng hay kết luận model.
