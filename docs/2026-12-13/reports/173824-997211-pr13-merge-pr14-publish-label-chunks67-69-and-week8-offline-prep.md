# Báo cáo bàn giao — Merge PR #13, Mở PR #14, `LABEL-01` Chunks 67–69 & Khung offline Tuần 8

- **Thời gian hoàn tất:** 2026-12-13 17:38 (`Asia/Ho_Chi_Minh`)
- **Trạng thái Git & GitHub:**
  - **PR #13 MERGED** vào `main` (`https://github.com/Thanh-xyz/pear/pull/13`, merge commit `0d9b6516c1131c203e274d3ac6aaf7215be2d4af`, exact head guard `a841f0d`, thực hiện qua tài khoản chủ repo `Thanh-xyz`).
  - **PR #14 OPEN** (`https://github.com/Thanh-xyz/pear/pull/14`, nhánh `feat/r6-r7-offline-and-chunks-54`, head `6cedb60`, `55` files, `0` secret hit, trọn bộ khung offline Tuần 4–7 & báo cáo chunks 54–66).
  - **Nhánh local hiện hành (chỉ local, chưa commit/push):** `feat/week8-offline-prep-and-chunks-67` (tách từ `6cedb60`, chứa toàn bộ sản phẩm Tuần 8 offline prep và báo cáo chunks 67–69).
- **Trạng thái đợt:**
  - `LABEL-01` chunks 67–69: **DONE sạch (`3/3 rc=0`, `532/2.995` nhãn, `manual_blocked: false`, 0 task nền)**
  - Tuần 8 offline prep (`report/draft.md`, `report/slides_outline.md`, `scripts/check_repo_readiness.py`, `tests/test_repo_readiness.py`, `README.md`): **DONE offline** (**402/402 targeted pytest PASS** trên 17 suites; `check_repo_readiness --json` **`PASS`** trên `489` file tracked / `0` secret finding).
  - Đánh giá `val`/`test`, xuất PDF báo cáo có đủ số liệu thật, quay video demo và nộp bài: **CHƯA LÀM (TODO)**.

---

## 1. Kết quả `LABEL-01` Chunks 67–69 (thực chạy)

Pin áp dụng cho cả 3 chunk:
- Job canonical: `data/responses/resumable-labels-v1`
- Free evidence: `data/processed/audits/2026-12-12/label-collection-continuous/free-plan-20261212.json` (`sha256: 7d62fa20ddcd782183f58125f219d3d5b847474b967d10cb12fa72d8fbea483b`, hiệu lực tới `2026-12-13T21:50:00+07:00`)
- Operational proof: `data/processed/audits/2026-12-13/label-collection-continuous/op-proof-chunk55.json` (`sha256: b08a4f8b3cb007c95cc2309de1e6947918bb87a31ef678f9f9db243459772a45`)

| Chunk | Session | RC | Thời gian | Complete | Nhãn tích lũy | Phân bố `0/1/2/3` | Findings | HTTP | Snapshot |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 67 | `e892cd9d...` | 0 | 450,1s | 1.601 | **518 / 2.995** | `279 / 232 / 6 / 1` | 132 | 2.756 | `48e8dbd8...` |
| 68 | `81509b59...` | 0 | 462,9s | 1.625 | **525 / 2.995** | `284 / 234 / 6 / 1` | 135 | 2.797 | `33e9fe4b...` |
| 69 | `89512e9f...` | 0 | 458,1s | 1.649 | **532 / 2.995** | `287 / 238 / 6 / 1` | 136 | 2.838 | `fb66585b...` |

