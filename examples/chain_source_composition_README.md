# C0–C2: paired outcomes và composition nguồn (AP237)

Chạy hoàn toàn offline:

```bash
.venv/bin/python -m examples.chain_source_composition_offline
.venv/bin/python -m pytest tests/test_chain_source_composition_offline.py
```

Fixture synthetic cố định có 28 log, 22 identity trong manifest nguồn, cùng
`val/full`. Identity là `(split, verbatim ID, tutor_mode/mode)`, không ép kiểu ID.
Hai cấu hình có 14 log mỗi phía, 6 identity chung: 4 cặp graded, 1 error và
1 unknown correctness. Mỗi phía có 8 ID riêng. Error không biến thành sai,
unknown không thành nhãn routing; không thay định nghĩa ba tầng.

`compare_chain_logs` được tái dùng cho toàn scope, scope identity chung và từng
nguồn. Không viết lại partition graded/error/unknown. Scope chung vẫn giữ error
và unknown để không che mất mẫu số; accuracy delta chỉ dùng 4 cặp hợp lệ.

| Nguồn | Manifest | C0 log | C2 log | Matched | Graded | Error | Unknown | Delta C2−C0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 11 | 11 | 3 | 3 | 2 | 0 | 1 | +1 |
| hard | 11 | 3 | 11 | 3 | 2 | 1 | 0 | −0,5 |

Output giữ cả match coverage theo mẫu số log từng phía, observed coverage theo
manifest và graded-pair coverage theo log từng phía. Overall paired delta là
`(2−1)/4 = +0,25`. Trọng số mục tiêu **khai báo trước trong fixture**, easy=0,75,
hard=0,25, cho standardized paired delta `0,75×1 + 0,25×(−0,5) = +0,625`.
Đây là estimand khác pooled paired delta, không phải ước lượng tỷ trọng nguồn
từ kết quả. Khi một nguồn không còn graded pair (kể cả thiếu toàn bộ một hoặc
cả hai phía), weighted delta là null, không bỏ nguồn rồi chuẩn hóa lại.

Đối chứng `naive_warning` cố ý dùng hai scope marginal khác nhau: C0=10/12,
C2=3/12, hiệu −7/12, ngược dấu paired delta. Các ID C0-only tập trung ở easy,
C2-only ở hard; độ phủ/tỷ trọng nguồn giải thích vì sao không được so hai số
accuracy biên như thể chúng là cùng tập bài. Phép tính ngây thơ có nhãn cảnh báo,
**không phải metric chính thức**, không được dùng để chọn cấu hình.

Manifest bắt buộc bao phủ mọi identity log và không có source xung đột; metadata
source trong log, nếu có, phải khớp manifest. Manifest có thể giữ identity chưa
có log để thể hiện coverage thiếu; weights phải phủ đúng nguồn, dương hữu hạn
và tổng bằng 1. Ví dụ chỉ chấp nhận một split/mode, không trộn scope.
Input không bị sửa và đảo thứ tự không đổi kết quả. Test chặn socket/DNS,
đếm mẫu số độc lập và kiểm cả nguồn thiếu toàn bộ ở một/hai phía.

Không có CI (confidence interval), không chứng minh chain tốt hơn trên dữ liệu
thật, không chạy held-out hoặc API; cost/latency chưa biết giữ null, không coi
là miễn phí. Đây chỉ là kiểm offline hỗ trợ khả năng so sánh bảng tuần 5 dòng 44;
không đóng chạy chính thức dòng 43 hay đồ thị thực nghiệm dòng 62.
