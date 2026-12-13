# Báo cáo đợt thực hiện: Gỡ chặn chunk 50 (`LABEL-01` chunks 51–53 đang chạy nền) & EDA Routing + Baselines B0–B3 / Oracle chẩn đoán (`train419`)

- **Run:** `132550-995979-eda-baselines-train419-and-chunk51-resume`
- **Ngày giờ (VN):** `2026-12-13 13:25:50+07:00`
- **Nhánh Git (local):** `main` (chỉ local, chưa commit/push/merge)
- **Phạm vi:**
  1. **`LABEL-01` (Tuần 2):** gỡ chặn chunk 50 (`math-intermediate_algebra-1134/flash`, attempt `6ccf7f0079024e83bb319a30f83450f8`, lỗi `metadata` GET trước generation, 0 POST) bằng audited `scripts/recover_collection.py` (`propose` → `apply`), rồi khởi chạy vòng lặp thu nhãn chunks 51–53 (8 IDs/chunk, dừng sạch khi `rc != 0`) ở nền trong khung `free-plan-20261212.json` (hạn `21:50+07` ngày 13/12/2026).
  2. **`EDA-01-ROUTING/TRAIN-DIAGNOSTIC-AND-BASELINES` (Tuần 2 Ngày 3–5, chẩn đoán trên `train419`, `0 val/test`):** viết `scripts/audit_eda_and_baselines_diagnostic.py` + `tests/test_eda_and_baselines_diagnostic.py`, chạy trên snapshot `c2de587636de4713b5bccf4e45184261/labels.jsonl` (`label_sha256: e06aee15...`, 419 nhãn `train` / 409 nhóm, `0 val/test`, `diagnostic_only=true`, `cost_basis=modeled_non_billed`).

---

## 1. Kết quả đã xác minh

