# Báo cáo đợt thực hiện: `LABEL-01` chunks 58–60 (`473/2.995` nhãn) + Khung offline Tuần 6 `demo/app.py` & `eval/benchmark_live.py` (đóng 7 findings QA độc lập)

- **Run:** `153524-962601-label-chunks58-60-and-week6-demo-benchmark-offline-prep`
- **Ngày giờ (VN):** `2026-12-13 15:35:24+07:00`
- **Nhánh Git (local):** `feat/r6-r7-offline-and-chunks-54` (tách từ PR #13 `a841f0d`, chỉ local, chưa commit/push/merge)
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Tuần 02](../../templates/weeks/week02.md) · [Tuần 06](../../templates/weeks/week06.md)
- **Phạm vi thực hiện:**
  1. **`LABEL-01` (Tuần 2) — Thu nhãn liên tiếp chunks 58–60:** chạy 3 bounded chunks liên tiếp (8 IDs/chunk, deadline 1.800s, `op-proof-chunk55.json`, `free-plan-20261212.json` còn hạn tới `21:50+07` ngày 13/12/2026) song song với Codex workers.
  2. **`DEMO-01/OFFLINE-PREP` & `BENCHMARK-LIVE-01/OFFLINE-PREP` (Tuần 6 Ngày 3–5):** điều phối Codex workers (`gpt-6.3-astra`, `xhigh`) triển khai `demo/{__init__,app}.py` (Gradio UI 3 tab + 10 câu mẫu), `eval/benchmark_live.py` (resumable runner + bootstrap CI 95% + `compare_sim_vs_live` + 3 đồ thị `Agg` + guard `--confirm-live-test`), viết unit tests, nghiệm thu độc lập bằng `qa_reviewer` (read-only) và đóng đủ 7 findings (`F01–F07`).

---

## 1. Kết quả đã xác minh

