# Báo cáo đợt thực hiện: Gỡ chặn chunk 54 & chạy `LABEL-01` chunks 55–57 (`453/2.995` nhãn) + Triển khai khung offline Tuần 6 `proxy/` bằng Codex Workers (`gpt-6.3-astra`, `xhigh`)

- **Run:** `145900-474721-label-chunks55-57-and-week6-proxy-offline-prep`
- **Ngày giờ (VN):** `2026-12-13 14:59:00+07:00`
- **Nhánh Git (local):** `feat/r6-r7-offline-and-chunks-54` (tách từ PR #13 `a841f0d`, chỉ local, chưa commit/push/merge)
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Tuần 02](../../templates/weeks/week02.md) · [Tuần 06](../../templates/weeks/week06.md)
- **Phạm vi thực hiện:**
  1. **Hạ tầng điều phối Codex Worker (`gpt-6.3-astra` / `xhigh`):** cập nhật cấu hình worker trong `.env` sang `WORKER_MODEL=gpt-6.3-astra`, `WORKER_REVIEW_MODEL=gpt-6.3-astra`, `WORKER_REASONING_EFFORT=xhigh` (không lưu/in secret); nâng cấp `src/worker_orchestrator.py` hỗ trợ Python 3.10 (`tomli`), đọc `reasoning_effort` từ `.env`, và đặt `CODEX_HOME` tạm (`0o700`, tự xóa khi thoát) dưới `~/.cache/codex-worker-homes/` để tránh lỗi `bwrap: execvp codex-linux-sandbox` của `codex-cli 0.177.3` khi `CODEX_HOME` nằm trong `/tmp`.
  2. **`LABEL-01` (Tuần 2) — Gỡ chặn chunk 54 & chạy chunks 55–57:** worker `LABEL-RECOVERY-180S-V2` bổ sung hỗ trợ cặp nghiêm ngặt `3m0s` (`179–183s`) + `end_offset=190` vào `src/collection_local_recovery.py` (37/37 tests PASS); áp dụng audited local recovery cho chunk 54 (`attempt 273c614a...`), cấp `op-proof-chunk55.json` và chạy tiếp chunks 55–57 trong khung `free-plan-20261212.json` (hạn `21:50+07` ngày 13/12/2026).
  3. **`PROXY-01/OFFLINE-PREP` (Tuần 6 Ngày 1–2):** điều phối đồng thời các Codex worker (`model_engineer` writers + `qa_reviewer` read-only, đều chạy `gpt-6.3-astra` `xhigh`) triển khai `proxy/{__init__,store,pipeline,app}.py` + unit tests + đóng toàn bộ 3 findings QA độc lập (1 HIGH, 2 MEDIUM).

---

## 1. Kết quả đã xác minh

### 1.1. `LABEL-01` — Gỡ chặn chunk 54 & thu nhãn chunks 55–57 (**453 / 2.995 nhãn**, `manual_blocked: false`)
- **Audited local timeout recovery (chunk 54):** `data/processed/audits/2026-12-13/label-collection-continuous/recover-chunk54-273c614a-v2.json` (`proposal_sha256: 98d9a1e6ff36e8ebee180b8c36d08cce73ce29459517d6d23d4a63ceccc0dbf8`), trạng thái `CANCEL_RECONCILED_PENDING_NO_DISPATCH` (đối khớp `journalctl --user -u ollama.service` cho `task 385`, `elapsed=180,104s`, `server_status=500`, `all slots are idle`, `reservations_refunded=false`, `original_attempt_preserved=true`).
- **Operational proof mới:** `data/processed/audits/2026-12-13/label-collection-continuous/op-proof-chunk55.json` (`sha256: b08a4f8b3cb007c95cc2309de1e6947918bb87a31ef678f9f9db243459772a45`).
- **Diễn biến chunks 55–57:**
  - **Chunk 55** (`459,9s`, `rc=0`, `worker_reaped=true`): `439 → 445` nhãn (`1.331` complete, snapshot `78a87e26...`, `label_sha256: f99f40b75910...`).
  - **Chunk 56** (`99,4s`, `rc=2`, `worker_reaped=true`): `445 → 447` nhãn (`1.338` complete, snapshot `840a3dd8...`); dừng fail-closed tại `math-prealgebra-927/flash` (`attempt 02438f17...`, lỗi `metadata` GET trước generation, `0 POST`). Đã gỡ sạch bằng audited `scripts/recover_collection.py` (`recover-chunk56-02438f17.json`, `proposal_sha256: b29cbcac54c755c455de429c7443dd5cabaf2743abc226b659e776c22107ff81`, `APPLIED_PENDING_NO_DISPATCH`, `old_attempt_preserved=true`, `reservations_refunded=false`).
  - **Chunk 57** (`447,7s`, `rc=0`, `worker_reaped=true`): `447 → 453` nhãn (`1.361` complete, snapshot `408b8bdd...`, `label_sha256: f6a89737a97b...`, `manifest_sha256: eba3184134d1...`).
