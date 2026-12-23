# Độ ổn định lấy mẫu review — hoàn toàn offline

Chạy từ repo: `.venv/bin/python -m examples.error_sampling_stability_offline --out <thư-mục-mới>`.
Ví dụ chỉ tạo dữ liệu synthetic, gọi `sample_error_cases` và
`sample_error_cases_by_source` hiện có; không API, không dữ liệu thật, không thay
schema hay packet thật. Thư mục output phải chưa tồn tại để tránh ghi đè.

## Thiết kế khóa trước

- Năm seed **7, 19, 42, 101, 2026** khai báo cố định trong code trước thí nghiệm.
  Chạy và báo tất cả; không chọn seed có coverage đẹp nhất.
- Cùng ngân sách **30 under-route / 20 over-route** cho cả hai sampler, liên hệ
  trực tiếp hai ô xem tay 30/20 ở `docs/templates/weeks/week07.md:18-19`.
  Đây chỉ đóng phần chuẩn bị/kiểm chứng phương pháp, **không hoàn tất xem tay 50 câu**.
- Fixture có 432 dòng: 245 under-route, 184 over-route và 3 dòng không đủ điều kiện
  (exact, label 3, prediction thiếu). Nguồn major chiếm 420 dòng; rare, nguồn
  metadata khuyết, chuỗi literal `<missing>` và under_only có ít dòng.
  Nhóm no_errors không có lỗi đủ điều kiện. Metadata khuyết không bị gộp với literal.
- Mẫu số nguồn đủ điều kiện: **5 under-route, 4 over-route**, không phải toàn bộ
  6 bucket nguồn. Theo loại lỗi, chỉ nguồn có ít nhất một dòng đủ điều kiện mới
  vào mẫu số; under_only không vào mẫu số over-route.

## Bảng pandas và quy ước

`compare_sampling()` trả bốn DataFrame; CLI xuất JSON records (giá trị thiếu là null):

1. `summary`: requested/available/selected/shortfall theo sampler, seed, loại lỗi;
   eligible_sources, covered_sources, missing_groups, source_coverage và
   missing_group_rate. Coverage = số nguồn được chọn / số nguồn đủ điều kiện;
   missing_group_rate = số nguồn đủ điều kiện bị bỏ sót / cùng mẫu số.
   Không có nguồn đủ điều kiện thì cả hai tỷ lệ **null**, không giả 100%.
2. `by_source`: available/selected, eligible, group_omitted cho mọi bucket nguồn,
   kể cả nhóm không đủ điều kiện. `source_missing` tách metadata khuyết với literal.
   Đây là bảng đối soát coverage, không phải quota mới cho sampler thông thường.
3. `selections`: ID được chọn theo sampler/seed/route, mọi dòng **not_reviewed**.
4. `overlap`: mọi cặp seed không thứ tự trong từng sampler/loại lỗi (40 cặp).
   Jaccard = intersection ID / union ID. Union rỗng → **null**; một tập rỗng và
   một tập không rỗng → 0. Không trộn hai loại lỗi hoặc hai sampler trong một cặp.

Mẫu phân tầng tăng cơ hội thấy nguồn nhỏ nhưng thay phân bố nguồn tự nhiên;
sampler phân tầng dùng capped round-robin theo thứ tự xuất hiện nguồn, nên ngân
sách nhỏ hơn số nguồn không bảo đảm coverage đầy đủ. Cả hai mẫu 30/20 đều rất nhỏ
so với tập synthetic. Coverage không phải tính đại diện phân bố, chất lượng review,
độ chính xác router hay ước lượng tỷ lệ lỗi toàn test; overlap cao cũng không phải
review tốt (nguồn chỉ có một dòng sẽ luôn lặp ID). Không chấm tay hay kết luận toán.
Các seed không phải các tập độc lập để suy diễn khoảng tin cậy quần thể.

Kiểm: `.venv/bin/python -m pytest tests/test_error_sampling_stability_offline.py`.
