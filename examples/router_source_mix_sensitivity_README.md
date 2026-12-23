# Source-mix sensitivity — AP195 / week07

Chạy offline từ repo root:

```bash
.venv/bin/python -m examples.router_source_mix_sensitivity_offline
.venv/bin/python -m pytest tests/test_router_source_mix_sensitivity_offline.py -q
```

Đây là **descriptive sensitivity** trên fixture synthetic, không phải ước lượng
phân phối triển khai, kết quả test thật hay cải thiện mô hình. Không sampling,
fit classifier, hoán vị feature, gọi API, sửa dữ liệu/gold/split/threshold.

## Thiết kế khóa trước

46 câu synthetic, 92 dòng quan sát của hai router cố định; 0 câu review tay.
Mỗi router có 3 nguồn với số cặp routing hợp lệ lần lượt 10/20/10; mỗi nguồn
thêm một unknown label và một unknown prediction. ID/gold là chuỗi; `label`
là mã routing số theo hợp đồng API chứ không phải gold đáp án.
Hai router dùng chung từng câu, nhãn và correctness Boolean theo tier; prediction
khác giữa router nhưng tuyệt đối không đổi giữa các cơ cấu.

Ba scenario khóa trước: equal=1:1:1, A-heavy=8:1:1, B-heavy=1:8:1.
Không chọn trọng số để tối ưu trên dữ liệu thật. Không có randomness/seed.

Counts và phân loại lỗi được lấy bằng lời gọi thật
`eval.route_error_impact.summarize_route_error_impact`, không chép lại classifier.
`pooled` giữ counts gốc, rates, unknown và correctness coverage; `by_source`
giữ đầy đủ các counts/rates/coverage tương ứng. Unknown label/prediction đếm
riêng và có thể chồng lấp; `unknown_excluded` là số dòng bị loại (union), không
phải tổng hai findings unknown. Label 3 hợp lệ nhưng tách riêng, không under-route.
Counts là dòng quan sát, không phải số mẫu đã review hay suy luận chất lượng.

## Mẫu số và phép chuẩn hóa

Với nguồn s, n_s là `n_valid` (bao gồm label 3), u_s và o_s là counts lỗi.
Pooled under-rate = Σu_s/Σn_s; standardized under-rate = Σw_s(u_s/n_s),
với w_s đã chuẩn hóa tổng 1. Over-rate tính tương tự và luôn báo tách biệt.
Trọng số mô tả cơ cấu **cặp routing hợp lệ**, không cơ cấu tổng request khi có
unknown. Unknown counts/rates gốc được giữ, không biến missing thành sai.

Coverage correctness theo route = known route outcomes / route count;
standardized coverage = Σw_s(known_route_s/n_s) / Σw_s(route_s/n_s).
Đây không phải trung bình đơn giản các coverage và không phải accuracy mô hình.
Route count bằng 0 cho coverage null; unknown correctness không bị gán False.
Không diễn giải under-route đúng thành bằng chứng nhân quả hoặc tự động kết
luận non-monotonic; bảng API vẫn giữ các count quan sát/so sánh đã biết.

Trọng số hữu hạn, không âm, tổng dương. Nguồn trọng số dương thiếu hoặc n_s=0
cho `status=not_computable`, danh sách nguồn thiếu và mọi standardized metric
null; **không** âm thầm loại nguồn rồi chuẩn hóa lại. Nguồn không ghi trọng số
có trọng số 0, vẫn xuất trong bảng gốc. Nguồn trọng số 0 không gây chặn.

## Kết quả fixture kỳ vọng

| Under-route | Pooled counts gốc | Equal | A-heavy | B-heavy |
|---|---:|---:|---:|---:|
| router_A | 18/40 = 45% | 36.67% | 18% | 60% |
| router_B | 13/40 = 32.5% | 36.67% | 53% | 25% |

Theo nguồn, A có under-rate 10%/70%/30%, B có 60%/20%/30%.
Thứ hạng đảo khi thay cơ cấu dù mọi kết quả từng câu giữ nguyên: đây là rủi ro
kết luận từ aggregate do cơ cấu nguồn, không phải router tiến bộ hay suy giảm.
Over-rate theo nguồn của cả hai là 10%/5%/10%; cũng xuất riêng trong JSON.

Phạm vi hoàn tất: công cụ minh họa phân tích tỷ lệ lỗi theo nguồn và sensitivity.
**Chưa đóng review tay, chất lượng dữ liệu thật, benchmark/test thật hay đánh giá
phân phối triển khai.** Coordinator còn cần review độc lập trước nghiệm thu.