- **Tổng trạng thái `LABEL-01` hiện hành (0 task nền):** **453 / 2.995 nhãn** (+54 responses / +14 nhãn so với mốc chunk 54 `439`), phân bố nhãn `0: 246 / 1: 201 / 2: 5 / 3: 1`, `2.542 unknown`, `1.361` complete / `1` `deferred_local_http_500` / `7.413` pending, `116 findings`, `http: 2.346`, `generation_attempts: 1.367`, `aux_http: 66`, `manual_blocked: false`, `status: LABELS_INCOMPLETE`. Artifacts: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-05{5,6,7}-cli.json`.

### 1.2. Khung offline Tuần 6 `proxy/` (`PROXY-01/OFFLINE-PREP`) & Kiểm toán Codex Workers (`gpt-6.3-astra`, `xhigh`)
- **Điều phối Codex Workers (artifacts tại `data/processed/audits/2026-12-13/proxy-and-chunk54-workers/workers/`):**
  - `LABEL-RECOVERY-180S-V2` (`model_engineer`): **PASS** (`355,7s`, `37/37` tests PASS).
  - `PROXY-STORE-PIPELINE-V2` + `PROXY-PIPELINE-V3` (`model_engineer`): hoàn thiện `proxy/store.py`, `proxy/__init__.py`, `proxy/pipeline.py` (chạm timeout trước khi viết file test).
  - `PROXY-APP-API-V2` (`model_engineer`): hoàn thiện `proxy/app.py` và `tests/test_proxy_app.py` (`18/18` PASS khi chạy ngoài `bwrap`).
  - `PROXY-PIPELINE-TESTS` (`model_engineer`): **PASS** (`270,5s`, viết `tests/test_proxy_pipeline.py`, `51/51` tests PASS).
  - `PROXY-AND-RECOVERY-QA` (`qa_reviewer`, read-only): **WARN** (`383,5s`) — xác nhận `collection_local_recovery.py` giữ đủ guard & đúng cặp timeout; phát hiện **3 lỗi thực chất** ở `proxy/`:
    1. **HIGH (`proxy/pipeline.py`):** cho phép truyền `SemanticCache(require_same_numbers=False)` → **đã sửa** (từ chối bằng `ValueError` và khóa `require_same_numbers=True` cho cả `full` & `hint`, thêm regression test).
    2. **MEDIUM (`proxy/app.py`):** truyền đồng thời `pipeline` có `store A` và `store B` khác nhau gây lệch nơi ghi log với `/stats` → **đã sửa** (từ chối `Conflicting store` bằng `ValueError`, thêm regression test).
    3. **MEDIUM (`proxy/app.py`):** fallback `/stats` rỗng thiếu 2 khóa `known_cost_usd` và `unknown_cost_requests` → **đã sửa** khớp 100% schema `RequestStore.get_stats()`, thêm end-to-end test `create_app` + `ProxyPipeline` + `RequestStore`.
- **Cài đặt môi trường `.venv`:** cài `fastapi 0.162.5` và `uvicorn 0.54.0` (theo đúng mục tiêu Tuần 6 trong `requirements.txt` & `week06.md`).

---

## 2. Kiểm chứng & SHA-256

- **Targeted pytest (9 suites):** **133/133 PASS (5,47s)** — `test_proxy_pipeline.py` (52), `test_proxy_app.py` (19, gồm E2E real `ProxyPipeline` + `RequestStore`), `test_collection_local_recovery.py` (37), `test_worker_orchestrator.py` (9), `test_chains.py`, `test_cache.py`, `test_cascade_router.py`, `test_threshold_router.py`, `test_eda_and_baselines_diagnostic.py`.
- **`git diff --check`:** PASS.
- **SHA-256 các file mã nguồn & test mới/sửa trong đợt:**
  - `src/worker_orchestrator.py`: `b228c2eace142247f3411ce9003c4452f09af9a1f4e44003eba2ee3aaf27bb9f`
  - `src/collection_local_recovery.py`: `daca4528dbdc624637fd77778ff678dfd03b6c42aa178ca5f807fc739656c8bb`
  - `tests/test_collection_local_recovery.py`: `990a8fa7b229625e6f21d0735d19a2a895e71e31ae2415138d5e16fa40783a97`
  - `proxy/__init__.py`: `360b7f9eec975a0045c676139a4ac9ce7d8ee0645e94e3fc8e7124687df4fe63`
  - `proxy/store.py`: `4ae3aa48da9b8317b03f554965591f229a9d31ed46a8834aef9b5f6fde89682e`
  - `proxy/pipeline.py`: `113c014866dfdda6aad7737712c574d52d0d5c56a04be316266499f615d3d312`
  - `proxy/app.py`: `afa373f609dd079b863ec6a1ed517c670412e8367ef799bfc533d227c5fb9ffa`
  - `tests/test_proxy_pipeline.py`: `d0c4fd3c4c3af177fe31f2c4373efba2716b2d8790196957eb5da4a3affd846c`
  - `tests/test_proxy_app.py`: `b4e191f22956408e169939c397024459cc104be7fe486d9d0f29e7010145752c`

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:**
  - `LABEL-01` vẫn `LABELS_INCOMPLETE` (`453/2.995` nhãn, toàn bộ thuộc `train`, `0 val/test`); còn `7.413` pending slots.
  - `proxy/` mới hoàn tất khung offline & unit/E2E mock tests (`PROXY-01/OFFLINE-PREP`); chưa chạy live HTTP với `uvicorn`/`curl`/SDK `openai`, chưa có `demo/app.py` (Gradio) và chưa benchmark live trên tập `test`.
  - Do `gpt-6.3-astra` ở chế độ `xhigh` suy luận sâu, các task worker nên giữ gọn 1–2 file mục tiêu với `--timeout 480–600`.
- **Bước tiếp theo:**
  1. Tiếp tục chạy `LABEL-01` từ chunk 58 trong khung `free-plan-20261212.json` trước `21:50+07` hôm nay (hiện `manual_blocked: false`, 0 task nền).
  2. Review & merge **PR #13** (`https://github.com/Thanh-xyz/pear/pull/13`), và đóng gói nhánh hiện tại `feat/r6-r7-offline-and-chunks-54` khi người dùng yêu cầu.
  3. Chuẩn bị `demo/app.py` (Gradio UI) + `eval/benchmark_live.py` offline prep hoặc chờ phủ nhãn `val` để chốt nghiệm thu Tuần 2–5.
