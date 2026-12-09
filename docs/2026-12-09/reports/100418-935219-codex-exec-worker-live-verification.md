# Xác minh live backend `codex_exec` và kiểm toán `LABEL-01` chunk 18

- **Run ID:** `100418-935219-codex-exec-worker-live-verification`
- **Ngày (VN):** 2026-12-09 (`Asia/Ho_Chi_Minh`)
- **Trạng thái phạm vi:** **DONE cho backend `codex_exec` + `math_reviewer` chunk 18; PARTIAL cho `qa_reviewer` 3-file audit (timeout 180s) & GitHub push (chờ `gh auth login`)**
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Report trước](093739-752646-antigravity-worker-coordination.md)

## 1. Bối cảnh và hạ tầng đã cài đặt

- Phiên `antigravity-cli` chạy trong Snap (`HOME=/home/thanh/snap/antigravity-cli/common`) nên không đọc được thư mục ẩn `/home/thanh/.nvm` hay `/home/thanh/.local`.
- Đã cài đặt 2 binary chính thức vào `$HOME/local/bin` (sẵn trong `PATH` của mọi phiên `agy` về sau, không đụng cài đặt trên máy host):
  - `gh version 2.106.1 (2026-12-04)` tại `$HOME/local/bin/gh`
  - `codex-cli 0.175.0` (Linux x86_64 musl) tại `$HOME/local/bin/codex`
- Đã nâng cấp `src/worker_orchestrator.py` và `scripts/run_worker.py` thêm backend `codex_exec` (`--backend auto` tự ưu tiên `codex exec` với `CODEX_HOME/config.toml` tạm `0600` tự xóa ngay khi kết thúc, `approval_policy = "never"`, `model_reasoning_effort = "medium"`, `code_mode = false`).

## 2. Kết quả chạy live worker thật qua `codex_exec` (`gpt-6.1-sol`)

| Task ID | Role | Chế độ | Trạng thái | Thời gian | Usage (input / output) | Ghi chú / Artifact |
|---|---|---|---|---|---|---|
| `SMOKE-CODEX-01` | `qa_reviewer` | `read_only` | **completed (PASS)** | 19,495s | 20.490 / 30 (reasoning/total: `null`) | Trả đúng `SMOKE_OK`, 0 secret lộ (`data/processed/audits/2026-12-09/worker-smoke-01/`) |
| `LABEL01-REVIEWED018-MATH-V2` | `math_reviewer` | `read_only` | **completed (WARN)** | 86,291s | 16.917 / 2.243 (reasoning/total: `null`) | Xác nhận phân bố nhãn `0:116 / 1:107 / 2:2 / 3:1 / unknown:2.769` (tổng 2.995; 226 gán nhãn), `48 findings / 41 IDs`, pin `label_sha256` & `manifest_sha256`, ưu tiên rà 3 mẫu nhãn 2/3 trước (`data/processed/audits/2026-12-09/worker-dispatch-03/workers/LABEL01-REVIEWED018-MATH-V2/`) |
| `LABEL01-CHUNK18-QA-V3/V4` | `qa_reviewer` | `read_only` | **failed (Timeout 180s)** | 180,24s | `null` | V3 gặp `Too many pending requests` khi chạy song song; V4 (chạy đơn, nạp 3 file lớn) vượt 180s. Cần tách nhỏ phạm vi 1–2 file hoặc tăng `--timeout 300`. |

## 3. Kiểm chứng offline

- `python3 -m unittest -v tests/test_worker_orchestrator.py`: **9/9 PASS** trong `0,015s` (gồm test mới cho `codex_exec` backend và ephemeral `config.toml`).
- `python3 -m scripts.check_agents`: **PASS | agents=8 | concurrency=3 | static check only**.
- `python3 scripts/run_worker.py --check-config`: `api_key_loaded: true`, `resolved_backend: codex_exec`, header nhạy cảm được che `[REDACTED]`.
- `git diff --check`: **PASS**.

## 4. Giới hạn và bước tiếp theo

- **GitHub push/merge:** `gh 2.106.1` đã sẵn sàng nhưng chưa đăng nhập (`gh auth status` báo chưa login). Người dùng chỉ cần chạy `gh auth login` (hoặc push từ terminal host) để đẩy và merge nhánh `codex/antigravity-worker-and-label-handoff` vào `main`.
- **LABEL-01/FULL-DATASET:** Giữ nguyên trạng thái `LABELS_INCOMPLETE` (`226/2.995` nhãn, `8.247` pending slots); không có lời gọi API thu nhãn hay thay đổi dữ liệu nào trong đợt này.
- **Khuyến nghị vận hành worker:** giữ prompt mỗi worker gọn (1–2 file mục tiêu/task, `--timeout 180–300`) và giới hạn 1–2 worker đồng thời với `api.xingchiapi.com` để tránh `Too many pending requests`.
