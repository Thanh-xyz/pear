# Báo cáo bàn giao — `LABEL-01` Chunks 64–66 & Khung offline Tuần 7 (`eval/error_analysis.py`, `eval/ablation.py`, `docs/templates/notes/methods.md`)

- **Thời gian hoàn tất:** 2026-12-13 16:35 (`Asia/Ho_Chi_Minh`)
- **Nhánh Git (chỉ local):** `feat/r6-r7-offline-and-chunks-54` (HEAD `a841f0d`, chưa stage/commit/push/merge)
- **Model worker điều phối:** `gpt-6.3-astra` (`reasoning_effort = xhigh`, tách biệt hoàn toàn với 3 tầng mô hình bài toán NLP)
- **Trạng thái đợt:**
  - `LABEL-01` chunks 64–66: **DONE sạch (`3/3 rc=0`, `512/2.995` nhãn, `manual_blocked: false`, 0 task nền)**
  - Tuần 7 offline prep (`eval/error_analysis.py`, `eval/ablation.py`, `docs/templates/notes/methods.md`): **DONE offline** + hoàn tất 2 cuộc kiểm toán độc lập read-only (`QA-W7-ERROR-ANALYSIS`, `QA-W7-ABLATION`), đã đóng đủ **9 findings** kèm regression tests (**386/386 targeted pytest PASS** trên 16 suites).
  - Nghiệm thu `val`/`test` thực tế, review tay 30/20 câu lỗi và viết bản nháp báo cáo 8 chương: **CHƯA LÀM (TODO)**.

---

## 1. Kết quả `LABEL-01` Chunks 64–66 (thực chạy)

Pin áp dụng cho cả 3 chunk:
- Job canonical: `data/responses/resumable-labels-v1`
- Free evidence: `data/processed/audits/2026-12-12/label-collection-continuous/free-plan-20261212.json` (`sha256: 7d62fa20ddcd782183f58125f219d3d5b847474b967d10cb12fa72d8fbea483b`, hiệu lực tới `2026-12-13T21:50:00+07:00`)
- Operational proof: `data/processed/audits/2026-12-13/label-collection-continuous/op-proof-chunk55.json` (`sha256: b08a4f8b3cb007c95cc2309de1e6947918bb87a31ef678f9f9db243459772a45`)

| Chunk | Session | RC | Thời gian | Complete | Nhãn tích lũy | Phân bố `0/1/2/3` | Findings | HTTP | Snapshot |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 64 | `33840823...` | 0 | 456,5s | 1.529 | **500 / 2.995** | `266 / 228 / 5 / 1` | 125 | 2.633 | `003493eb...` |
| 65 | `0ebb5552...` | 0 | 454,1s | 1.553 | **505 / 2.995** | `270 / 229 / 5 / 1` | 129 | 2.674 | `de72acd4...` |
| 66 | `237018a2...` | 0 | 456,1s | 1.577 | **512 / 2.995** | `275 / 230 / 6 / 1` | 130 | 2.715 | `1912920d...` |

