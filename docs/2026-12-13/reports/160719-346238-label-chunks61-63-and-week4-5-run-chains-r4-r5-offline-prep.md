# Báo cáo đợt thực hiện: `LABEL-01` chunks 61–63 (`493/2.995` nhãn) + Khung offline Tuần 4–5 (`scripts/run_chains.py`, `src/routers/phobert.py`, `src/routers/llm_router.py`) & đóng 10 findings QA độc lập

- **Run:** `160719-346238-label-chunks61-63-and-week4-5-run-chains-r4-r5-offline-prep`
- **Ngày giờ (VN):** `2026-12-13 16:07:19+07:00`
- **Nhánh Git (local):** `feat/r6-r7-offline-and-chunks-54` (tách từ PR #13 `a841f0d`, chỉ local, chưa commit/push/merge)
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Tuần 02](../../templates/weeks/week02.md) · [Tuần 04](../../templates/weeks/week04.md) · [Tuần 05](../../templates/weeks/week05.md)
- **Phạm vi thực hiện:**
  1. **`LABEL-01` (Tuần 2) — Thu nhãn liên tiếp chunks 61–63:** chạy 3 bounded chunks liên tiếp (8 IDs/chunk, deadline 1.800s, `op-proof-chunk55.json`, `free-plan-20261212.json` còn hạn tới `21:50+07` ngày 13/12/2026) song song với Codex workers.
  2. **Khung offline Tuần 4–5 (`CHAINS-RUNNER-W5` + `ROUTER-R4-PHOBERT` + `ROUTER-R5-LLM`):** điều phối 3 Codex worker `model_engineer` đồng thời (`gpt-6.3-astra`, `xhigh`, quyền ghi tách biệt) triển khai `scripts/run_chains.py`, `src/routers/phobert.py`, `src/routers/llm_router.py` cùng unit tests, sau đó tách 2 `qa_reviewer` độc lập (`QA-RUN-CHAINS`, `QA-R4-R5-ROUTERS`) và đóng đủ toàn bộ **10 findings**.

---

## 1. Kết quả đã xác minh

