# AP211 — Tutor agreement sensitivity (offline synthetic)

Phạm vi phương pháp cho [week05:50–51](../docs/templates/weeks/week05.md#L50-L51):
bốn trục Đúng / Rõ ràng / Sư phạm / Tiếng Việt và diễn giải tương quan giữa
hai phía chấm. Không phải kết quả tự chấm/LLM-judge thật hay human review.

Chạy từ repo root, không API, không key:

```sh
.venv/bin/python -m examples.tutor_agreement_sensitivity_offline
.venv/bin/python -m pytest tests/test_tutor_agreement_sensitivity_offline.py -q
```

Packet cố định: 4 ID chuỗi × hint/full = 8 items, rubric week05-v1, 32 cặp
item–trục dự kiến. Dùng builder/hash và `compute_packet_agreement` hiện có,
không tạo review pipeline mới và không sửa evaluator dùng chung. Mọi packet
item vẫn `not_reviewed`; rating gốc có `reviewer_kind=fixture` và tên synthetic.
Để thử hợp đồng wrapper bắt buộc human/judge, harness chỉ gán role trên bản sao
tạm thời: đây là assertion kiểm thử, tuyệt đối không chứng minh con người chấm.

## Arms khóa trước

| Arm | Reference → judge giả lập | Cặp thực / dự kiến | Diễn giải |
|---|---|---:|---|
| identical | 1,2,3,4 → chính nó, mỗi mode/trục | 32/32 | Pearson/Spearman 1, exact 1 |
| level_shift | 1,2,3,4 → 2,3,4,5 | 32/32 | Pearson/Spearman 1 nhưng exact 0, signed/absolute difference +1/1 |
| ceiling | Tất cả 5 → 5 | 32/32 | Exact 1 nhưng tương quan null vì không có phương sai |
| partial | Bỏ hint/004 và natural_vi của hint/003 phía judge | 27/32 | Wrapper không hỗ trợ rating thiếu; chỉ mô tả cặp quan sát được |

`descriptive_table` có tổng, từng mode, từng trục và mode × trục. Mẫu số luôn
hiện cả `n_pairs` và `n_expected_pairs`; overall cộng cặp item–trục, **không**
phải 32 đánh giá độc lập (chỉ 8 items). Partial: full 16/16, hint 11/16,
hint/natural_vi 2/4. Không điền điểm thiếu bằng 0, không loại im lặng để chạy
correlation. Shared wrapper yêu cầu đủ mọi hàng và bốn trục: output ghi lỗi,
agreement null. Đây là giới hạn đã giữ nguyên, không phải lỗi model.

Exact = tỷ lệ điểm bằng nhau trên cặp thực; signed difference = trung bình
**judge − reference**; absolute difference = trung bình |judge − reference|.
Không có cặp thì các đại lượng điểm là null. Test thêm single-pair: correlation
null/không xác định, không đổi null thành 0 và không suy ra không đồng thuận.
Tương quan chỉ mô tả liên hệ/thứ hạng, không đo cùng mức điểm; dồn trần làm mất
khả năng phân biệt ngay cả khi exact tuyệt đối. Không có khoảng tin cậy hay
suy luận thống kê dân số từ fixtures lặp này.

## Giới hạn và phần chưa đóng

Judge cùng họ model có thể thiên vị văn phong/lập luận quen thuộc; synthetic
không đo được hoặc loại bỏ bias đó. Không suy ra chất lượng Tutor thật từ
những điểm được thiết kế trước. 20 câu thật, điểm người độc lập và live judge
vẫn mở class B; cần hợp đồng và phê duyệt riêng, không nằm trong harness này.