- **Tăng ròng đợt này:** `+72` responses (`1.505 → 1.577`), `+19` nhãn (`493 → 512`), `0` manual block, `worker_reaped = true`, `automatic_restart = false`.
- **Trạng thái job sau chunk 66:**
  - `assigned_rows`: **512 / 2.995** (toàn bộ thuộc `train`, `0 val`, `0 test`; `unknown_rows`: **2.483**).
  - `slot_counts`: `1.577 complete` / `1 deferred_local_http_500` / `7.197 pending`.
  - `counters`: `http = 2.715 / 18.110`, `generation_attempts = 1.583 / 8.805`, `aux_http = 75 / 500`, `output_tokens_reserved = 5.391.360 / 30.136.320`, `modeled_cost_reserved_usd = 37,34818816 / 209,12` (giá mô phỏng trên bảng giá công khai, không phải hóa đơn; billed/hardware vẫn `unknown`).
  - Snapshot cuối: `data/responses/resumable-labels-v1/snapshots/1912920d82e54e22ba92d0d4e3c4050a` (`label_sha256: b37656232e640a1cc619bd559b7db18f1e8c47fd910971fdca8f7973966ebc99`, `manifest_sha256: 3856b1e215d3f34cff29154175b7ca9ad02c2ca433692a228f0b2f7ca4c888e3`).
  - Artifact CLI logs: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-06{4,5,6}-cli.json`.

---

## 2. Kết quả Tuần 7 Offline Prep & Kiểm toán QA độc lập

### 2.1. Các sản phẩm đã triển khai

1. **Tuần 7 Ngày 1 — Phân tích lỗi (`eval/error_analysis.py`, `tests/test_error_analysis.py`):**
   - Triển khai `routing_confusion_matrix` (trục cố định `3×4` gồm nhãn 3), `classify_route_error` (loại `None`/NaN/non-integral thành `unknown_excluded`, giữ nhãn 3 là `unsolvable_label3`), `summarize_route_errors` (tổng thể và theo `source`, tính riêng `over_route_wasted_cost_usd`, `known_wasted_cost_usd`, `over_route_net_cost_delta_usd`, `known_net_cost_delta_usd`, `unknown_wasted_cost_count`), `sample_error_cases` (seed cố định, không hoàn lại, luôn reset `review_status="not_reviewed"` trên bản sao), `analyze_non_monotonicity` (3 cặp `local_ok_pro_wrong`, `local_ok_flash_wrong`, `flash_ok_pro_wrong` với mẫu số riêng), và `plot_error_analysis_figures` (backend `Agg`, đóng figure trong `finally`).
   - **22/22 unit & regression tests PASS**.
2. **Tuần 7 Ngày 2 — Khung 5 Ablations (`eval/ablation.py`, `tests/test_ablation.py`):**
   - Triển khai `run_train_size_ablation` (chọn nguyên nhóm `group_id` lồng nhau theo seed, chặn rò rỉ trước khi fit), `run_feature_ablation` (gắn cờ `diagnostic_only` cho biến thể dùng `source`), `run_tier_count_ablation` (3 tầng vs 2 tầng `allow_local=False` trên cùng bảng xác suất và lưới ngưỡng), `run_loso_ablation` (leave-one-source-out tự động loại các dòng trùng `group_id` khỏi tập train), `run_price_sensitivity_ablation` (scale giá Pro không mutate caller, bảo toàn `None` khi chi phí/accuracy thiếu), và `plot_ablation_figures` (backend `Agg`, đóng figure sạch).
   - **26/26 unit & regression tests PASS**.
3. **Ghi chú phương pháp cho Chương 5 (`docs/templates/notes/methods.md`):**
   - Worker `W7-METHODS-NOTES-V2` (`report_writer`, `gpt-6.3-astra`, `xhigh`, `325,9s`) bổ sung mục 6.4–6.6 (R4 PhoBERT, R5 LLM-as-router, `scripts/run_chains.py`, khung Week 6 `proxy/`/`demo/`/`eval/benchmark_live.py`, khung Week 7 `eval/error_analysis.py`/`eval/ablation.py`), chuẩn hóa đánh số mục 7.1–7.2 và cập nhật trạng thái ngày 13/12/2026 (Coordinator đồng bộ tiếp số liệu `LABEL-01` sau chunk 66: **512/2.995 nhãn**).

### 2.2. Kết quả kiểm toán độc lập (`qa_reviewer` read-only) & các findings đã đóng

| Cuộc QA | Thời gian | Kết luận ban đầu | Findings đã tái hiện & đóng bởi Coordinator |
|---|---:|---|---|
| `QA-W7-ERROR-ANALYSIS` | 298,3s | WARN (0 CRIT, 0 HIGH, 1 MED, 3 LOW) | **4/4 CLOSED:** `EA-F01` (clamp `wasted_cost = max(0.0, chosen - needed)` tránh triệt tiêu dấu & xuất riêng `*_net_cost_delta_usd`), `EA-F02` (tách `MISSING_SOURCE = "<missing>"` khỏi chuỗi `"unknown"`), `EA-F03` (bắt `OverflowError` trong `_known_cost` và `_safe_fsum`), `EA-F04` (xử lý `by_source_df=pd.DataFrame()` rỗng và validate schema trước khi ghi PNG). |
| `QA-W7-ABLATION` | 405,9s | WARN (0 CRIT, 1 HIGH, 2 MED, 2 LOW) | **5/5 CLOSED:** `A-F01` (dùng tolerance `1e-12` trong `_gte_tol` cho ràng buộc `accuracy >= ratio * b2_accuracy`, không loại nhầm `19/53 == 0.95*(20/53)`), `A-F02` (gom ứng viên hòa chi phí/accuracy theo tolerance `1e-12` trước khi phá hòa theo `accuracy` và `tau`), `A-F03` (hỗ trợ literal `"unknown"`/`""` thành missing `NaN` và tài liệu hóa rõ contract chi phí tầng thực thi), `A-F04` (lọc/validate giá trị trục X thiếu trước khi vẽ Matplotlib), `A-F05` (chuyển đổi `Real`/`Fraction` sang `float` hữu hạn dương trước khi nhân NumPy array). |

---

## 3. Kiểm chứng, SHA-256 & giới hạn

- **Targeted pytest (16 suites):** `.venv/bin/python -m pytest -q tests/test_error_analysis.py tests/test_ablation.py tests/test_run_chains.py tests/test_phobert_router.py tests/test_llm_router.py tests/test_demo_app.py tests/test_benchmark_live.py tests/test_proxy_pipeline.py tests/test_proxy_app.py tests/test_collection_local_recovery.py tests/test_worker_orchestrator.py tests/test_chains.py tests/test_cache.py tests/test_cascade_router.py tests/test_threshold_router.py tests/test_eda_and_baselines_diagnostic.py` → **386 passed in 7.04s**.
- **Whitespace & Docs link check:** `git diff --check` PASS (`rc=0`); `tests/test_documentation_layout.py` đạt **16/17 PASS** (0 link hỏng trong toàn bộ `docs/**/*.md`; lỗi duy nhất còn lại là link lịch sử 08/12 có sẵn trong `notebooks/48_continuous_full_labels.ipynb`, ngoài phạm vi đợt này).
- **Task nền:** `0` background task đang chạy.
- **SHA-256 các file mã nguồn/test mới chốt:**
  - `eval/error_analysis.py`: `9274be34dc5804ad07f425cc397921fba874ab57a21fa3c4cf9bb944350b2037`
  - `eval/ablation.py`: `abb4dbeec5038ec3b7df6652656945696388271712d8a2c68b481a7a1c7789ae`
  - `tests/test_error_analysis.py`: `7c7aa9a71260c1c70004656db9ce8c6a5eaae294cf89c75cb91fe419c3973351`
  - `tests/test_ablation.py`: `678a70b423610591bdf54deeb92c4f6bff13f1a46cb7c639ceead23bbbbe1fc9`
- **Giới hạn đã tách bạch:**
  - Toàn bộ kiểm thử Tuần 7 là offline trên dữ liệu tổng hợp (`0` dòng `val`/`test`, `0` gọi LLM API thật trong test).
  - Chưa tạo/chạy notebook `03_error_analysis.ipynb`, `04_ablation.ipynb` trên tập held-out thực tế; chưa thực hiện review tay 30/20 câu lỗi hay soạn bản nháp báo cáo 8 chương.
  - `LABEL-01` mới phủ `512/2.995` nhãn (toàn bộ `train`), còn `1.496 train` / `493 val` / `494 test` chưa phủ.

---

## 4. Bước tiếp theo

1. Tiếp tục chạy `LABEL-01` từ **chunk 67** trong khung hiệu lực `free-plan-20261212.json` trước `21:50+07` hôm nay (`manual_blocked: false`, dùng `op-proof-chunk55.json` `b08a4f8b...`).
2. Chuẩn bị **Tuần 8 offline / báo cáo khung** (dàn ý LaTeX/Markdown 8 chương + slide skeleton) hoặc chạy lại chẩn đoán offline trên mốc `train512` nếu người dùng yêu cầu.
3. Review & merge **PR #13** (`https://github.com/Thanh-xyz/pear/pull/13`) và chỉ đóng gói commit/PR cho nhánh `feat/r6-r7-offline-and-chunks-54` khi người dùng yêu cầu.
