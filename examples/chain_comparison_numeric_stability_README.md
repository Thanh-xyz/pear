# AP359 — trung bình telemetry ghép cặp không tràn trung gian

Đây là bằng chứng **tổng hợp offline**, phục vụ công cụ bảng cost/câu và
latency trong [week05.md](../docs/templates/weeks/week05.md) dòng 44 và đồ thị
accuracy–cost dòng 62 (vị trí theo brief AP359). **Không phải kết quả thực nghiệm
C0–C3**, không chọn chain, không gọi API và không hoàn tất checklist live val.

## Tái hiện và kiểm hồi quy

[Test chuyên biệt](../tests/test_chain_comparison_numeric_stability.py) tạo các
cặp hữu hạn cỡ `1e308`; oracle dùng `Fraction` để không tự tràn tổng. Test bao
phủ delta dương/âm, triệt tiêu và phần dư nhỏ, số lớn nhất hữu hạn, toàn 0,
subnormal, một cặp, dữ liệu thường, đảo thứ tự thực sự và thiếu telemetry.
NaN/Infinity/âm vẫn bị validator từ chối, cả ở config không được chọn.

```bash
.venv/bin/python -m pytest tests/test_chain_comparison_numeric_stability.py tests/test_chain_comparison.py tests/test_chain_eval.py
git diff --check
```

## Cách sửa có giới hạn

[compare_chain_logs](../eval/chain_comparison.py) giữ `statistics.fmean` cho
đường thông thường để không đổi fixture hiện hành. Khi tổng trung gian của
`fmean` gây `OverflowError`, dùng `statistics.mean` (tổng tỉ lệ nguyên chính xác)
trên cùng danh sách hữu hạn rồi trả float. Không chia từng phần tử trước khi
cộng: cách đó có thể làm mất số subnormal hoặc phần dư sau triệt tiêu.

Không tính delta bằng hiệu hai trung bình: vẫn là trung bình `right - left`
của từng cặp đã đo đủ hai phía. Không đổi schema, coverage, mẫu số
`n_pair_measured`, giá trị unknown/null hoặc việc giữ telemetry của outcome
error/unknown. Không thay thuật toán tổng hợp marginal trong `chain_eval`;
các tổng marginal thực sự vượt miền float không thuộc đầu ra của task này.

Log RED trước sửa, log kiểm cuối và hash nằm tại
`data/processed/autopilot/20261222-sol2/artifacts/AP359/` từ root repo.
Các số liệu live accuracy/cost/latency vẫn **unknown**.
