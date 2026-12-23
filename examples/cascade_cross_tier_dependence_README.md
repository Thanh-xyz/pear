# AP312 — phụ thuộc lỗi giữa các tầng (offline)

Chạy tại root: `.venv/bin/python -m examples.cascade_cross_tier_dependence_offline`.
Kiểm: `.venv/bin/python -m pytest tests/test_cascade_cross_tier_dependence_offline.py -q`.

Ví dụ gọi **run_self_consistency_cascade thật**, generator giả, không client/API.
Fixture khai báo trước replay, ID chuỗi q00–q07, gold độc lập `42`, hash SHA-256
của JSON canonical gồm cả tape không dispatch. Hai chế độ dùng cùng local/Pro,
cùng k=3, min_votes=2, temperature=0.7 và metadata theo tầng. Chỉ hoán vị nguyên
Flash tape giữa ID, không đổi thứ tự phiếu trong tape hay thuật toán/threshold.
Việc dùng chung gold là kiểm soát chủ đích giúp phép hoán vị bảo toàn correctness.

## Bảng đếm tham chiếu

| Đại lượng | complementary | overlapping |
|---|---:|---:|
| Local consensus / toàn tập | 4/8 | 4/8 |
| Local consensus đúng / toàn tập | 2/8 | 2/8 |
| Flash consensus / toàn tập tiềm năng | 6/8 | 6/8 |
| Flash consensus đúng / toàn tập tiềm năng | 4/8 | 4/8 |
| Flash consensus đúng / thực chuyển lên Flash | 4/4 | 0/4 |
| Pro đúng / thực chuyển lên Pro | unknown (0 quan sát) | 2/2 |
| Cascade cuối đúng | 6/8 | 4/8 |
| Call local / Flash / Pro thực dispatch | 24/12/0 | 24/12/6 |
| Tổng latency cộng dồn giả lập (giây) | 48 | 72 |
| Tổng cost giả lập (USD) | .144 | .744 |

q00,q01 local đúng; q02,q03 local đồng thuận sai; q04–q07 local bất đồng.
Ở complementary, bốn tape Flash đúng rơi vào q04–q07. Ở overlapping chúng
rơi vào q00–q03 nên không bao giờ dispatch. q04,q05 Flash đồng thuận sai,
q06,q07 Flash bất đồng, Pro cứu đúng. Vì vậy accuracy toàn tập không quyết định
accuracy có điều kiện trên tập thực chuyển tầng. Consensus không phải correctness.

Marginal gồm correctness từng vị trí phiếu và histogram hình dạng phiếu được
giữ ở **toàn bộ tape tiềm năng** mỗi tầng, không phải trên tập đã chọn sau routing.
Số consensus Flash thực quan sát khác nhau (4 và 2) là kết quả cần đo, không phải
vi phạm điều kiện khóa marginal. Không tính tape không dispatch vào ledger hoặc
chi phí. Ledger được đối chiếu từng call với trace; test có bảng đếm độc lập,
chặn socket/default client, spy runtime và kiểm input bất biến/hash.

Khác AP202/AP287: đây là **phụ thuộc lỗi giữa local và Flash theo ID**, không
thay tương quan giữa các phiếu trong cùng tầng. Khác AP172/AP310: không bỏ local.
Latency là tổng serial metadata giả lập (local=1, Flash=2, Pro=4 giây/call), không
đo wall-clock; cost là mô hình giả lập, không phải giá/billing đã xác minh.
Usage và giá thật: unknown. Không fitting, không chọn ngưỡng, không kết luận
định lượng về model/dữ liệu thật từ tám trường hợp được dựng.

Bổ sung bằng chứng offline cho checklist [week04:39,44](../docs/templates/weeks/week04.md)
(self-consistency local→Flash→Pro và latency/trade-off). **Chưa đóng phần chạy thật**
trên val/mẫu 200, không tick checklist thay coordinator; cần review độc lập.
