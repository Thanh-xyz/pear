# AP562 — Giao diện notebook của đối chứng AP539

Notebook: [`../notebooks/phobert_pos_weight_scores_offline.ipynb`](../notebooks/phobert_pos_weight_scores_offline.ipynb).
Harness giữ nguyên: [`phobert_pos_weight_scores_offline.py`](phobert_pos_weight_scores_offline.py).
Giải thích population: [`phobert_pos_weight_scores_README.md`](phobert_pos_weight_scores_README.md).

## Tái tạo từ root repo, không mạng

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_pos_weight_scores_offline.ipynb
.venv/bin/python -m pytest tests/test_phobert_pos_weight_scores_notebook.py tests/test_phobert_pos_weight_scores_offline.py -q
git diff --check
```

Dùng môi trường repo có NumPy, pandas, matplotlib, IPython/ipykernel,
nbformat, nbconvert và pytest. Không cần torch, transformers, checkpoint,
dataset hoặc credential. Nbconvert mở kernel mới và lưu output.
Test chạy lại từng code cell trong namespace mới với socket và import thư viện
model/network bị chặn, kiểm số học, manifest, trục/legend và output Run All đã lưu.
Test namespace không thay thế lần Run All kernel sạch của nbconvert.

## Output và provenance

- 9 dòng case-tier = 3 case × local/flash/pro, không phải 9 câu hỏi thực.
- p gốc luôn (0.60, 0.75, 0.90); ngưỡng cố định 0.70 lấy từ AP539.
- Route gốc flash cho cả 3 case; weighted route lần lượt flash/local/pro.
  Có 2/3 case đổi quyết định mà p gốc không đổi.
- Một figure gồm 3 panel, tổng 9 marker fixture; đường đồng nhất, ngưỡng,
  legend tầng/weight, trục và đơn vị unitless. Đường cong giải tích lấy từ harness.
- Manifest in seed=null (fixture xác định, không RNG), SHA-256 harness và fixture.
  Hash fixture là UTF-8 của bảng bốn cột case/tier/p_original/pos_weight theo
  thứ tự AP539, pandas `to_json(orient='records', double_precision=15)`.
- Metadata và manifest đều `synthetic_only=true`, `review_status=not_reviewed`.

## Giới hạn

Đây là đối chứng giải tích/synthetic, **không phải reliability diagram đo trên
PhoBERT thật**, không đo ECE/Brier/accuracy và không phải calibration fit.
Không sao chép công thức hoặc evaluator AP539 vào notebook, không áp nghịch đảo
vào checkpoint, không sửa threshold/router/gold. Pro có thể chỉ là fallback.
Không chạy lại AP515 hoặc AP546. Chỉ bổ sung trình bày cho week04:22/:49;
training/Kaggle/calibration trên validation thật vẫn chưa hoàn thành.
