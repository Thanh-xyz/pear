# Luồng điều phối: DeepSeek HMS → worker OpenCode

> Cập nhật 14/12/2026. Đây là luồng vận hành hiện hành khi phiên OpenCode mở tại repo này.
> `scripts/run_worker.py` (đường `codex exec`) vẫn giữ cho tương thích nhưng **không** phải đường chính.

## 1. Vì sao chia vai như vậy

| Thành phần | Model | Ngữ cảnh thực tế | Vai trò |
|---|---|---|---|
| Coordinator | `hms/deepseek-v4.1-flash-free` | ~198k khai báo, ngân sách 100M token | Hiểu yêu cầu, tóm tắt cho người đọc, chọn việc, soạn brief, kiểm kết quả, cập nhật templates |
| Worker chuyên môn | `codex/gpt-6.3-astra#medium` | 200k | Đọc file hộ, sửa code dữ liệu/notebook/prompt, viết report dài |
| Reviewer | `codex/gpt-6.3-astra#high` | 200k | Rà độc lập, không sửa |

Ý tưởng cốt lõi: **chi phí điều phối không phụ thuộc kích thước công việc.** Coordinator chỉ nhận JSON gọn
(≤700 ký tự tóm tắt + ≤1000 ký tự đề xuất mỗi worker). Mọi nội dung dài nằm trong artifact do worker ghi.
Nhờ vậy quota 100M token dùng cho *số lượt điều phối*, không bị đốt bởi nội dung file.

## 2. Sơ đồ luồng

```text
Người dùng
   │  yêu cầu tự nhiên
   ▼
┌──────────────────────────────┐
│ hms-coordinator (DeepSeek)   │
│ 1. đọc 40 dòng progress/next │
│ 2. route_request → vai trò    │
│ 3. worker_brief.py → brief   │
└──────────────┬───────────────┘
               │ brief + hash, tối đa 3 worker song song
     ┌─────────┼─────────┐
     ▼         ▼         ▼
 data_engineer  model_engineer  notebook_analyst   (writer, Codex medium)
     └─────────┼─────────┘
               ▼
          qa_reviewer / math_reviewer   (read-only, Codex high)
               │
               ▼  mỗi worker: artifact dài + 1 JSON gọn
┌──────────────────────────────┐
│ hms-coordinator              │
│ validate → summarize → diff  │
│ cập nhật templates + report  │
└──────────────┬───────────────┘
               ▼
        Tóm tắt dễ hiểu cho người đọc
```

## 3. Cấu hình đã tạo

- `.opencode/opencode.json` — model mặc định `hms/deepseek-v4.1-flash-free`, `default_agent: hms-coordinator`,
  quyền đọc `.env`/`.secrets` bị chặn, chặn `git push/reset/clean`. Không chứa key.
- `.opencode/agents/hms-coordinator.md` — vai trò điều phối, quy tắc tiết kiệm token, writer duy nhất của tracking.
- `.opencode/agents/{8 vai trò}.md` — subagent; mỗi file chỉ khác phần trọng tâm chuyên môn, phần hợp đồng dùng chung.
- `.opencode/worker-contract.md` — hợp đồng giao tiếp dùng chung: thứ tự đọc, ranh giới ghi, schema JSON trả về.
- `src/worker_brief.py` + `scripts/worker_brief.py` — sinh brief có hash và kiểm/gộp kết quả worker.

## 4. Quy trình 5 bước

### Bước 1 — Khảo sát rẻ (coordinator)

```bash
git status --short --branch
head -40 docs/templates/progress.md
head -40 docs/templates/next-steps.md
.venv/bin/python scripts/run_worker.py --route "<yêu cầu>"
```

Không `cat` file lớn, không đọc toàn bộ `progress.md` (hàng chục nghìn ký tự).

### Bước 2 — Soạn brief (coordinator)

