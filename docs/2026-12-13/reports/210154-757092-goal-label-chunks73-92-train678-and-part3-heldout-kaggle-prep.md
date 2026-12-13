# Báo cáo bàn giao `/goal` — `LABEL-01` Chunks 73–92 (`678/2.995` nhãn, dừng fail-closed tại chunk 92) & Chuẩn bị phần (3) (`run_heldout_eval.py` + `kaggle-bundle-train678`)

- **Thời gian hoàn tất:** 2026-12-13 21:02 (`Asia/Ho_Chi_Minh`)
- **Nhánh Git (chỉ local):** `feat/week8-offline-prep-and-chunks-67` (tách từ PR #14 `6cedb60`; chưa commit/push/merge)
- **Trạng thái mục tiêu (`/goal` với ý 1 + chạy thường ý 3):**
  - **Ý 1 (`LABEL-01` liên tục):** chạy sạch **19 chunk liên tiếp (`chunks 73–91`, `19/19 rc=0`)** + thu thêm `1` nhãn ở **chunk 92** → đạt **678 / 2.995 nhãn** (`+460` responses / `+128` nhãn trong đợt `/goal`; tổng hôm nay thu từ `419 → 678` nhãn, `+259` nhãn!), rồi **dừng fail-closed đúng quy chuẩn (`rc=2`, `manual_blocked: true`)** tại `21:01+07` do lỗi transport sau khi đã gửi `POST /responses` cloud (`math-intermediate_algebra-517/flash`, `attempt b39540d4...`, `http_id=3749`, `status_code=None`). Không bypass guard, giữ nguyên toàn bộ counters và lịch sử attempt; `0` task nền.
  - **Ý 3 (chạy thường trong phạm vi trung thực `0 val/test`):** gia cố & kiểm chứng [run_heldout_eval.py](../../../scripts/run_heldout_eval.py) (`H-F01`–`H-F03`, **10/10** tests trong `tests/test_heldout_eval.py`, **412/412 targeted pytest PASS** trên 18 suites), chạy `--mode check` xác nhận trạng thái fail-closed `LABELS_INCOMPLETE` (`exit 2`) trên snapshot cuối `train678`, và xuất gói upload Kaggle R4 PhoBERT sạch rò rỉ `kaggle-bundle-train678` (`678` nhãn `train` / `656` nhóm, `0 val`, `0 test`).

---

## 1. Kết quả `LABEL-01` Chunks 73–92 (thực chạy liên tục)

Pin áp dụng xuyên suốt:
- Job canonical: `data/responses/resumable-labels-v1`
- Free evidence: `data/processed/audits/2026-12-12/label-collection-continuous/free-plan-20261212.json` (`sha256: 7d62fa20ddcd782183f58125f219d3d5b847474b967d10cb12fa72d8fbea483b`, hiệu lực tới `2026-12-13T21:50:00+07:00`)
- Operational proof: `data/processed/audits/2026-12-13/label-collection-continuous/op-proof-chunk55.json` (`sha256: b08a4f8b3cb007c95cc2309de1e6947918bb87a31ef678f9f9db243459772a45`)

| Chunk | RC | Thời gian | Complete | Nhãn tích lũy | Phân bố `0/1/2/3` | Findings | HTTP | Snapshot |
|---|---:|---:|---:|---:|---|---:|---:|---|
| 73 | 0 | 445,2s | 1.745 | 557 / 2.995 | `300 / 250 / 6 / 1` | 144 | 3.002 | `df8a4f69...` |
| 74 | 0 | 456,8s | 1.769 | 564 / 2.995 | `301 / 256 / 6 / 1` | 145 | 3.043 | `c35ebdbd...` |
| 75 | 0 | 473,0s | 1.793 | 570 / 2.995 | `305 / 258 / 6 / 1` | 147 | 3.084 | `233edaa1...` |
| 76 | 0 | 485,4s | 1.817 | 577 / 2.995 | `310 / 260 / 6 / 1` | 149 | 3.125 | `44d91019...` |
| 77 | 0 | 465,4s | 1.841 | 583 / 2.995 | `315 / 261 / 6 / 1` | 151 | 3.166 | `2926f1a4...` |
| 78 | 0 | 452,2s | 1.865 | 590 / 2.995 | `320 / 263 / 6 / 1` | 152 | 3.207 | `4493e61f...` |
| 79 | 0 | 453,4s | 1.889 | 596 / 2.995 | `323 / 266 / 6 / 1` | 154 | 3.248 | `6a50aa49...` |
| 80 | 0 | 519,6s | 1.913 | 604 / 2.995 | `327 / 270 / 6 / 1` | 154 | 3.289 | `eb43d174...` |
| 81 | 0 | 453,6s | 1.937 | 610 / 2.995 | `328 / 275 / 6 / 1` | 159 | 3.330 | `78050e4c...` |
| 82 | 0 | 458,4s | 1.961 | 617 / 2.995 | `332 / 278 / 6 / 1` | 160 | 3.371 | `8b8cbe74...` |
| 83 | 0 | 463,9s | 1.985 | 623 / 2.995 | `336 / 279 / 6 / 2` | 162 | 3.412 | `5bba4dd7...` |
| 84 | 0 | 445,9s | 2.009 | 631 / 2.995 | `342 / 281 / 6 / 2` | 162 | 3.453 | `b8de79bf...` |
| 85 | 0 | 454,6s | 2.033 | 638 / 2.995 | `348 / 282 / 6 / 2` | 163 | 3.494 | `c53e558a...` |
| 86 | 0 | 472,7s | 2.057 | 645 / 2.995 | `350 / 287 / 6 / 2` | 164 | 3.535 | `705b64ea...` |
| 87 | 0 | 452,6s | 2.081 | 648 / 2.995 | `350 / 290 / 6 / 2` | 171 | 3.576 | `f48875a2...` |
| 88 | 0 | 453,8s | 2.105 | 655 / 2.995 | `353 / 294 / 6 / 2` | 172 | 3.617 | `c666e63e...` |
| 89 | 0 | 461,5s | 2.129 | 663 / 2.995 | `357 / 298 / 6 / 2` | 172 | 3.658 | `b5512ab8...` |
| 90 | 0 | 451,8s | 2.153 | 670 / 2.995 | `360 / 302 / 6 / 2` | 173 | 3.699 | `1767ab5a...` |
| 91 | 0 | 450,0s | 2.177 | 677 / 2.995 | `364 / 305 / 6 / 2` | 175 | 3.740 | `7a7f1fb5...` |
| 92 | **2** | 96,8s | **2.181** | **678 / 2.995** | **`365 / 305 / 6 / 2`** | 176 | **3.749** | `c1b3fba1...` |

### Chi tiết điểm dừng fail-closed tại chunk 92 (bảo toàn 100% guard)
- **Slot bị chặn:** `math-intermediate_algebra-517/flash` (`status: uncertain`, `reason: client_or_transport_error`), `attempt_id = b39540d4a23f4539a878cae5f569f721`, `chunk_id = b9382f52be8f41778dd77aa06cfda9c9`.
- **Bằng chứng HTTP trong `ledger.sqlite`:**
  - `http_id = 3748`: `kind = metadata`, `status_code = 200` (`13:59:41Z`).
  - `http_id = 3749`: `kind = generation`, `output_tokens = 3072`, `cost_usd = 0.02338816...`, **`status_code = None`, `headers = None`** (`14:00:28Z`).
- **Lý do KHÔNG tự động gỡ chặn:** yêu cầu `POST` sinh câu trả lời lên Groq cloud đã được phát đi trước khi đứt kết nối/transport nên không thể chứng minh phía provider không xử lý hoặc không tính quota; giữ nguyên `manual_blocked: true` và mọi counters theo đúng quy chuẩn `AGENTS.md`.
- **Trạng thái cuối job `resumable-labels-v1`:**
  - `assigned_rows`: **678 / 2.995** (`678 train`, `0 val`, `0 test`; `unknown_rows`: **2.317**).
  - `slot_counts`: `2.181 complete` / `1 deferred_local_http_500` / `1 uncertain` / `6.592 pending`.
  - `counters`: `http = 3.749 / 18.110`, `generation_attempts = 2.188 / 8.805`, `aux_http = 101 / 500`, `output_tokens_reserved = 7.453.696 / 30.136.320`, `modeled_cost_reserved_usd = 51,64341248 / 209,12` (giá mô phỏng trên bảng giá công khai; billed/hardware vẫn `unknown`).
  - Snapshot cuối: `data/responses/resumable-labels-v1/snapshots/c1b3fba13f6e4be9acf529a21825504f` (`label_sha256: f4b819b2b5ac38523f614db2d7102ce5b0315009533d3e03225f33e24aa15fa3`, `manifest_sha256: 722a06a6511f9275b3246284bbb67bc4f391f93ad5843d1bbb33853b67b79c71`).
  - Artifact CLI logs: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-0{73..92}-cli.json`.

---

## 2. Kết quả phần (3) — Gia cố `run_heldout_eval.py` & Gói Kaggle `train678`

1. **Gia cố `scripts/run_heldout_eval.py` + `tests/test_heldout_eval.py` (`10/10` PASS):**
   - Đóng 3 biên kiểm toán quan trọng:
     - `H-F01`: kiểm tra chặt schema `val_lock.json` (`selected_router` thuộc `ALLOWED_ROUTERS`, `selected_tau` hữu hạn trong `[0, 1]` và không phải `bool`).
     - `H-F02`: trong `inspect_split_coverage`, yêu cầu mọi dòng `assigned` phải có đủ boolean hợp lệ `correct_local/flash/pro` (đếm riêng `inconsistent_assigned_rows`) và báo `orphan_label_ids_count` nếu có ID ngoài dataset.
     - `H-F03`: bảo vệ tính toán `B_star_oracle` không im lặng fallback khi thiếu `correct_*` (trả `None`).
   - Kiểm chứng thực tế `--mode check` trên snapshot cuối `c1b3fba1...` (`train678`): `orphan_label_ids_count = 0`, `inconsistent_assigned_rows = 0`, `train = 678/2.008`, `val = 0/493`, `test = 0/494`, `val_ready = false`, `test_ready = false`, `status = LABELS_INCOMPLETE`, exit `2`.
2. **Gói upload Kaggle R4 PhoBERT mới (`data/processed/audits/2026-12-13/kaggle-bundle-train678/`):**
   - Xuất sạch từ snapshot `c1b3fba1...`: `questions_all.jsonl` (`2.995` câu / `2.932` nhóm, `sha256: 6f1e3e72...`) và `train_labels_diagnostic.jsonl` (**678 nhãn `train`** / `656` nhóm: `math_vi 131`, `vigsm8k 201`, `vimathqa 229`, `vnhsge 117`; `0: 365 / 1: 305 / 2: 6 / 3: 2`; `sha256: 37c1bf24...`), `val_labels_present = 0`, `test_labels_present = 0`, `manifest_sha256 = 1b097ff39b34...` (bản `kaggle-bundle-train550` giữ nguyên làm mốc trước `/goal`).

---

## 3. Kiểm chứng & giới hạn

- **Targeted pytest (18 suites):** **412 passed in 10.88s** (0 gọi LLM API thật, 0 dữ liệu `val`/`test`).
- **Repo readiness & Docs:** `python -m scripts.check_repo_readiness --json` **`PASS`** (`489` file tracked, `0` secret finding); `git diff --check` PASS; `tests/test_documentation_layout.py` **16/17 PASS** (0 link hỏng trong `README.md`, `docs/**/*.md` và 2 notebook mới; chỉ còn 1 link lịch sử ngày 08/12 có sẵn trong `notebooks/48_continuous_full_labels.ipynb`).
- **Task nền:** `0` background task đang chạy.
- **Giới hạn:**
  - `free-plan-20261212.json` hết hạn lúc `2026-12-13T21:50:00+07:00` (còn ~48 phút) và job hiện ở `manual_blocked: true` tại `math-intermediate_algebra-517/flash` (cloud `POST` `status_code=None`).
  - Đánh giá thực trên `val`/`test`, trọng số R4 PhoBERT Kaggle, review tay 30/20 câu, video demo và PDF báo cáo hoàn chỉnh vẫn ở trạng thái `TODO`.

---

## 4. Bước tiếp theo

1. **Cho `LABEL-01` (phiên tiếp theo):** (i) quyết định hướng đối soát/ghi nhận audited disposition cho 1 slot cloud `uncertain` `math-intermediate_algebra-517/flash` (`attempt b39540d4...`, `http_id=3749`, `status_code=None`) mà không reset counters; (ii) làm mới Free-plan evidence (sau `21:50+07` ngày 13/12/2026) trước khi chạy tiếp từ **chunk 93**.
2. **Cho Git/PR:** review/merge **PR #14** (`https://github.com/Thanh-xyz/pear/pull/14`), rồi đóng gói nhánh `feat/week8-offline-prep-and-chunks-67` thành PR #15 khi người dùng yêu cầu.
3. **Cho R4 & Held-out:** tải `data/processed/audits/2026-12-13/kaggle-bundle-train678/` lên Kaggle GPU (chẩn đoán `train678`) hoặc chờ phủ đủ nhãn `val`/`test` để chạy `scripts/run_heldout_eval.py --mode val` và `--mode test --confirm-test-once`.
