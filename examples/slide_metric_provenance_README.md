# Offline slide metric provenance (synthetic only)

Ví dụ chạy từ repo root; chỉ tạo CSV trong thư mục tạm, không ghi
`report/results`, không sửa outline, không network:

```bash
work=$(mktemp -d /tmp/opencode/slide-metrics.XXXXXX)
cp examples/slide_metric_provenance_offline.json "$work/manifest.json"
printf '%s\n' \
  'run_id,model,accuracy,latency_ms,cost,unit,evidence_kind' \
  'fixture-01,toy-accuracy,0.925,,,fraction,synthetic' \
  'fixture-01,toy-latency,,12.345,,ms,synthetic' \
  'fixture-01,toy-cost,,,0.00125,USD/request,synthetic' > "$work/synthetic.csv"
.venv/bin/python scripts/check_slide_metric_provenance.py \
  --root "$work" --manifest manifest.json
# Exit 2 là WARN dự kiến: S04 chưa được bao phủ; 3 binding đều PASS.
```

Output JSON là bảng kiểm `checks`: claim/slide ID, metric (tên cột CSV chính
xác), selector hàng dạng chuỗi (giữ số 0 đầu), đơn vị, giá trị nguồn, record CSV,
SHA-256 nguồn, giá trị hiển thị kỳ vọng, evidence_kind và kết quả từng binding.
`uncovered_slide_ids` liệt kê slide không có binding hợp lệ. Inventory `slide_ids`
phải do người rà lập đủ; công cụ **không** suy số từ văn xuôi, không chứng minh
mọi con số trong slide đã được liệt kê. Một slide có binding không có nghĩa tất
cả claim trên slide đó đã được kiểm. Đây là bảng phục vụ review, không sửa slide.

Schema version 1: các trường bắt buộc được minh họa đầy đủ trong JSON mẫu.
Mỗi selector phải tìm đúng một hàng; cột metric, `unit`, `evidence_kind` phải
tồn tại. CSV wide format, mỗi hàng có một unit/evidence_kind; khi metric khác
đơn vị hãy dùng hàng hoặc CSV riêng. Không tự chuyển fraction/percent, ms/s;
đơn vị phải khớp chính xác, không nhận unknown/null. Missing/unknown/NaN/Inf
không trở thành 0. Số phải là chuỗi decimal hữu hạn (không dấu phân nhóm hay
ký hiệu đơn vị), tối đa 200 ký tự và exponent/độ lớn tuyệt đối tối đa 100.

Rounding bắt buộc: `mode` = `half_even` hoặc `half_up`, `decimals` nguyên 0–30.
Dùng Decimal, không float hay tolerance; `display_value` phải khớp cả số chữ số
thập phân (ví dụ `1.20`, không phải `1.2` nếu decimals=2). Không hỗ trợ scale
ngầm. JSON duplicate keys, CSV duplicate headers, hàng trùng/thiếu, path tuyệt
đối/traversal/symlink/credential-like đều fail closed qua opener evidence cũ.
Không thay hợp đồng các validator cũ.

Exit codes: 0 = bindings khớp và inventory đủ; 1 = lỗi; 2 = bindings khớp nhưng
còn slide chưa bao phủ. PASS chỉ xác nhận đối chiếu khai báo; luôn có
`official_verification: not_performed`. Nhãn synthetic phải khớp giữa claim và
CSV, không tự nâng official khi số khớp. Nhãn CSV là khai báo, không chứng thực
nguồn thật. Không dùng ví dụ này làm số held-out hoặc điền vào bản nháp.

Kiểm thử: `.venv/bin/python -m pytest tests/test_slide_metric_provenance.py`.
