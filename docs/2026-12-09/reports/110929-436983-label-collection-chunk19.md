# Thu nhãn `LABEL-01` chunk 19 (bounded 8 IDs)

- **Run ID:** `110929-436983-label-collection-chunk19`
- **Ngày (VN):** 2026-12-09 (`Asia/Ho_Chi_Minh`)
- **Trạng thái phạm vi:** **PARTIAL_READY_TO_CONTINUE** (`LABELS_INCOMPLETE`; chunk 19 hoàn tất sạch với `returncode=0`, `worker_reaped=true`, `manual_blocked=false`)
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Tuần 2](../../templates/weeks/week02.md)

## 1. Điều kiện tiền kiểm & tương thích pin

- Cài runtime Python 3.14 (`pandas`, `pyyaml`, `python-dotenv`, `requests`, `tqdm`, `pytest`) vào vùng cục bộ của Snap (`$HOME/local/lib/python3.14/dist-packages`, 426 MB; không đụng `.venv` dự án).
- Giữ nguyên `src/next_run_launcher.py` đúng hash đã pin trong `data/responses/resumable-labels-v1/plan.json` (`input_pins` & `runtime_pins`: **0 drift**), đồng thời giữ nguyên lớp bảo vệ `_safe_terminate_and_reap` + xác minh `worker_reaped = process.poll() is not None` trong `src/collection_extended.py`.
- Chạy **45/45 pytest PASS (`1,67s`)**: `tests/test_collection_extended_supervise.py` (6), `tests/test_collection_local_recovery.py` (30), `tests/test_worker_orchestrator.py` (9).
- Tạo `operational-proof-v2.json` (`sha256: b98e39015c2a6b6816ae73833f3ee92d2dcd873069434d5a595f6bb5ea61e055`); tái sử dụng `free-plan.json` còn hạn (`observed_at: 2026-12-08T13:59:59+07:00`, `sha256: fac668b2...`).

## 2. Kết quả thực chạy chunk 19

- **Canonical job:** `data/responses/resumable-labels-v1`, session `809471d50d214f74b33031dbc4eb7c63`
- **Thời gian & trạng thái:** `445,193s` (~7m25s), `returncode=0`, `stop_reason=null`, `worker_reaped=true`, `manual_blocked=false`, `not_before=null`, `automatic_restart=false`.
- **Responses & HTTP tích lũy (không reset/refund):**
  - `complete`: **544 → 567** (+23 responses mới)
  - `pending`: **8.208 slots**
  - `http`: **935 → 975 / 18.110**; `generation_attempts`: **568 / 8.805**; `aux_http`: **27 / 500**
  - `output_tokens_reserved`: **1.936.384 / 30.136.320**; `modeled_cost_reserved_usd`: **$13,41978624 / $209,12** (không phải hóa đơn thực; billed/hardware vẫn `unknown`).
- **Snapshot bất biến vừa xuất:** `data/responses/resumable-labels-v1/snapshots/a0248b8f2f1c4cbf892ac9fa324b7d00`
  - **Nhãn hiện hành (export tự động):** **232 / 2.995 nhãn**, **2.763 unknown** (`0: 122`, `1: 107`, `2: 2`, `3: 1`)
  - **Findings:** **51 findings** (không đồng nghĩa 51 dòng lỗi)
  - `label_sha256`: `ebe50877345a850522aea4821ff307e21b96f091eb645a9756b692ab3ddaf768`
  - `manifest_sha256`: `2d6be2fbbfc323512a59b7d19e30a62706b17dd42b84857bff4b94544dfa4340`
- **Artifact CLI:** `data/processed/audits/2026-12-09/label-collection-chunk19/chunk-019-cli.json`

## 3. Giới hạn và bước tiếp theo

- Đây là kết quả export tự động tích lũy; chưa chạy semantic review/human review cho 23 responses mới và chưa cập nhật notebook cuối.
- `free-plan.json` hiện tại hết hạn lúc `13:59:59+07` ngày `09/12/2026`; sau mốc này cần xác minh lại Billing/Free evidence mới trước khi chạy tiếp chunk 20+.
- Các sửa đổi code (`src/next_run_launcher.py`, `src/collection_extended.py`, `tests/test_collection_extended_supervise.py`) và tài liệu hiện đang ở local trên `main` (chưa commit/push PR mới).
