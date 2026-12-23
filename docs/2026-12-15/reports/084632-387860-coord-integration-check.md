# Kiểm tích hợp điều phối HMS ↔ worker OpenCode — 15/12/2026

Run: `084632-387860-coord-integration-check` · Người thực hiện: `hms-coordinator` (DeepSeek HMS)
Phạm vi: chỉ kiểm, **không sửa code, không đổi dữ liệu/nhãn, không gọi API model bài toán**.

## 1. Kết luận ngắn

Luồng điều phối **chạy thật được E2E 3 worker song song** và hợp đồng JSON **khớp schema**. Còn **3 lỗ hổng
hợp đồng** chưa bịt: brief không yêu cầu worker ghi `result.json`, validator không đối chiếu quyền ghi của vai
trò, và tài liệu Antigravity còn mô tả `codex exec` như đường chính.

## 2. Bằng chứng đã kiểm (chạy thật trong phiên)

| Hạng mục | Lệnh / cách kiểm | Kết quả |
|---|---|---|
| Agent nạp đúng | `opencode debug agents` | `hms-coordinator` primary + `hms/deepseek-v4.1-flash-free`; 8 subagent `codex/gpt-6.3-astra`, `qa_reviewer` `#high` |
| Prompt vai trò nạp | `opencode debug agents` (trường `system`) | coordinator 5.239 ký tự; `qa_reviewer` 806; `data_engineer` 781 |
| Quyền thực thi | `opencode debug agents` (`permissions`) | deny `read *.env`, `*.env.*`, `.secrets/*`, `shell git push/reset/clean`; coordinator thêm `allow subagent`, `allow skill` |
| Spawn 3 subagent song song | 3 lần gọi subagent trong cùng một lượt | 3/3 trả JSON, chạy chồng lấn thật, không lỗi |
| Schema kết quả | `worker_brief.py --validate` trên 3 JSON | PASS 3/3 (sau khi coordinator dán lại JSON; xem lỗ hổng H1) |
| Gộp kết quả | `worker_brief.py --summarize /tmp/smoke` | `completed=3`, không xung đột ghi file, `ready_to_integrate=true` |
| Định tuyến offline | `run_worker.py --route` (3 câu khác nhau) | đúng vai trò + tự ghép `qa_reviewer` stage 2 |
| Catalog / config | `run_worker.py --catalog`, `--check-config` | 8 vai trò; key-loaded true, `resolved_backend=codex_exec` (không gọi mạng) |
| Sinh brief | `worker_brief.py --task-id ... --out` | có bảng hash, mô tả vai trò, phạm vi ghi, tiêu chí, schema JSON |
| Test | `pytest tests/test_worker_brief.py -q` | **30 passed / 0,04s**; nhóm worker+brief trong full suite **53 passed** |
| Whitespace | `git diff --check` | sạch |

Bằng chứng chéo đáng chú ý: `notebook_analyst` báo hash `ee75779c39ac…` cho notebook 48; coordinator chạy
`sha256sum` độc lập ra đúng hash đó → worker thực sự chạy lệnh, không bịa.

## 3. Lỗ hổng phát hiện

### H1 — Brief không yêu cầu worker ghi `result.json` (nặng nhất)

`--summarize` quét `workers/<task_id>/result.json`, nhưng `build_brief` chỉ nói "artifact/report dài ghi vào..."
(`grep result.json src/worker_brief.py` chỉ khớp 1 dòng comment ở `src/worker_brief.py:465`). Hệ quả thực đo:
3/3 worker trả JSON trong chat và **không ghi file nào**; `--summarize` chỉ chạy được vì coordinator tự dán JSON
vào `/tmp/smoke`. Trong điều kiện thật, bước kiểm phụ thuộc việc coordinator copy tay — đúng thứ luồng này muốn
tránh.

Đề xuất: thêm 1 dòng vào brief: ghi kết quả vào `<artifact_dir>/result.json` (đúng object JSON), rồi mới trả lời.
Test: brief sinh ra phải chứa chuỗi `result.json`.

