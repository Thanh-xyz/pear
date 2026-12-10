# Checkpoint thu nhãn `LABEL-01` chunks 19–31 và hai chặn trước chunk 32

- **Run ID:** `082033-914304-label-collection-continuous-checkpoint`
- **Ngày (VN):** 2026-12-10 (`Asia/Ho_Chi_Minh`)
- **Trạng thái phạm vi:** **PARTIAL / BLOCKED_RECOVERY_AND_FREE_EVIDENCE** (chunks 19–31 đã hoàn tất sạch, chạm **314 / 2.995 nhãn**; chunk 32 bị dừng do server restart để lại 1 slot local `uncertain` + `free-plan.json` ngày 08/12 đã hết hạn >24h)
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Tuần 2](../../templates/weeks/week02.md)

## 1. Tổng hợp kết quả đã xác minh (chunks 19–31, ngày 09/12/2026)

| Mốc | Completed responses | Pending slots | Nhãn đã gán / 2.995 | Phân bố `0 / 1 / 2 / 3` | Findings | Snapshot SHA (`label_sha256`) |
|---|---:|---:|---:|---|---:|---|
| Trước chunk 19 (08/12) | 544 | 8.231 | 226 | `116 / 107 / 2 / 1` | 48 | `9cc4dc77...` |
| Sau chunk 19 | 567 | 8.208 | 232 | `122 / 107 / 2 / 1` | 51 | `ebe50877...` |
| Sau chunk 20–31 (12 chunks nối tiếp) | **855** (+311 từ 544) | **7.919** (+1 `uncertain`) | **314** (+88 nhãn mới) | **`169 / 141 / 3 / 1`** (`2.681 unknown`) | **71** | `8ae73e68...` (`1e502a5400474498aa1b92df7390a80f`) |

- Toàn bộ 13 chunks (19–31) kết thúc với `returncode=0`, `worker_reaped=true`, `stop_reason=null`, `not_before=null`; HTTP tích lũy `1.469 / 18.110`, `generation_attempts: 857 / 8.805`, `aux_http: 40 / 500`, `modeled_cost_reserved_usd: $20,2361856` (không phải hóa đơn thực; billed/hardware vẫn `unknown`).

## 2. Hai chặn hiện hành trước khi chạy chunk 32+ (fail-closed)

1. **1 slot local `uncertain` (`manual_blocked: true`) do server restart giữa chunk 32:**
   - `attempt_id`: `a15fc2051b714967a5c6feef0ae34547`
   - `slot_key`: `vnhsge-MET_Math_IE_2022_48/local` (`tier: local`), `reason: crash_after_generation_intent`, `created_at: 2026-12-09T05:47:51.495787+00:00`.
   - Khi chạy `scripts.collect_labels_extended propose` trong phiên Snap, lệnh trả `REFUSED (PermissionError)` vì Snap không được phép đọc `journalctl -u ollama`. Cần chạy `propose` + `apply` từ terminal máy host (`.venv`) để đối chiếu journal Ollama và gỡ `manual_blocked` có bằng chứng (không reset/refund counters).
2. **`free-plan.json` đã hết hạn >24h:**
   - `free-plan.json` cũ ghi `observed_at: 2026-12-08T13:59:59+07:00`; tại `2026-12-10T08:19+07:00`, `validate_free_evidence` từ chối đúng thiết kế (`ValueError: Fresh authenticated Free/account evidence required`). Cần xác minh mới trang Billing Groq (`Free $0 Current Plan`) và lưu file `free-plan-20261210.json` kèm SHA-256 trước khi chạy chunk 32+.

## 3. Lệnh gỡ chặn trên máy host và bước tiếp theo

1. Gỡ 1 slot local `uncertain` bằng protocol `propose` + `apply` trên terminal máy host:
   ```bash
   .venv/bin/python -m scripts.collect_labels_extended propose \
     --job data/responses/resumable-labels-v1 \
     --attempt a15fc2051b714967a5c6feef0ae34547 \
     --proof data/processed/audits/2026-12-10/label-recovery-and-status/local-cancel-proof.json
   ```
   Sau khi có `sha256` từ lệnh trên, chạy `apply` với `--proof-sha256 <sha256>`.
2. Xác minh lại Groq Billing (`https://console.groq.com/settings/billing/plans` — `Free $0 Current Plan`) và ghi file `free-plan-20261210.json` mới.
3. Tiếp tục chạy bounded chunks 32+ (`≤8 IDs / 1.800s`) trên cùng canonical job `data/responses/resumable-labels-v1`.
