# AP235 — chẩn đoán chuẩn hóa offline

Chạy từ root: `.venv/bin/python -m examples.self_consistency_normalization_offline`.
Không đọc key, không tạo client, không gọi mạng; chỉ gọi `majority_consensus` công khai.
Mỗi nhóm có k=3, ngưỡng 2; probe đơn phiếu dùng `min_votes=1` để quan sát
chuẩn hóa qua cùng API, không import helper riêng hoặc sao chép parser.

Fixture khai báo trước `vote_id`, `raw_response`, `oracle_equivalence_class`.
Oracle chỉ có phạm vi trong từng scenario, là quy ước synthetic, không suy từ
production và không chứng nhận tính đúng toán học. Hash SHA-256 khóa toàn bộ
fixture, bao gồm cả nhãn oracle, thứ tự, k và ngưỡng.

JSON xuất từng phiếu, từng cụm, thành viên và kích thước, consensus thực tế,
các cặp false merge (khác oracle nhưng cùng cụm) và false split (cùng oracle
nhưng khác cụm). Đếm **cặp**, không đếm mẫu hoặc số lỗi toán học. Probe null
không tạo cụm và mọi cặp chứa null được liệt kê riêng trong `excluded_pairs`,
không tính false merge/split. Văn bản malformed không nhất thiết thành null:
production có fallback về raw text; công cụ báo đúng quan sát thay vì gán nhãn
lỗi model. Các nhóm khác dấu, đơn vị, phần trăm, biểu diễn phân số và nhóm
không majority làm rõ ranh giới quy ước, không đưa ra giải pháp sửa parser.
False merge chỉ được báo khi có bằng chứng thực tế; số 0 cũng là kết quả hợp lệ.

Đây không phải kiểm correctness, benchmark model, hay chứng nhận chất lượng
cascade. Không chạy cascade nên không diễn giải fallback cuối tầng là consensus;
latency/cost chưa đo giữ null. Không sửa acceptance rule 2/3 hoặc ba tầng.
Khác AP186: AP186 kiểm thứ tự hòa phiếu; ở đây kiểm lớp tương đương của văn bản
trước/sau chuẩn hóa, k=3/ngưỡng 2 không có hai cụm đồng thời đạt ngưỡng.

Test: `.venv/bin/python -m pytest tests/test_self_consistency_normalization_offline.py`.
