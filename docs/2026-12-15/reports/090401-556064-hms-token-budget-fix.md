# Sự cố đốt 3,27M token cho một câu hỏi trạng thái — nguyên nhân và bản sửa

- **Thời gian:** 2026-12-15 09:04 (`Asia/Ho_Chi_Minh`)
- **Run ID:** `090401-556064-hms-token-budget-fix`
- **Trạng thái:** **DONE scoped** — đã tìm nguyên nhân, sửa cấu hình, kiểm chứng lại.
- **Liên kết:** [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) ·
  [Luồng chi tiết](../../templates/plans/hms-worker-flow.md) · [Report trước](../../2026-12-14/reports/234152-237842-hms-limit-probe.md)

## 1. Hiện tượng

Người dùng hỏi một câu duy nhất: *"kiểm tra xem việc tích hợp điều phối và worker đã ổn chưa"*.
Phiên `ses_d88b1c3a5ffeb8V8Q64SkuRQXr` (`hms-coordinator`, `hms/deepseek-v4.1-flash-free`) tiêu tốn
**2.569.131 token input** (cộng cả 3 subagent: **2.657.929**). Người dùng báo "tốn tầm 3 triệu token".

Số đọc trực tiếp từ DB OpenCode (`session_v2`), không phải ước lượng:

| Phiên | Agent | Input token | Output |
|---|---|---|---|
| Coordinator | `hms-coordinator` | **2.569.131** | 51.530 |
| T1 | `data_engineer` | 45.267 | 501 |
| T2 | `qa_reviewer` | 21.910 | 435 |
| T3 | `notebook_analyst` | 21.621 | 566 |

Lưu ý: subagent ba phiên chỉ ~89k tổng. **Thủ phạm nằm hoàn toàn ở coordinator.**

## 2. Nguyên nhân — ba yếu tố cộng dồn

### 2.1 Provider HMS không có prompt cache (nguyên nhân chính)

```
cache.read tổng = 0
cache.write tổng = 0
```

Mọi bước đều trả tiền lại **toàn bộ lịch sử**. So sánh cùng phiên:

| Agent | Input | Cache read |
|---|---|---|
| `data_engineer` (Codex) | 45.267 | **44.320 (98%)** |
| `notebook_analyst` (Codex) | 21.621 | 19.264 (89%) |
| `qa_reviewer` (Codex) | 21.910 | 8.496 (39%) |
| `hms-coordinator` (HMS) | 2.569.131 | **0 (0%)** |

Worker Codex gần như miễn phí phần lặp lại; coordinator HMS thì không. Vì vậy chi phí tăng **bậc hai** theo số bước:

| Bước | Input mỗi bước |
|---|---|
| 1 | 12.312 |
| 5 | 20.384 |
| 20 | ~40.000 |
| 68 | **80.846** |

### 2.2 Quá nhiều bước: 68 step, 107 tool call

Phân bố tool call của coordinator:

| Tool | Số lần |
|---|---|
| `shell` | 94 |
| `read` | 4 |
| `edit` | 4 |
| `subagent` | 3 |
| `write` | 2 |

94 lệnh `shell` cho một câu hỏi trạng thái — gồm `ls -la`, `find`, `sed -n`, `opencode api GET /config`,
`opencode debug`… Đây là "khám phá" hạ tầng, không phải trả lời tiến độ.

Tổng output tool chỉ **145.240 ký tự (~48k token)**. Nghĩa là **không phải đọc file lớn**, mà là
**quá nhiều bước lặp lại** trên nền không có cache.

### 2.3 `AGENTS.md` buộc "đọc hết" và OpenCode nạp nó vào mọi lượt

`AGENTS.md` mục "Bắt đầu phiên" yêu cầu đọc `WORKFLOW.md`, `README.md`, `templates/README.md`,
`progress.md`, `next-steps.md`, `weeks/` — tổng ~274 KB ≈ **91.000 token**. OpenCode đưa `AGENTS.md`
vào ngữ cảnh mỗi lượt, nên chỉ thị này bị "nhắc" liên tục và coordinator cố đọc thật.

## 3. Bản sửa

### 3.1 `AGENTS.md` — thêm khối "Ngân sách đọc"

- Đọc **≤40 dòng đầu** `progress.md` / `next-steps.md` (phần đầu là trạng thái hiện hành).
- Chỉ mở đúng mục/tuần liên quan; không đọc cả file theo thói quen.
- Định vị bằng `rg -n` / `wc -l`; không `cat`/`sed` toàn file.
- **Ngân sách cứng: ≤6 tool call cho một câu hỏi.**
- Không nhồi lại nội dung đã đọc vào câu trả lời.

### 3.2 `.opencode/agents/hms-coordinator.md` — "Luật ngân sách bắt buộc"

- Nêu rõ HMS **không có cache**, kèm bảng chi phí theo số bước (10 → 150k, 30 → 800k, 68 → 3,3M).
- **≤6 tool call/câu hỏi**; chạm mốc thì trả lời bằng dữ liệu đã có và nêu phần chưa kiểm.
- **Cấm dùng `opencode api`, `opencode debug`, `ls -la`, `find`, `sed -n` để khám phá** — đó là việc của subagent.
- Câu hỏi trạng thái = 40 dòng `progress`/`next-steps` + 1 `git status`; **không audit lại hạ tầng**.
- Cần khảo sát rộng thì **giao 1 subagent** (có cache) thay vì tự đọc.

## 4. Kiểm chứng sau khi sửa

Chạy lại **đúng câu hỏi gần nhất về mặt chi phí**:

```
opencode run --archived --agent hms-coordinator "kiểm tra xem tiến độ dự án đang tới đâu"
```

| Chỉ số | Trước | Sau | Thay đổi |
|---|---|---|---|
| Số bước | 68 | **3** | −96% |
| Tool call | 107 | **4** | −96% |
| Token input | 2.569.131 | **56.068** | **−98%** |
| Bước đắt nhất | 80.846 | 21.622 | −73% |

Chất lượng không giảm: câu trả lời vẫn nêu đúng nút chặn (`LABEL-01`, 704/2.995 nhãn, `val 0/493`,
`test 0/494`, 2.291 `unknown`), có bảng số liệu và nguồn.

## 5. Bài học

1. **Không có cache thì số bước là chi phí.** Cùng nội dung, 68 bước tốn gấp ~40 lần 3 bước.
2. **Model rẻ có thể đắt hơn model đắt.** Coordinator "miễn phí" tốn 2,57M token; 3 worker Codex tốn 89k
   nhưng 98% là cache. Nếu đo bằng tiền thật, kết luận có thể ngược lại.
3. **Chỉ thị "đọc hết" trong `AGENTS.md` là bẫy chi phí** vì file đó được nạp lại mỗi lượt.
4. **Câu hỏi trạng thái không phải yêu cầu audit.** Phân biệt hai việc này là chìa khoá.

## 6. Chưa làm / giới hạn

- Chưa xác minh HMS có cache hay không ở tầng provider (chỉ biết `cache.read = 0` qua OpenCode).
- Chưa test lại luồng nhiều worker sau khi thêm luật 6 tool call — cần kiểm để chắc không chặn việc thật.
- Con số 56k vẫn gồm ~12k nền mỗi lượt; chưa tối ưu tiếp.
- Ngân sách 100M và quota còn lại vẫn `unknown`.

## 7. File thay đổi

Sửa: `AGENTS.md` (thêm khối Ngân sách đọc), `.opencode/agents/hms-coordinator.md` (luật ngân sách bắt buộc).

## 8. Git

Chỉ local. Không stage/commit/push/merge. `git diff --check` sạch; 84 test PASS.
