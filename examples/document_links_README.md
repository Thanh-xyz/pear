# Kiểm liên kết tài liệu offline

```bash
.venv/bin/python scripts/check_document_links.py --repo-root . \
  --document README.md --document report/draft.md --document report/slides_outline.md
.venv/bin/python -m pytest tests/test_document_links.py -q
```

Không truyền `--document`: mặc định đúng ba tài liệu trên. Tham số lặp là allowlist
nguồn được đọc, không quét đệ quy và không truy cập URL ngoài. Muốn kiểm anchor ở
tài liệu đích khác, phải thêm chính tài liệu đó vào allowlist. File đích không có
fragment chỉ kiểm tồn tại; thư mục không được xem như một file tài liệu.

API `check_document_links(repo_root, documents)` không ghi file, trả JSON-compatible
`status`, `counts`, `findings` (path/dòng/target/reason/kind). CLI in cùng JSON,
exit 0 PASS, 1 FAIL (lỗi đích/anchor/bảo mật), 2 WARN (cú pháp/phạm vi chưa hỗ trợ).
Không có link là PASS với checked=0, không phải bằng chứng có coverage liên kết.

## Quy tắc slug và phạm vi

Hỗ trợ heading ATX và Setext ngoài fenced code. Slug viết thường Unicode, giữ
chữ/số/dấu kết hợp, `_`, `-`; bỏ dấu câu và markup; thay từng khoảng trắng bằng
`-`. Tiếng Việt giữ dấu, không chuyển ASCII và không chuẩn hóa NFC/NFD. Heading
lặp nhận `-1`, `-2`… với kiểm trùng cả slug đã có. Fragment URL được percent-decode
một lần, phân biệt hoa thường. Đây là subset công bố, không cam kết tương đương
mọi renderer GitHub/CommonMark (HTML/custom ID/markup phức tạp).

Hỗ trợ inline link đơn dòng, đích đơn giản hoặc `<đích có khoảng trắng>`, title
ngoặc kép tùy chọn, relative file và `#cùng-trang`. Bỏ qua ảnh Markdown, fenced code
backtick/tilde, inline code và URL có scheme/netloc (kể cả mailto). Không fetch mạng,
không subprocess, không đọc nội dung file đích ngoài allowlist; chặn đường tuyệt đối,
vượt repo, symlink ra ngoài, thành phần ẩn và thư mục secrets/credentials/auth.
Allowlist phải do người vận hành chọn từ tài liệu công khai; đây không phải sandbox
chống thay đổi filesystem đồng thời hoặc bộ nhận diện mọi tên secret tùy ý.

Reference/shortcut link, đích ngoặc lồng, HTML, query, code thụt dòng và comment
được ghi findings unsupported theo dòng khi nhận diện; không diễn giải chúng như
cú pháp đã kiểm thành công. Không phải parser Markdown hoàn chỉnh: multiline,
escape phức tạp, HTML block, reference image và markup lồng chưa được hỗ trợ đầy đủ.
WARN không phải PASS toàn tài liệu. Không kiểm nội dung nguồn trích dẫn, số liệu,
ảnh, clone/run thử, hoặc nghiệm thu báo cáo cuối. Checker này bổ sung, không thay
checker số liệu/ảnh/readiness hiện có. Không sửa tài liệu để che findings.