```bash
.venv/bin/python scripts/worker_brief.py \
  --task-id T1 --role data_engineer --week week03 \
  --objective "Kiểm và sửa grouped split; thêm test hồi quy" \
  --file src/data_quality.py --file tests/test_data_quality.py \
  --acceptance "pytest tests/test_data_quality.py PASS" \
  --out data/processed/audits/<ngày>/<run-id>/workers/T1/brief.md
```

Brief tự chứa: mô tả vai trò, hash SHA-256 file ngữ cảnh, phạm vi ghi, tiêu chí nghiệm thu, điều cấm,
schema JSON trả về, quy tắc tiết kiệm token. Không dán thân file.

### Bước 3 — Giao việc song song

Tối đa 3 worker. Mỗi worker nhận đúng nội dung `brief.md` của mình. **Từ 15/12/2026 tối: giao bằng supervisor,
không gọi `opencode run` trần và không dùng `worker_retry.sh`:**

```bash
# mỗi task: trả về ngay, supervisor chạy setsid, tự retry 503 có backoff trong CÙNG session
.venv/bin/python scripts/worker_run.py launch --task T31 --agent data_engineer --variant high \
  --brief data/processed/audits/<ngày>/coord-tasks/T31/brief.md
# nối lại session cũ (ví dụ task chết giữa đường): thêm --session ses_xxx
# chờ MỘT lần thay vì hỏi đi hỏi lại (giữ --timeout dưới timeout của tool shell):
.venv/bin/python scripts/worker_status.py --wait T31 T32 T33 --timeout 540
```

Tín hiệu hoàn tất duy nhất là `coord-tasks/<T>/state.json` (ghi atomic, có heartbeat 15 s):
`RUNNING → RETRY_WAIT → … → DONE | FAILED | PROVIDER_DOWN`; DONE kèm `result.json` (khối JSON verdict cuối).
`worker_status.py` báo `STALE` nếu supervisor chết/heartbeat > 120 s. Exit code của `--wait`: 0 tất cả DONE,
1 đã dừng nhưng có FAILED/PROVIDER_DOWN/STALE, 3 hết timeout (gọi lại `--wait`).

**Vì sao đổi (chẩn đoán 15/12/2026 18:45):** (1) `worker_status.py` cũ dò `coord-tasks/<T>/` trong argv của
`opencode run`, nhưng đường dẫn đó chỉ nằm trong redirect `> run.json` của shell — **không bao giờ có trong argv**
→ không bao giờ thấy RUNNING; T31–T33 đang chạy vẫn hiện `NO RESULT`. (2) Chỉ đọc `run.json`, bỏ qua `run1..run27.json`
do daemon tạo. (3) `worker_retry.sh` chỉ tìm verdict trong `run.json/run2/run3` → worker xong ở `run5.json` vẫn bị
nhắc lại vô hạn; restart không truyền `--agent/--model` (biến `MODEL` khai mà không dùng) nên lượt nối có thể chạy
bằng agent mặc định `hms-coordinator`; retry cố định 120 s, 27 vòng liên tiếp 503 vẫn không dừng sớm.
(4) Lỗi provider và câu trả lời thật đều chỉ là "process kết thúc" — không có trạng thái kết thúc tường minh.

Điều kiện:

- Chỉ chạy song song phần **độc lập**; phần phụ thuộc xếp hàng theo stage.
- Một file chỉ một writer. Reviewer độc lập không nghiệm thu chính thay đổi của mình.
- Reviewer mặc định dùng `#high`; writer dùng `#medium` để tiết kiệm.

### Bước 4 — Kiểm kết quả (coordinator)

```bash
.venv/bin/python scripts/worker_brief.py --validate <T1.json>
.venv/bin/python scripts/worker_brief.py --summarize <thư-mục-kết-quả>
git diff --check && git diff --stat
```