### 1.1. Gỡ chặn chunk 50 & chạy tiếp `LABEL-01`
- **Audited unsent recovery:** `data/processed/audits/2026-12-13/label-collection-continuous/recover-chunk50-6ccf7f00.json` (`proposal_sha256: fe1c4b91593b56b953197efc33448a3f8c1d14312888b451992440cdbed694b4`), trạng thái `APPLIED_PENDING_NO_DISPATCH`, `generation_post=0`, `old_attempt_preserved=true`, `reservations_refunded=false`, `manual_blocked: false`, `pending: 7544`.
- **Thu nhãn chunks 51–53 (HOÀN TẤT SẠCH, 3/3 `rc=0`, `0` lỗi/block, `worker_reaped=true`, `0` task nền):**
  - Chunk 51 (`444,4s`, `rc=0`): `419 → 425` nhãn (`1.253` complete, `snapshot 4ca3ec33...`, `label_sha256: a4af9a95a87c...`).
  - Chunk 52 (`473,0s`, `rc=0`): `425 → 432` nhãn (`1.277` complete, `snapshot 25dba816...`, `label_sha256: c8fdaed0d524...`).
  - Chunk 53 (`460,1s`, `rc=0`): `432 → 438` nhãn (`1.301` complete, `snapshot a26e9eaf...`, `label_sha256: cf8568f4bb50...`).
  - **Tổng sau chunk 53:** **438 / 2.995 nhãn** (+71 responses / +19 nhãn trong đợt; `0: 236 / 1: 196 / 2: 5 / 3: 1`, `2.557 unknown`, `1.301` complete / `1` `deferred_local_http_500` / `7.473` pending, `109 findings`, `http: 2240`, `manual_blocked: false`). Artifacts: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-05{1,2,3}-cli.json`.

### 1.2. EDA Routing, Non-monotonicity & Baselines B0–B3 / Oracle (`train419`, `0 val/test`)
- **Non-monotonicity (`n=419`):**
  - `local_ok_pro_wrong`: **2 / 419 (0,48%)** — `vigsm8k-test-889`, `vnhsge-MET_Math_IE_2023_49`.
  - `local_ok_flash_wrong`: **3 / 419 (0,72%)**; `flash_ok_pro_wrong`: **1 / 419 (0,24%)** (`math_vi`).
- **Accuracy & modeled cost theo nguồn (`train419`):**
  - `vimathqa` (122): Local `58,20%`, Flash `99,18%`, Pro `100,00%` (nhãn `0: 71 / 1: 50 / 2: 1 / 3: 0`).
  - `vigsm8k` (108): Local `56,48%`, Flash `96,30%`, Pro `98,15%` (nhãn `0: 61 / 1: 45 / 2: 1 / 3: 1`).
  - `vnhsge` (104): Local `71,15%`, Flash `98,08%`, Pro `99,04%` (nhãn `0: 74 / 1: 29 / 2: 1 / 3: 0`).
  - `math_vi` (85): Local `21,18%`, Flash `97,65%`, Pro `98,82%` (nhãn `0: 18 / 1: 65 / 2: 2 / 3: 0`).
- **Phân bố output & thinking tokens (`419/419` observed, không quy null thành 0):**
  - `local`: visible output mean `120,1` (p50 `83`), thinking `0,0`.
  - `flash`: visible output mean `74,8` (p50 `16`), thinking mean `354,5` (p50 `174`, p95 `1.493,6`).
  - `pro`: visible output mean `169,2` (p50 `133`), thinking mean `289,3` (p50 `163`, p95 `1.033,2`).
- **Baselines B0–B3 & B\* Oracle (modeled non-billed USD trên `train419`):**
  - `B0_local`: **53,46%** (`224/419`), `$0,00000`, p50 `6,50s`.
  - `B1_flash`: **97,85%** (`410/419`), `$0,08060`, p50 `49,27s`.
  - `B2_pro`: **99,05%** (`415/419`), `$0,16718`, p50 `4,09s`.
  - `B*_Oracle` (tier-order, fallback local khi cả 3 sai): **99,76%** (`418/419`, Local 225 / Flash 189 / Pro 5), **`$0,04800`**.
  - **Khoảng cách B2 vs B\* Oracle:** Oracle tiết kiệm tối đa **71,29%** modeled cost so với luôn dùng Pro (`$0,04800` vs `$0,16718`) và cao hơn `+0,72 pp` accuracy (nhờ 2 câu non-monotonic local đúng / Pro sai).
- **Artifacts (`data/processed/audits/2026-12-13/eda-routing-train419/`):** `eda_baselines_summary.json`, 6 file CSV (`tier_by_source.csv`, `label_by_source.csv`, `length_by_label.csv`, `math_level_by_label.csv`, `tokens_by_tier.csv`, `baselines_b0_b3_oracle.csv`), `qualitative_sample_not_reviewed.jsonl` (10/10/5/1 theo nhãn 0/1/2/3), và 4 đồ thị PNG (`eda_tier_by_source.png`, `eda_label_by_source.png`, `eda_tokens_by_tier.png`, `pareto_baselines_diagnostic.png`).

---

## 2. Kiểm chứng

- **Targeted pytest (6 suites):** **176/176 PASS (10,15s)** (`test_eda_and_baselines_diagnostic.py`, `test_tfidf_router.py`, `test_embed_router.py`, `test_export_diagnostic_models.py`, `test_prepare_kaggle_bundle.py`, `test_collection_local_recovery.py`).
- **Eval/metrics/sim/docs pytest (4 suites):** **104 PASS / 1 FAIL (1,68s)** — 1 lỗi duy nhất là link cũ có sẵn từ 08/12 trong `notebooks/48_continuous_full_labels.ipynb` trỏ tới `../docs/2026-12-08/reports/135646-587208-continuous-full-labels.md` (không thuộc phạm vi sửa đợt này).
- **Full pytest trên Python 3.14:** `1.505 PASS / 75 FAIL (28,50s)` — các lỗi thuộc suite legacy cần thư viện cài ở `.venv` Python 3.10 cũ (`sympy`, `google-genai`), giữ minh bạch không báo full green.
- **`git diff --check`:** PASS.

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:** Toàn bộ kết quả EDA & baselines trên đây là chẩn đoán trên **419 nhãn `train`** (`0 val/test`, `modeled_non_billed`), chưa thay thế tiêu chí EDA toàn bộ 2.995 câu và bảng baseline B0–B3 / Oracle chính thức trên `val` & `test`.
- **Bước tiếp theo:** Chờ `LABEL-01` chunks 51–53 hoàn tất ở nền rồi cập nhật checkpoint số nhãn mới; tiếp tục thu nhãn trong khung `free-plan-20261212.json` trước `21:50+07` hôm nay.
