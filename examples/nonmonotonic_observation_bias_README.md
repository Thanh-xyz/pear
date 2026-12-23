# AP214 — đối chứng thiếu outcome do short-circuit (chỉ synthetic)

Chạy từ repo root:

```sh
.venv/bin/python -m examples.nonmonotonic_observation_bias_offline
.venv/bin/python -m pytest tests/test_nonmonotonic_observation_bias_offline.py -q
```

Không đọc ledger, held-out, key hoặc gọi API. Bảng oracle được khóa trước:
`syn-001..008` lần lượt có correctness Local/Flash/Pro là
`TTT, TTF, TFT, TFF, FTT, FTF, FFT, FFF`. Cùng tám ID được dùng
cho ba mặt nạ; không thay tập bài để tạo chênh lệch.

| Quan sát | Local/Flash: case/mẫu số | Local/Pro | Flash/Pro |
|---|---:|---:|---:|
| Đầy đủ | 2/8 = 25% | 2/8 = 25% | 2/8 = 25% |
| Cascade | 0/4 = 0% | 0/2 = 0% | 0/2 = 0% |
| Không quan sát Pro | 2/8 = 25% | 0/0 = null | 0/0 = null |

Đếm tay: Local/Flash có case 003,004; Local/Pro 002,004;
Flash/Pro 002,006. Đây là sáu **case theo cặp**, bốn ID khác nhau.
Cascade dừng khi tầng rẻ đúng: Flash chỉ thấy ở 005–008; Pro chỉ thấy
ở 007–008. Không còn weak=true ở các cặp đủ quan sát, nên không có case.
Đây là idealized correctness-dependent stopping để cô lập cơ chế; không
khẳng định router thật biết correctness. Mặt nạ no_pro kiểm riêng mẫu số 0,
không mô tả quy tắc cascade hoàn chỉnh.

Complete-case rate không đại diện toàn bộ tập khi missingness phụ thuộc
kết quả tầng rẻ. 0/2 không chứng minh tính đơn điệu, còn 0/0 là undefined,
không phải 0%. Không suy tỷ lệ model thật hoặc ngoại suy sang held-out.

`observe` bỏ outcome bị che thành null và ghi `skipped_cascade` **trước**
khi gọi cả `analyze_non_monotonicity` và `build_review_packet` thật.
Oracle không được nối vào payload helper để điền missing. Packet giữ đủ
tám input/mẫu số theo cặp; chỉ export case weak=true, strong=false đã thấy.
Nhãn routing 3 và predicted_tier không phải chứng cứ correctness.

Đối chứng không định danh: giữ mặt nạ cascade cố định và đổi tất cả mười
ô che thành true. Packet và toàn bộ kết quả quan sát không đổi, nhưng tỷ lệ
Local/Pro trên oracle đầy đủ đổi từ 25% thành 0%. Oracle thay thế chỉ minh
họa hai khả năng tương thích, không phải imputation hay ước lượng. Test còn
lật riêng từng ô che, kiểm input không mutate, JSON strict và hash fixture.
SHA-256 canonical của `{oracle, masks}` (qua `payload_hash`) được pin trong
test và xuất trong JSON; hash kiểm integrity, không chứng thực nguồn thật.
Fixture hash: `2c84b5880a5c848e39a68ccad56e99aa08f3b8817a9c099d611a289d96e4406d`.

Chỉ đề nghị đóng tiểu tiêu chí phương pháp offline week07:20. Checklist
phân tích thực nghiệm và review thật vẫn mở; cần coordinator/reviewer duyệt.