`--validate` bắt: thiếu trường, enum sai, tóm tắt quá dài, ghi vào file tracking, chuỗi giống credential.
`--summarize` phát hiện hai worker cùng ghi một file, worker thiếu báo cáo, và cho biết đã sẵn sàng tích hợp chưa.

### Bước 5 — Chốt

- Cập nhật `docs/templates/progress.md`, `next-steps.md`, tuần liên quan **ngay**, kể cả FAIL/BLOCKED.
- Tạo report bằng `src.reporting.new_report_run`; cập nhật `docs/README.md` và `docs/YYYY-MM-DD/README.md`.
- Trả lời người dùng: kết quả → kiểm chứng → giới hạn → file thay đổi → bước tiếp → Git.

## 5. Mẫu trả lời của worker (bắt buộc)

```json
{
  "task_id": "T1",
  "role": "data_engineer",
  "status": "completed",
  "verdict": "PASS",
  "summary_vi": "Đã sửa grouped split theo nhóm bài; 12 test mới PASS, PENDING 0.",
  "proposal_vi": "Chạy audit_dataset.py trên bản mới rồi so hash trước/sau.",
  "files_changed": ["src/data_quality.py", "tests/test_data_quality.py"],
  "evidence": ["pytest tests/test_data_quality.py -q -> 12 passed"],
  "risks": ["chưa chạy trên snapshot đầy đủ"],
  "next_step_vi": "Chạy audit trên snapshot đầy đủ",
  "templates_delta": {
    "task_id": "T1",
    "week": "week03",
    "state": "PARTIAL → DONE scoped",
    "done": "grouped split + test",
    "pending": "audit snapshot đầy đủ",
    "numbers": "12 test, train394",
    "evidence": "artifact/T1/result.json"
  }
}
```

## 6. Ranh giới và giới hạn đã biết

### 6.0 Ngưỡng file đính kèm ~600 KiB (đo 14/12/2026)

OpenCode chỉ nạp file đính kèm khi ≤ ~600 KiB; vượt mốc đó nó **bỏ phần còn lại, không báo lỗi**:

| File | Token input | Nội dung model nhận |
|---|---|---|
| 604.945 B | 224.441 | đầy đủ |
| 614.388 B | 12.253 | chỉ phần đầu |
| 936.890 B | 12.694 | chỉ phần đầu |
| 2.148.843 B | 12.357 | chỉ phần đầu |

Ngưỡng nằm giữa **604.945** và **614.388** byte: gần mốc 600 KiB (614.400) nhưng file 614.388 vẫn bị bỏ,
nên giới hạn áp cho **tổng mục đính kèm** (file + vỏ tin nhắn), không riêng nội dung file. Dùng mức an toàn
**≤ 600.000 byte**. Hệ quả: không dùng `--file` cho tài liệu lớn — luôn truyền **đường dẫn + hash** để worker
tự đọc. Brief đã thiết kế đúng hướng này; giữ nguyên và không thêm đính kèm nội dung.

Chi phí tham chiếu: ~12k token/lượt tối giản, ~71k cho một việc 2 subagent, ~91k nếu đọc trọn 7 tài liệu
bắt buộc. Dò ngưỡng bằng 27 lượt nạp file lớn đã tốn ~1,57M token — bài học: dùng nhị phân 1–2 mốc.

- Coordinator bị chặn đọc `.env`/`.secrets` ở lớp quyền; vẫn nên coi đây là quy tắc hành vi, không phải sandbox tuyệt đối.
- Worker Codex kế thừa quyền của phiên; review-only là quy tắc trong instructions, không phải deny-edit cứng.
- Kết quả worker là **đề xuất**; coordinator vẫn phải tự chạy kiểm tối thiểu trước khi nhận PASS.
- `scripts/run_worker.py --backend auto` vẫn ưu tiên `codex exec`, đường này đang lỗi trên máy hiện tại
  (`Untrusted project-local configuration` + timeout tải catalog). Dùng OpenCode trực tiếp thay thế.
