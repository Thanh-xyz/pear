# AP622 — output regression AP489

Chạy offline từ repo bằng `.venv/bin/python -m pytest tests/test_feature_row_alignment_output_regression.py -q`.
Đặt `AP622_ARTIFACT_DIR` để lưu notebook thực thi riêng và presentation JSON; không ghi notebook nguồn.

Test xóa output rồi chạy kernel sạch, chặn socket/DNS và import backend mạng/model.
HTML thực display được parse bằng HTMLParser, giữ nguyên ID chuỗi, pandas index,
mapping insertion order, từng điều kiện và hai loại witness riêng biệt.
Oracle tự dựng embedding, đếm tám feature thủ công biến thiên (14 feature hằng bằng
không), chuẩn hóa theo sáu train và tính centroid/probability độc lập; không dùng
report/helper/evaluator để lấy expected. Cả 24 so sánh đều kiểm bốn probe riêng.
Negative control đảo embedding theo vị trí: bốn ID sai feature nhưng không ID nào
đổi prediction trong mỗi variant. Không được đồng nhất hai loại witness.

Artists được chụp trước `show`: ticks, legend, đơn vị, giới hạn trục, tolerance
1e-12 (rtol=0), đường và sáu cột. Mutation trên HTML ID/mapping/condition/witness
và artists tolerance/count/unit phải bị từ chối dù namespace không đổi.

Giới hạn hiển thị AP489 hiện có: metadata HTML làm tròn atol thành `0.0` và rút gọn
fixture hash. Test không suy tolerance từ ô metadata mất chính xác; kiểm đường
tolerance và legend trực tiếp. Không sửa notebook/helper theo brief.
Đây chỉ là kiểm chứng synthetic offline hỗ trợ week07:25/:51, không phải AUC/APGR
held-out, nghiệm thu chất lượng embedding hoặc hoàn thành ablation dữ liệu thật.