### H2 — Validator không đối chiếu quyền ghi của vai trò

Thử một JSON `role=qa_reviewer` (read-only) khai `files_changed=["src/collection_ledger.py","docs/README.md"]`:
`--validate` trả **PASS**. Lý do: `validate_result` chỉ chặn đường dẫn tracking (`SHARED_TRACKING` +
`TRACKING_PREFIXES`), không dùng `ROLE_MODE`/`ROLE_WRITE_SCOPE` đã có sẵn trong chính module, và `docs/README.md`
không nằm trong danh sách tracking (dù `AGENTS.md` coi nó là index do coordinator giữ).

Đề xuất: thêm luật — vai trò `read_only` mà `files_changed` khác rỗng → FAIL; vai trò writer mà file nằm ngoài
`ROLE_WRITE_SCOPE[role]` → FAIL. Test hồi quy cho cả hai nhánh.

### H3 — Tài liệu Antigravity lệch hướng hiện hành

`.agents/skills/codex-worker-dispatch/SKILL.md` vẫn mô tả `scripts/run_worker.py` + `codex exec` là đường chính
(dòng 4, 32, 44-60), dùng `python3`; trong khi `docs/templates/plans/hms-worker-flow.md` ghi rõ `codex exec` đang
lỗi trên máy này và OpenCode subagent là đường chính. Hai tài liệu mâu thuẫn → một phiên sau dễ chạy lại đường hỏng.

Đề xuất: thêm khối cảnh báo đầu SKILL.md trỏ sang `hms-worker-flow.md`, giữ phần `run_worker.py` như đường dự phòng.

## 4. Ghi nhận nhỏ (không chặn)

- `MAX_WORKERS = 3` được khai báo trong `src/worker_brief.py:28` nhưng **không nơi nào enforce** (chỉ là hằng số);
  giới hạn 3 hiện dựa vào kỷ luật của coordinator, không phải mã.
- `--summarize` in "Tất cả kết quả đạt hợp đồng; có thể tích hợp…" kể cả khi có dòng `verdict=WARN`. Câu này nói
  về **schema**, dễ bị đọc thành "mọi việc PASS".
- Hai nguồn định nghĩa vai trò: `.codex/agents/*.toml` (cho `run_worker.py`, `worker_brief.py`) và
  `.opencode/agents/*.md` (cho OpenCode). Nội dung hiện khớp, nhưng sửa một bên sẽ lệch bên kia.
- Cấu hình toàn cục `~/.config/opencode/opencode.json` đặt model mặc định ngoài repo và chứa key dạng văn bản;
  repo vẫn chạy đúng nhờ `model` + `default_agent` trong `.opencode/opencode.json`. Không in giá trị key.

## 5. Giới hạn của lần kiểm

- Smoke test dùng nhiệm vụ 1 lệnh; **chưa** kiểm một việc thật có sửa nhiều file + vòng review writer→qa.
- Chưa kiểm hành vi khi worker trả JSON sai/không trả JSON trong OpenCode thật (đã kiểm giả lập bằng file sai schema:
  `--validate` bắt đúng 5 lỗi, exit 1).
- Chưa kiểm `--backend http`; `resolved_backend=codex_exec` chỉ là cấu hình, chưa gọi mạng.
- Chưa đo chi phí token riêng của lần kiểm này; phiên hiện tại đã vượt ~500k input.

## 6. Việc đề xuất làm tiếp

1. Bịt H1 + H2 trong `src/worker_brief.py` kèm test hồi quy (1 worker writer + 1 reviewer read-only).
2. Sửa lệch H3 bằng khối cảnh báo trong SKILL.md (coordinator tự làm, 1 file, sửa tài liệu).
3. Sau đó chạy lại E2E một việc thật 2 worker để xác nhận `--summarize` đọc được `result.json` do worker ghi.