### 1.1. `LABEL-01` chunks 58–60 (**3/3 `rc=0`**, **473 / 2.995 nhãn**, `manual_blocked: false`)
- **Chunk 58** (`451,9s`, `rc=0`, `worker_reaped=true`): `453 → 459` nhãn (`1.385` complete, snapshot `efa1565c...`, `label_sha256: c844249438b0...`).
- **Chunk 59** (`437,8s`, `rc=0`, `worker_reaped=true`): `459 → 465` nhãn (`1.409` complete, snapshot `434dda9c...`, `label_sha256: 760643df23c5...`).
- **Chunk 60** (`437,2s`, `rc=0`, `worker_reaped=true`): `465 → 473` nhãn (`1.433` complete, snapshot `9d30389e...`, `label_sha256: a4fb2eac98eb...`, `manifest_sha256: a43bb5be9110...`).
- **Tổng trạng thái `LABEL-01` hiện hành (0 task nền):** **473 / 2.995 nhãn** (+72 responses / +20 nhãn trong đợt; `0: 259 / 1: 208 / 2: 5 / 3: 1`, `2.522 unknown`, `1.433` complete / `1` `deferred_local_http_500` / `7.341` pending, `120 findings`, `http: 2.469`, `generation_attempts: 1.439`, `aux_http: 69`, `manual_blocked: false`, `status: LABELS_INCOMPLETE`). Artifacts: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-0{58,59,60}-cli.json`.

### 1.2. Khung offline Tuần 6 (`demo/app.py` & `eval/benchmark_live.py`) và QA độc lập (`gpt-6.3-astra`, `xhigh`)
- **Điều phối Codex Workers (artifacts tại `data/processed/audits/2026-12-13/week6-demo-and-benchmark-workers/workers/`):**
  - `DEMO-GRADIO-OFFLINE` + `DEMO-APP-TESTS` (`model_engineer`): triển khai `demo/{__init__,app}.py` (10 câu Toán tiếng Việt: 3 dễ / 4 vừa / 3 khó, câu 10 lặp câu 01 minh họa cache hit; `ProxyDemoClient` injectable transport, `compare_auto_vs_pro` chạy song song 2 thread, lazy `gradio` import, bảo toàn `unknown` khi `None`) + `tests/test_demo_app.py` (**60/60** tests PASS ban đầu, 0 sự kiện mạng).
  - `BENCHMARK-LIVE-OFFLINE` + `BENCHMARK-LIVE-TESTS` (`model_engineer`): triển khai `eval/benchmark_live.py` (6 cấu hình, resume JSONL append-only, bootstrap CI 95% cố định `seed=42`, `compare_sim_vs_live`, 3 đồ thị `pareto_final.png` / `latency_final.png` / `tier_distribution.png`, guard `--confirm-live-test`) + `tests/test_benchmark_live.py` (**17/17** tests PASS ban đầu).
  - `WEEK6-DEMO-BENCH-QA` (`qa_reviewer`, read-only): trả **WARN** với **7 phát hiện tái hiện được (3 HIGH, 3 MEDIUM, 1 LOW)** — **toàn bộ đã được đóng kèm regression tests**:
    - **F01 (HIGH):** `_guard_split` nay khóa chặt `VALID_SPLITS = ("train", "val", "test")`; `_read_log` lọc & kiểm `split` nghiêm ngặt; `run_live_benchmark` kiểm `row_split` trước khi skip ID.
    - **F02 (HIGH):** `_read_log` từ chối duplicate ID và record thiếu trường outcome/split.
    - **F03 (HIGH):** `run_live_benchmark` bắt mọi exception của requester, grader và lỗi serialize để luôn checkpoint đúng 1 lần, không gọi lặp khi resume.
    - **F04 (MEDIUM):** loại bỏ mọi khóa đáp án/gold (`answer`, `gold`, `gold_answer`, `solution`, `reference`, `target`) trước khi truyền `safe_row` cho `requester`.
    - **F05 (MEDIUM):** `bootstrap_ci` lọc `pd.notna` trước khi gọi `stat_fn` (không còn `TypeError` với `[True, None]`/`[None, None]`).
    - **F06 (MEDIUM):** biểu đồ cột chồng `tier_distribution.png` thay `NaN` bằng `0.0` cho chiều cao/đáy cột để không làm biến mất các tầng kế tiếp.
    - **F07 (LOW):** `ProxyDemoClient.ask(mode="hint")` chủ động lược bỏ trường `text`/`solution` ngay trong `trace` trả về ở tầng client.

---

## 2. Kiểm chứng & SHA-256

- **Targeted pytest (11 suites):** **214/214 PASS (5,86s)** — `test_demo_app.py` (61), `test_benchmark_live.py` (20), `test_proxy_pipeline.py` (52), `test_proxy_app.py` (19), `test_collection_local_recovery.py` (37), `test_worker_orchestrator.py` (9), `test_chains.py`, `test_cache.py`, `test_cascade_router.py`, `test_threshold_router.py`, `test_eda_and_baselines_diagnostic.py`.
- **`git diff --check`:** PASS.
- **SHA-256 các file mới/sửa trong đợt:**
  - `demo/__init__.py`: `e50663ce1271802fde6b08499b0a0545b4c1bdb3635e665de73f57fc3d39e3aa`
  - `demo/app.py`: `a4ff576212fa89e1b35fa48e280d7c31e23593ff6e68f5ae186dc0173452b160`
  - `eval/benchmark_live.py`: `6e21ba668cc354b54040455870eda8c89c4231385c231c2afe080b189b91d7fe`
  - `tests/test_demo_app.py`: `5f8b849fb0f7297ac7c72a29b8c47bd9107993e963aa5da6b49dc6c9592eaee7`
  - `tests/test_benchmark_live.py`: `3d0c6ceba734a6a52cca4d69cff69b19923f090ac4775999f2eb7a23a42a0638`

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:**
  - `LABEL-01` vẫn `LABELS_INCOMPLETE` (`473/2.995` nhãn, toàn bộ thuộc `train`, `0 val/test`, còn `7.341` pending slots).
  - Toàn bộ khung mã nguồn Tuần 6 (`proxy/`, `demo/`, `eval/benchmark_live.py`) đã xong **offline prep + unit/E2E mock tests**, chưa cài `gradio`, chưa chạy server HTTP live, chưa quay video demo và chưa chạy one-shot benchmark thật trên tập `test` (chỉ chạy một lần sau khi hoàn tất router chính và nhãn `val`/`test`).
- **Bước tiếp theo:**
  1. Tiếp tục chạy `LABEL-01` từ chunk 61 trong khung `free-plan-20261212.json` trước `21:50+07` hôm nay (`manual_blocked: false`, 0 task nền).
  2. Review & merge **PR #13** (`https://github.com/Thanh-xyz/pear/pull/13`) và đóng gói nhánh hiện tại `feat/r6-r7-offline-and-chunks-54` thành PR mới khi người dùng yêu cầu.
  3. Chờ đủ nhãn `val` để chốt nghiệm thu Tuần 2–5 (baseline `val`, tune R1–R7 + PhoBERT Kaggle, chạy `C0–C3` tập khó) trước khi mở benchmark live trên `test`.
