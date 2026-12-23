# Local-only pass — bước 1 của plan cascade (18/12/2026)

## Vì sao đổi hướng
Autopilot `agy` chạm sàn quota Gemini 5 giờ (1% ≤ 2%, reset 07:27:34Z = 14:27 VN) → 3 worker `paused_quota`.
Trong lúc chờ, làm đúng **bước 1** của `plans/cascade-collection-plan.md`: việc **$0, không quota, không cần proof API**.

## Đã làm (bằng chứng)
- `scripts/local_only_pass.py` — file mới, **ngoài 13 `runtime_pins`**, không sửa `src/`:
  đọc ledger cascade `mode=ro`, chọn ID còn `pending`/`unknown_review` ở slot local theo thứ tự plan,
  gọi `qwen2.5:3b` qua Ollama `127.0.0.1:11434`, chấm bằng `grade_detailed` (`strict-output-v3`),
  ghi JSONL append + resumable, `fsync` mỗi 5 dòng, `gc.collect()` định kỳ.
- Xác minh digest `357c53fb659c…` khớp `plan.json:local_model_digest` (fail-closed nếu lệch).
- Chống OOM theo §4 plan: `RamGuard` ngưỡng **6144 MiB** (nâng từ 3072), `flock` một writer, `num_predict=1024`,
  dừng sạch khi MemAvailable dưới ngưỡng.
- `tests/test_local_only_pass.py` — **12 passed / 1,36 s**, 0 gọi mạng.

## Số đo thật
| Chỉ số | Giá trị |
|---|---|
| ID local còn pending | 943 |
| Đã xử lý (đo lúc 11:55) | 20 |
| complete | 15 → 6 đúng (nhãn 0), 9 sai (nhãn 1) |
| unknown_grade | 5 (25%) |
| latency trung vị | 15,3 s/ID (max ~90 s) |
| RSS `llama-server` | 2,22 GiB |
| MemAvailable | 11,7–12,5 GiB / 22,9 GiB |

## Còn hở
- 25% `unknown_grade` trên 20 mẫu → nếu giữ mức này, ~236/943 ID cần review tay.
- Bước 4 (đối chiếu 70 nhãn cũ) chưa chạy; cần chạy xong bước 1.
- Cascade cloud vẫn chặn: proof Free Groq `cefa1283…` quá 24 giờ (`validate_free_evidence`).
- 3 task autopilot `blocked` do `tests/test_collect_cascade.py` untracked bị tính là file ngoài phạm vi.
