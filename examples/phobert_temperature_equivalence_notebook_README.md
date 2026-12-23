# AP292 — notebook temperature–threshold offline

[Mở notebook](../notebooks/phobert_temperature_equivalence_offline.ipynb), Run All từ kernel sạch:

```bash
.venv/bin/python -m pytest tests/test_phobert_temperature_equivalence_notebook.py tests/test_phobert_temperature_equivalence_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/phobert_temperature_equivalence_offline.ipynb --inplace
```

Notebook gọi `examples.phobert_temperature_equivalence_offline.run_equivalence`
đúng một lần. Bảng cache đầy đủ 192 dòng = 6 fixture × 4 T × 4 τ × 2 mode;
filter pandas chỉ lấy bản sao, không chạy lại harness. View mặc định 8/192 dòng
hiển thị ba xác suất, ngưỡng gốc/áp dụng, cutoff logit, eligible heads,
route/reference và các check. Mẫu tự chọn luôn `not_reviewed`.
Hash canonical cấu hình và provenance được in trong output; không dùng ngẫu nhiên.

Tất cả 192 `analytic_eligibility_matches` và route giải tích phải đúng.
`matches_reference` kiểm trên mọi dòng nhưng chỉ yêu cầu tất cả đúng trong
96 dòng `equivalent`; mismatch ở `fixed` chính là hiện tượng cần quan sát.
Hình trái hiển thị ba sigmoid độc lập, không softmax; cheapest-eligible khác
argmax và fallback Pro không chứng minh head Pro đạt ngưỡng. Hình phải có
mẫu số 24 quyết định mỗi cột (192 toàn bộ), số route đổi so reference.

Ánh xạ [week04](../docs/templates/weeks/week04.md):
- Dòng 26 (inference PhoBERT): minh họa hợp đồng xử lý logits synthetic,
  không tải checkpoint, không đo inference model thật hoặc CPU latency.
- Dòng 48 (ngưỡng có ràng buộc): giải thích quy đổi ngưỡng với temperature,
  không fit hoặc chọn temperature/threshold production, không đóng ô lựa chọn ngưỡng.
- Dòng 49 (calibration/reliability): kiểm đồng nhất thức, **không chứng minh
  calibration cải thiện**, không ECE/Brier/reliability thực, không đóng ô calibration.

Test thực thi notebook trong kernel mới với network/DNS, backend loader và
import backend nặng bị chặn; so parity toàn bảng, config hash, filter và dữ liệu
vẽ với harness. Không dùng val/test labels, API hoặc checkpoint.
Khác AP267 (nhiễu logits sát ngưỡng) và AP169 (reliability theo nguồn).