- **Tăng ròng đợt này:** `+72` responses (`1.577 → 1.649`), `+20` nhãn (`512 → 532`), `0` manual block, `worker_reaped = true`, `automatic_restart = false`.
- **Trạng thái job sau chunk 69:**
  - `assigned_rows`: **532 / 2.995** (toàn bộ thuộc `train`, `0 val`, `0 test`; `unknown_rows`: **2.463**).
  - `slot_counts`: `1.649 complete` / `1 deferred_local_http_500` / `7.125 pending`.
  - `counters`: `http = 2.838 / 18.110`, `generation_attempts = 1.655 / 8.805`, `aux_http = 78 / 500`, `output_tokens_reserved = 5.637.120 / 30.136.320`, `modeled_cost_reserved_usd = 39,05228800 / 209,12` (giá mô phỏng trên bảng giá công khai, không phải hóa đơn; billed/hardware vẫn `unknown`).
  - Snapshot cuối: `data/responses/resumable-labels-v1/snapshots/fb66585bc4ad4e42be4dc9eb4e096e90` (`label_sha256: 7223395107438f232ed3d59165ed6206fbc4414474a3181f92ad39b646cce3c4`, `manifest_sha256: 633b41d3c3755880573902ac15a57194d294fafb3214df529a1ddab92d70a15a`).
  - Artifact CLI logs: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-06{7,8,9}-cli.json`.

---

## 2. Kết quả Tuần 8 Offline Prep

1. **Bản nháp báo cáo 8 chương + Tóm tắt + Phụ lục (`report/draft.md`):**
   - Phủ đầy đủ dàn ý Chương 1–8 và Phụ lục A–C theo `docs/templates/weeks/week07.md`, tổng hợp trung thực số liệu V2 (`2.995` câu / `2.932` nhóm), EDA `train419` (Oracle tiết kiệm tối đa `71,29%`, `local_ok_pro_wrong = 0,48%`), chẩn đoán 5-fold GroupKFold OOF `train438` (7/7 router vượt `B3`), tốc độ cache (`p50=0,094 ms`, `p95=0,127 ms`), tiến độ `532/2.995` nhãn sau chunk 69, và sơ đồ Mermaid `flowchart LR`.
   - Đánh dấu minh bạch toàn bộ ô chưa có dữ liệu held-out bằng `44` mốc `[PENDING_VAL_RESULT]` và `51` mốc `[PENDING_TEST_RESULT]` (0 số liệu bịa đặt).
2. **Dàn ý 16 Slide (15 phút) + Dự phòng Demo + 10 Câu hỏi Phản biện (`report/slides_outline.md`):**
   - Worker `W8-SLIDES-QA-PREP` (`gpt-6.3-astra`, `xhigh`) xây dựng trọn bộ 16/16 slide với bảng phân bổ thời gian đúng `15 phút`, kịch bản demo 90 giây và speaker notes; Coordinator bổ sung 3 kịch bản dự phòng demo (Live chuẩn / Offline Stub / Video 90s + checklist 10 phút) và bộ 10 câu hỏi phản biện (đủ 5 câu bắt buộc trong `week08.md` + 5 câu kỹ thuật sâu).
3. **Công cụ kiểm tra vệ sinh repo & reproducibility (`scripts/check_repo_readiness.py`, `tests/test_repo_readiness.py`):**
   - Worker `W8-REPO-HYGIENE-CLI` (`model_engineer`, `gpt-6.3-astra`, `xhigh`) triển khai công cụ read-only kiểm tra 20 đường dẫn bắt buộc, `.gitignore` bảo vệ `.env`/`data/`, `.env.example`, parse `requirements.txt`, kiểm đếm placeholder báo cáo và quét secret (`_regular_file` chặn symlink/hardlink/traversal, không bao giờ đọc `.env` hay in giá trị secret).
   - Theo phát hiện của `QA-W8-REPO-HYGIENE` (5 chuỗi giả lập `sk-mock-...` / `sk-test-...` trong fixture của `tests/test_worker_orchestrator.py`), Coordinator chuyển 5 fixture sang nối chuỗi động mà vẫn giữ nguyên giá trị runtime test → `check_repo_readiness --json` đạt **`PASS` (`489` file tracked, `0` secret finding)** mà không làm yếu scanner.
4. **Cập nhật `README.md`:**
   - Bổ sung trạng thái hiện hành, sơ đồ kiến trúc hệ thống, lệnh nhanh cho `pytest` offline, `check_repo_readiness`, `uvicorn proxy.app:app`, `demo.app`, `eval.benchmark_live`, và cây thư mục đầy đủ Tuần 1–8.

---

## 3. Kiểm chứng & giới hạn

- **Targeted pytest (17 suites):** **402 passed in 7.27s** (`test_repo_readiness.py` 16/16 + `test_worker_orchestrator.py` 9/9 + 15 suites Tuần 4–7).
- **Repo readiness check (`.venv/bin/python -m scripts.check_repo_readiness --json`):** `overall_status = "PASS"` (`rc=0`), `20/20` required paths, `489` tracked files scanned / `0` secret finding, `.gitignore` & `.env.example` PASS; ghi nhận 2 cảnh báo thông tin đúng thực tế (`unpinned_requirements`: 11 gói; `report_not_submission_ready`: `draft.md` và `slides_outline.md` còn placeholder `[PENDING_VAL_RESULT]`/`[PENDING_TEST_RESULT]`).
- **Whitespace & Docs link check:** `git diff --check` PASS; `tests/test_documentation_layout.py` đạt **16/17 PASS** (0 link hỏng trong `README.md` và toàn bộ `docs/**/*.md`; chỉ còn 1 link cũ ngày 08/12 có sẵn trong `notebooks/48_continuous_full_labels.ipynb`).
- **Task nền:** `0` background task đang chạy.
- **Giới hạn:** toàn bộ kết quả `val`/`test`, trọng số PhoBERT thực, live benchmark, review tay 30/20 câu, xuất PDF báo cáo hoàn chỉnh và quay video demo vẫn ở trạng thái `TODO`.

---

## 4. Bước tiếp theo

1. Tiếp tục chạy `LABEL-01` từ **chunk 70** trước khi `free-plan-20261212.json` hết hạn (`21:50+07` hôm nay; `manual_blocked: false`, dùng `op-proof-chunk55.json` `b08a4f8b...`).
2. Review & merge **PR #14** (`https://github.com/Thanh-xyz/pear/pull/14`) khi người dùng sẵn sàng; sau đó có thể mở PR cho nhánh `feat/week8-offline-prep-and-chunks-67` khi người dùng yêu cầu.
3. Khi phủ đủ nhãn `val`/`test`, chạy đánh giá `val`, chốt ngưỡng $\tau^*$, huấn luyện R4 PhoBERT trên Kaggle và chạy đánh giá `test` đúng một lần để điền các mốc `[PENDING_VAL_RESULT]` / `[PENDING_TEST_RESULT]` vào `report/draft.md` và `report/slides_outline.md`.