### 1.1. `LABEL-01` chunks 61–63 (**3/3 `rc=0`**, **493 / 2.995 nhãn**, `manual_blocked: false`)
- **Chunk 61** (`468,7s`, `rc=0`, `worker_reaped=true`): `473 → 480` nhãn (`1.457` complete, snapshot `fce379d6...`, `label_sha256: ce97057d276f...`).
- **Chunk 62** (`452,0s`, `rc=0`, `worker_reaped=true`): `480 → 487` nhãn (`1.481` complete, snapshot `3bc50491...`, `label_sha256: 725c831f4173...`).
- **Chunk 63** (`457,6s`, `rc=0`, `worker_reaped=true`): `487 → 493` nhãn (`1.505` complete, snapshot `0b227793...`, `label_sha256: d7a6ac595a3e...`, `manifest_sha256: b48feb097f6f...`).
- **Tổng trạng thái `LABEL-01` hiện hành (0 task nền):** **493 / 2.995 nhãn** (+72 responses / +20 nhãn trong đợt; `0: 265 / 1: 222 / 2: 5 / 3: 1`, `2.502 unknown`, `1.505` complete / `1` `deferred_local_http_500` / `7.269` pending, `124 findings`, `http: 2.592`, `generation_attempts: 1.511`, `aux_http: 72`, `manual_blocked: false`, `status: LABELS_INCOMPLETE`). Artifacts: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-0{61,62,63}-cli.json`.

### 1.2. Khung offline Tuần 4–5 & Kiểm toán độc lập (`gpt-6.3-astra`, `xhigh`)
- **3 `model_engineer` writers hoàn tất trong 1 lượt (artifacts tại `data/processed/audits/2026-12-13/week4-5-offline-workers/workers/`):**
  - `ROUTER-R4-PHOBERT` (`388,5s`): triển khai `src/routers/phobert.py` (tách từ bảo toàn LaTeX/số, lazy import `torch`/`transformers`/`pyvi`, `local_files_only=True`, batching, temperature scaling, `_sigmoid` ổn định số học, `benchmark_latency_ms`) + `tests/test_phobert_router.py` (**57/57** PASS ban đầu).
  - `CHAINS-RUNNER-W5` (`449,0s`): triển khai `scripts/run_chains.py` (lọc nhãn 2–3, guard `--confirm-live-test`, resume append-only JSONL, tổng hợp accuracy/cost/latency/verify/cứu nhãn 3, CLI `--dry-run`/`--records-jsonl`) + `tests/test_run_chains.py` (**27/27** PASS ban đầu).
  - `ROUTER-R5-LLM` (`575,4s`): triển khai `src/routers/llm_router.py` (6 ví dụ few-shot đối chiếu 6/6 thuộc `train` release V2 với 0 rò rỉ `val`/`test`, prompt `.replace` an toàn LaTeX, strict JSON difficulty 1–5, telemetry overhead bảo toàn `None`) + `tests/test_llm_router.py` (**38/38** PASS ban đầu).
- **2 `qa_reviewer` độc lập (read-only) & đóng đủ 10 findings kèm regression tests:**
  - `QA-R4-R5-ROUTERS` (`253,1s`, **WARN — 5 findings**):
    - **R-F01 (HIGH):** override `LLMRouter.route` để mọi lỗi client/parse (`difficulty=None`) luôn fallback Pro (`2`) kể cả tại `τ=0,0`.
    - **R-F02 (HIGH):** siết chặt `parse_difficulty_json` từ chối `[null, {...}]`, `{...}{...}`, `{...}}`.
    - **R-F03 (MEDIUM):** kiểm `isinstance(extra, dict)` trước khi đọc cờ usage, tránh `AttributeError`.
    - **R-F04 (MEDIUM):** nhận diện `\\\$` (dấu `$` đã escape) trước regex công thức trong `segment_vietnamese_for_phobert` để không làm biến dạng `$x$` phía sau.
    - **R-F05 (LOW):** thống nhất `PhoBERTRouter.predict_proba([]) -> (0, 3)` & `route([], τ) -> []` khớp `Router` base và `LLMRouter`.
  - `QA-RUN-CHAINS` (`300,0s`, **WARN — 5 findings + 1 đề xuất ngữ nghĩa**):
    - **C-F01 (HIGH):** `_read_checkpoint` từ chối record rỗng (`error=None` thiếu cả `final_text` lẫn `correct`) và record mâu thuẫn (`error != None` nhưng `correct != None`).
    - **C-F02 (HIGH):** kiểm `serialized.encode("utf-8")` trong nhánh `try` để surrogate đơn (`\ud800`) được checkpoint sạch thành `serialization_error` thay vì làm lặp lời gọi.
    - **C-F03 (MEDIUM):** bọc client bằng `_UsageNormalizedClient` chuẩn hóa `usage_missing` và `prior_attempt_usage_unknown` về `None`.
    - **C-F04 (MEDIUM):** tính `verify_pass_rate` chỉ trên các dòng `valid` (loại dòng `step_error`) và bổ sung `label3_graded` + `label3_rescue_rate_graded`.
    - **C-F05 (MEDIUM):** phát hiện và từ chối trùng `id` xung đột (`question`/`label`/`gold`) trong danh sách input trước dispatch.

---

## 2. Kiểm chứng & SHA-256

- **Targeted pytest (14 suites):** **338/338 PASS (5,63s)** — `test_run_chains.py` (28), `test_phobert_router.py` (57), `test_llm_router.py` (39), `test_demo_app.py` (61), `test_benchmark_live.py` (20), `test_proxy_pipeline.py` (52), `test_proxy_app.py` (19), `test_collection_local_recovery.py` (37), `test_worker_orchestrator.py` (9), `test_chains.py`, `test_cache.py`, `test_cascade_router.py`, `test_threshold_router.py`, `test_eda_and_baselines_diagnostic.py`.
- **`git diff --check`:** PASS.
- **SHA-256 các file mới/sửa trong đợt:**
  - `scripts/run_chains.py`: `32ee0eff94e4e98267a337daf9e2d0149625c9873d2530f984afb18250826b63`
  - `src/routers/phobert.py`: `29d9c050b7124a40ff164d013c2227c1153951319f49a0eefd17de220792f7d5`
  - `src/routers/llm_router.py`: `7362b655ab6b16cd2308ab09e43a5ccbacccf23dd523755873052b4aecf27f7e`
  - `tests/test_run_chains.py`: `a0d946d2b482decc18a576fd7bf9611d4581017318882f722e86439e9c18c8f7`
  - `tests/test_phobert_router.py`: `393f17ca6487b9cdfd33d6a5bd61db65c25515b128251a10c9e630b32ac9391f`
  - `tests/test_llm_router.py`: `ed981c0151a3d863940622b345630c880ce0be3bcc7ff554f130dc7caefc9fe3`

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:**
  - `LABEL-01` vẫn `LABELS_INCOMPLETE` (`493/2.995` nhãn, toàn bộ thuộc `train`, `0 val/test`, còn `7.269` pending slots).
  - `scripts/run_chains.py`, `src/routers/phobert.py` và `src/routers/llm_router.py` mới hoàn tất **offline prep + unit tests + đóng findings QA**; chưa có checkpoint Kaggle PhoBERT thật (`models/phobert_router/`), chưa chạy R5 live trên `val` và chưa chạy `C0–C3` live trên tập câu khó `val` (nhãn 2–3).
- **Bước tiếp theo:**
  1. Tiếp tục chạy `LABEL-01` từ chunk 64 trong khung `free-plan-20261212.json` trước `21:50+07` hôm nay (`manual_blocked: false`, 0 task nền).
  2. Review & merge **PR #13** (`https://github.com/Thanh-xyz/pear/pull/13`) và đóng gói nhánh `feat/r6-r7-offline-and-chunks-54` thành PR mới khi người dùng yêu cầu.
  3. Khi muốn chuẩn bị tiếp offline trong lúc thu nhãn: viết khung phân tích lỗi & ablation Tuần 7 (`eval/error_analysis.py` / `eval/ablation.py`) hoặc cập nhật `docs/templates/notes/methods.md` bổ sung phương pháp R4–R5, Chains, Cache, Proxy.
