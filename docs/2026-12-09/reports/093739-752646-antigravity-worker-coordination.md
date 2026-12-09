# Thiết lập điều phối Antigravity CLI Coordinator + External Codex-API Workers

- **Run ID:** `093739-752646-antigravity-worker-coordination`
- **Ngày (VN):** 2026-12-09 (`Asia/Ho_Chi_Minh`)
- **Trạng thái phạm vi:** **DONE offline** (triển khai, bảo mật cấu hình và kiểm chứng offline đạt; **chưa chạy smoke-test live API**)
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Bộ agent](../../AGENT_TEAM.md)

## 1. Mục tiêu và phạm vi

Thiết lập cơ chế điều phối bền vững qua các phiên Antigravity CLI (`agy`):
1. Chuyển toàn bộ cấu hình/token worker người dùng dán tạm trong `.env.example` sang `.env` (tiền tố riêng `WORKER_*`, gitignored) và dọn sạch `.env.example`.
2. Xây dựng runner Python chuẩn (không phụ thuộc gói ngoài) cho phép Antigravity CLI làm Coordinator và điều phối tối đa 3 worker song song gọi trực tiếp OpenAI-compatible `responses` API bằng 8 vai trò hiện có trong `.codex/agents/`.
3. Bổ sung định tuyến tự động từ ngôn ngữ tự nhiên (`--route`, `--catalog`) và Workspace Skill `.agents/skills/codex-worker-dispatch/SKILL.md` + quy tắc ngắn trong `AGENTS.md` để mọi phiên `agy` sau tự nhận diện vai trò/skill mà không cần hướng dẫn lại.
4. Giữ tách biệt hoàn toàn cấu hình worker với 3 tầng model của bài toán NLP (Local / Flash / Pro).

## 2. File đã tạo và cập nhật

- `.env` *(gitignored, local only)*: thêm 8 biến `WORKER_*` tách riêng khỏi biến của pipeline NLP.
- `.env.example`: xóa token thật và block TOML, chỉ giữ placeholder rỗng cho các biến `WORKER_*`.
- `src/worker_orchestrator.py`: cấu hình `WorkerConfig` có che secret, khám phá 8 role trong `.codex/agents/` và skill trong `.agents/skills/`, bộ định tuyến ngôn ngữ tự nhiên `route_request`, lớp chặn đường dẫn/secret `PathGuard`, `WorkerToolbox` (read-only & writer có ép `allowed_write_paths` + allowlist lệnh kiểm tra), và `run_worker_task` hỗ trợ `responses` / `chat_completions` API kèm xuất artifact có che secret.
- `scripts/run_worker.py`: CLI hỗ trợ `--catalog`, `--check-config`, `--route`, và chạy worker theo hợp đồng task.
- `tests/test_worker_orchestrator.py`: 8 unit test offline/mock kiểm cấu hình, che secret, `PathGuard`, allowlist lệnh, auto-routing, vòng lặp tool-calling Responses API và ép cứng read-only cho reviewer.
- `.agents/skills/codex-worker-dispatch/SKILL.md`: Workspace Skill tự động phát hiện ở mọi phiên `agy` mới.
- `AGENTS.md`: bổ sung mục điều phối tự động bằng Antigravity CLI (`agy`).

## 3. Kiểm chứng đã thực chạy (offline)

- `python3 -m unittest -v tests/test_worker_orchestrator.py`: **8/8 PASS** trong `0.021s` (mock transport, 0 lời gọi mạng thật).
- `python3 scripts/run_worker.py --check-config`: `api_key_loaded: true`, `wire_api: responses`, header nhạy cảm được che `[REDACTED]`, exit 0.
- `python3 scripts/run_worker.py --catalog`: phát hiện đủ **8 role** trong `.codex/agents/` và **1 workspace skill** (`codex-worker-dispatch`).
- `python3 scripts/run_worker.py --route "Kiểm tra bug parser, sửa router, cập nhật biểu đồ notebook rồi viết báo cáo"`: tự định tuyến thành pipeline 3 stage (`model_engineer` → `notebook_analyst` + `qa_reviewer` → `report_writer`) kèm skill `codex-worker-dispatch`.
- `python3 -m scripts.check_agents`: **PASS | agents=8 | concurrency=3 | static check only**.
- `git diff --check`: **PASS** (0 lỗi whitespace/conflict).

## 4. Giới hạn và phần chưa xác minh

- **Chưa chạy live API smoke-test** tới endpoint `WORKER_BASE_URL` trong đợt này (chỉ kiểm cấu hình đã nạp và chạy mock offline).
- Không thay đổi tiến độ hay dữ liệu của `LABEL-01/FULL-DATASET` và các tuần 01–08; các checklist tuần giữ nguyên.
- Khuyến nghị người dùng rotate/thu hồi key nếu token từng xuất hiện trong `.env.example` đã từng bị lộ bên ngoài.

## 5. Bước tiếp và trạng thái Git

- **Bước tiếp:** Nếu muốn xác minh kết nối thực tới provider worker, chạy 1 lệnh smoke-test read-only tối giản qua `scripts/run_worker.py`; tiếp tục ưu tiên dự án trong [next-steps.md](../../templates/next-steps.md).
- **Git:** Chỉ thay đổi local; chưa stage/commit/push/merge.
