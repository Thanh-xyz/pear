# AP311 — Selection bias notebook (offline)

Mở `notebooks/error_review_selection_bias_offline.ipynb`, chọn kernel của `.venv`,
Restart & Run All từ repo root hoặc `notebooks/`. Output đã lưu, seed 42 và
SHA-256 fixture/helper trong bảng provenance. Không cần mạng, key hay dữ liệu thật.
Logic population/packet/completion import từ example AP222 và eval hiện có;
không thay audit, sampler, gold hoặc review status thật.

## Đọc kết quả

- Population rate: mẫu số valid prediction/label pairs (bao gồm label3);
  unknown có mẫu số all input. Giữ label3 và unknown thành hàng riêng.
- Population error mix: mẫu số tất cả under+over trong population.
- Selected-packet mix: mẫu số actual selected, không phải requested.
- Mọi tỷ lệ có numerator/denominator/denominator_scope. By-source chỉ là
  selected cases trong route/source; không mô tả nguồn không lấy mẫu.
- Error mix 90/10 → 10/90, packet vẫn 30/20 = 60/40.
  Prevalence synthetic 800/1000 → 50/1000 vẫn cho packet 30/20.
  Không dùng phân bố selected làm tỷ lệ lỗi toàn tập.
- Shortage 7/3: thiếu 23/17, mẫu số selected 10 thay vì 50.
- Filter ROUTE_FILTER/SOURCE_FILTER chỉ tạo detached view, không xác nhận review.
  Comment không phải bằng chứng đã review. Tất cả selected vẫn not_reviewed.

## Chuẩn bị đọc tay tuần 7 dòng 18–19

Đối soát snapshot/version/hash, scope, available/requested/selected/shortfall và
pending trước khi đọc 30 under-route/20 over-route thật. Giữ reference bất biến;
reviewer ghi trạng thái và bằng chứng từng ID theo quy trình hiện hành, xác thực
bằng summarize_review_completion. Thiếu ca thì báo shortfall, không đánh dấu đủ.
Under-route có rủi ro thiếu năng lực; over-route có rủi ro chi phí/độ trễ; notebook
không đo thiệt hại thực và không chứng nhận gold hoặc toán đúng.

## Kiểm tra

`.venv/bin/python -m pytest tests/test_error_review_selection_bias_notebook.py`
kiểm kernel sạch, output lưu, parity helper, denominator, figure bars, network
blocked trong thực thi code cells, nonmutation và filter không tăng completion.
Kernel Jupyter dùng loopback để vận chuyển; test network-blocked riêng chạy trực
tiếp code cells, không chặn transport nội bộ của kernel.
