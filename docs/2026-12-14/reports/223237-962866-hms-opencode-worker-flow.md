# Luồng điều phối OpenCode: DeepSeek HMS → worker Codex

- **Thời gian hoàn tất:** 2026-12-14 22:32 (`Asia/Ho_Chi_Minh`)
- **Run ID:** `223237-962866-hms-opencode-worker-flow`
- **Trạng thái phạm vi:** **DONE scoped** cho hạ tầng điều phối (cấu hình, brief, hợp đồng kết quả, kiểm E2E).
  Chưa thay đổi dữ liệu, nhãn hay model của bài toán NLP.
- **Liên kết chung:** [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) ·
  [Luồng chi tiết](../../templates/plans/hms-worker-flow.md) · [Report trước](204126-755003-deepseek-coordinator.md)

## 1. Mục tiêu

Thiết kế luồng để **DeepSeek HMS (100 triệu token miễn phí) làm điều phối**, tóm tắt dễ hiểu cho người đọc,
chọn và giao việc cho worker chuyên môn; **worker chạy Codex** tự đọc file, tự kiểm và chỉ trả báo cáo gọn,
nhờ đó quota điều phối không bị đốt bởi nội dung dài.

## 2. Kiến trúc đã dựng

| Thành phần | File | Model | Vai trò |
|---|---|---|---|
| Coordinator | `.opencode/agents/hms-coordinator.md` | `hms/deepseek-v4.1-flash-free` | Hiểu yêu cầu, chọn việc, soạn brief, kiểm kết quả, viết tóm tắt, là writer duy nhất của tracking |
| 8 worker | `.opencode/agents/{source_curator,data_engineer,math_reviewer,notebook_analyst,model_engineer,qa_reviewer,research_reader,report_writer}.md` | `codex/gpt-6.3-astra#medium` (`qa_reviewer` `#high`) | Chuyên môn theo ownership trong `docs/AGENT_TEAM.md` |
| Hợp đồng worker | `.opencode/worker-contract.md` | — | Thứ tự đọc, ranh giới ghi, schema JSON trả về, quy tắc tiết kiệm token |
| Brief + kiểm kết quả | `src/worker_brief.py`, `scripts/worker_brief.py` | — | Sinh brief có hash, validate JSON, gộp kết quả, phát hiện xung đột/thiếu |
| Cấu hình project | `.opencode/opencode.json` | — | `default_agent: hms-coordinator`, chặn đọc `.env`/`.secrets`, chặn `git push/reset/clean` |

Cơ chế tiết kiệm: mọi nội dung dài đi vào artifact `data/processed/audits/<ngày>/<run-id>/workers/<task_id>/`;
coordinator chỉ nhận một object JSON với `summary_vi` ≤700 ký tự và `proposal_vi` ≤1000 ký tự.

## 3. Kiểm chứng đã thực chạy

| Kiểm | Lệnh | Kết quả |
|---|---|---|
| Cấu hình nạp đúng | `opencode debug agents` | `hms-coordinator` là primary `hms`; 8 subagent `codex` đúng tên |
| Default agent | `opencode debug config` | `default_agent: hms-coordinator` ở lớp project |
| Brief sinh đúng | `scripts/worker_brief.py --task-id T-E2E ...` | 3.087 bytes, có hash `80fb14b5…`, không nhúng thân file |
| Unit test hợp đồng | `.venv/bin/python -m pytest tests/test_worker_brief.py -q` | **28 passed** |
| Test cấu hình agent cũ | `pytest tests/test_agent_config.py tests/test_documentation_layout.py` | PASS sau khi sửa link notebook |
| Static team check | `.venv/bin/python -m scripts.check_agents` | PASS, agents=8, concurrency=3, không gọi model |
| E2E thật | `opencode run --agent qa_reviewer` với brief `T-E2E` | Worker Codex đọc hash, chạy `sha256sum`, trả JSON đúng 11 trường |
| Validate kết quả | `scripts/worker_brief.py --validate .../result.json` | `PASS: kết quả worker đúng hợp đồng` |
| Gộp kết quả | `scripts/worker_brief.py --summarize ...` | 1 worker, WARN, sẵn sàng tích hợp |
| Toàn bộ suite | `.venv/bin/python -m pytest -q` | **1.977 passed / 3 skipped / 1 failed** |

