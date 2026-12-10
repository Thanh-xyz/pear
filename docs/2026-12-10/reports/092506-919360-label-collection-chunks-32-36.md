# Chốt đợt thu nhãn `LABEL-01` chunks 32–36 (`344 / 2.995` nhãn)

- **Run ID:** `092506-919360-label-collection-chunks-32-36`
- **Ngày (VN):** 2026-12-10 (`Asia/Ho_Chi_Minh`)
- **Trạng thái phạm vi:** **PARTIAL / BLOCKED_LOCAL_HTTP_500** (chunks 32–35 hoàn tất sạch, chunk 36 thu thêm 18 responses rồi dừng fail-closed do local Ollama trả `http_500`, không lỗi cloud/429)
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Tuần 2](../../templates/weeks/week02.md)

## 1. Tổng hợp kết quả đã xác minh (chunks 32–36)

| Chunk | Session | Thời gian | Trạng thái | Completed responses | Nhãn đã gán / 2.995 | Phân bố `0 / 1 / 2 / 3` | Findings |
|---|---|---:|---|---:|---:|---|---:|
| Baseline 10/12 (sau chunk 31) | — | — | `manual_blocked` đã gỡ (`local-cancel-proof-v3.json`) | 855 | 314 | `169 / 141 / 3 / 1` | 71 |
| Chunk 32 | `c7283fc0...` | 461,4s | `returncode=0`, `worker_reaped=true` | 879 (+24) | 318 (+4) | `172 / 142 / 3 / 1` | 77 |
| Chunk 33 | `db9c4146...` | 439,5s | `returncode=0`, `worker_reaped=true` | 903 (+24) | 325 (+7) | `179 / 142 / 3 / 1` | 78 |
| Chunk 34 | `b78d91e4...` | 447,8s | `returncode=0`, `worker_reaped=true` | 927 (+24) | 332 (+7) | `181 / 147 / 3 / 1` | 80 |
| Chunk 35 | `41e3413e...` | 454,4s | `returncode=0`, `worker_reaped=true` | 951 (+24) | 339 (+7) | `185 / 150 / 3 / 1` | 82 |
| Chunk 36 | `7ed10e6e...` | 335,8s | `returncode=2` (`manual_blocked=true`, `worker_reaped=true`) | **969 (+18)** | **344 (+5)** | **`186 / 154 / 3 / 1`** (`2.651 unknown`) | **83** |

- **Tích lũy đợt 10/12:** thêm **+114 completed responses** (`855 → 969`), **+30 nhãn mới** (`314 → 344 / 2.995`), còn **7.805 pending slots** + **1 `uncertain`**.
- **Counters tích lũy (không reset/refund):** `http: 1.665 / 18.110`, `generation_attempts: 972 / 8.805`, `aux_http: 45 / 500`, `output_tokens_reserved: 3.310.592 / 30.136.320`, `modeled_cost_reserved_usd: $22,93434368 / $209,12` (không phải hóa đơn thực; billed/hardware `unknown`).
- **Snapshot mới nhất:** `data/responses/resumable-labels-v1/snapshots/be6cecaa17f440ca862282d0bcea1e0d`
  - `label_sha256`: `2c75dc8a2f91674c7d144a846bfab64097fa3b8e86667ecc8cd3d23201217e5b`
  - `manifest_sha256`: `d5294d6322ebcda1ce8cc954f08cff9bdd1a4844ca1c04dc2527d38edc2631e5`

## 2. Nguyên nhân dừng fail-closed tại chunk 36

- **Slot `uncertain` (`manual_blocked: true`):** `vimathqa-vimathqa_train_v1-755/local` (`tier: local`, `attempt_id: c6f0ab81aa864492b012405793e9a921`, `http_id: 1665`, `cost_usd: 0.0`, `created_at: 2026-12-10T02:24:27.906125+00:00`).
- **Lý do:** `http_500` (`status_code: 500` từ local Ollama, **0 lỗi cloud / 0 HTTP 429**). Worker đã reap sạch (`worker_reaped=true`), không tự retry hay bypass.

## 3. Kiểm chứng & Bước tiếp theo

- **Đã xác minh:** 46/46 pytest PASS (`test_collection_extended_supervise`, `test_collection_local_recovery`, `test_worker_orchestrator`), `git diff --check` PASS, `free-plan-20261210.json` còn hạn tới `08:35+07` ngày `11/12/2026`.
- **Bước tiếp theo:** Kiểm tra log `ollama.service` tại `2026-12-10T09:24:27+07` trên máy host cho `attempt=c6f0ab81aa864492b012405793e9a921` (`http_500`), bổ sung/áp dụng recovery có bằng chứng cho local `http_500` (không reset/refund counters), rồi tiếp tục chạy chunk 37+.