Suite có 1 FAIL **từ trước, không thuộc đợt này**:
`tests/test_next_run_launcher.py::test_real_packet_readonly_verifies_without_creating_namespace` —
packet-v4 local thật báo *Receipt/raw inventory changed; reconcile instead of resetting namespace*
(`src/response_budget_next.py:260`). File packet đó không bị đợt này sửa (`git status` sạch với
`src/response_budget_next.py`); cần đối soát receipt/raw riêng, không reset namespace.

Artifact E2E: `data/processed/audits/2026-12-14/223000-hms-worker-flow-e2e/workers/T-E2E/result.json`
(sha256 `4b424cd2…`). Worker dùng 151 input token mới + 18.944 cache đọc cho lượt cuối.

## 4. Kết quả đáng chú ý từ worker

`qa_reviewer` phát hiện `scripts/worker_brief.py` đặt `sys.path.insert` ở cấp module, gây tác dụng phụ khi
import wrapper (rủi ro LOW, bằng chứng bằng `runpy`). Đề xuất đã được áp dụng: chuyển phần nạp `main` vào hàm,
kiểm lại `sys.path unchanged on import: True`.

Ngoài ra notebook `48_continuous_full_labels.ipynb` trỏ tới report không tồn tại
(`135646-587208-continuous-full-labels.md`); đã sửa về report có thật
`133752-495347-label-collection-continuation.md`. Test link tài liệu đã PASS lại.

## 5. Lỗi gặp phải và cách xử lý

- `codex exec` (backend của `scripts/run_worker.py`) lỗi 4/4 lượt: cảnh báo *Untrusted project-local configuration*
  và `codex_models_manager` timeout khi tải catalog. Kết luận: **không dùng đường này**; OpenCode gọi thẳng
  provider qua cấu hình `codex` đã có key và chạy ổn.
- Provider Codex có lúc trả `503 Service temporarily unavailable`; OpenCode tự retry và lượt chạy vẫn hoàn tất.
- Lượt E2E đầu thất bại vì chạy ở `/tmp/opencode` — OpenCode không thấy `.opencode/` của project. Ghi chú:
  phải chạy trong thư mục repo.

## 6. Giới hạn

- Mới kiểm **1 worker thật**; chưa chạy 3 worker song song thật trong một lượt.
- Chưa đo độ ổn định của DeepSeek HMS trong phiên dài (nhiều lượt điều phối liên tiếp).
- Chưa đo token tiêu thụ của coordinator trên một công việc thực (ước tính chưa có bằng chứng).
- Coordinator và reviewer vẫn kế thừa quyền phiên; chặn `.env`/`.secrets` là quy tắc cấu hình, không phải sandbox tuyệt đối.
- `scripts/run_worker.py` chưa được sửa để tránh `codex exec`; vẫn giữ cho tương thích.
- Full suite còn 1 FAIL cũ ở `test_next_run_launcher.py` (reconcile receipt/raw packet-v4), không do đợt này.

## 7. File thay đổi

Thêm: `.opencode/opencode.json`, `.opencode/worker-contract.md`, `.opencode/agents/*.md` (9 file),
`src/worker_brief.py`, `scripts/worker_brief.py`, `tests/test_worker_brief.py`,
`docs/templates/plans/hms-worker-flow.md`, report này.

Sửa: `AGENTS.md`, `docs/AGENT_TEAM.md`, `scripts/worker_brief.py` (áp dụng đề xuất worker),
`notebooks/48_continuous_full_labels.ipynb` (link), `docs/templates/progress.md`,
`docs/templates/next-steps.md`, `docs/README.md`, `docs/2026-12-14/README.md`.

## 8. Bước tiếp

1. Chạy một đợt thật với 2–3 worker song song để đo xung đột và độ ổn định.
2. Đo token coordinator/lượt bằng `opencode run --format json` để kiểm ước tính 100M token.
3. Cân nhắc thêm chặn `edit` cấp quyền cho reviewer nếu muốn read-only cứng thay vì quy tắc.
4. Tiếp tục ưu tiên dữ liệu hiện hành `LABEL-01` theo `next-steps.md`.

## 9. Git

Chỉ local. Không stage/commit/push/merge.
