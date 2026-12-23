# Báo cáo thu nhãn train và heldout đến chunk 008

**WARN · LABEL-01 PARTIAL** — Job cũ xuất lại được 724 nhãn train. Job heldout có **57/987 nhãn**, còn **930 ID chưa có nhãn**. Cả `val` và `test` đều chưa đủ để nghiệm thu.

- Ngày 15/12/2026 lúc 11:14:35,711864 giờ Việt Nam (04:14:35,711864 UTC), run-id `111435-711864-label-collection-heldout`.
- T9 · [Tuần 02](../../templates/weeks/week02.md) · [Tiến độ](../../templates/progress.md) · [Bước tiếp](../../templates/next-steps.md).

## Việc đã thực hiện và artifact

T6 bổ sung `prepare_collection(..., splits=('val','test'))`. T8 xác nhận job `resumable-labels-heldout-v1` có 493 ID val, 494 ID test, 0 train và 2.961 slot ban đầu đều pending. Job dùng `plan.json` `fdb820f0…`, `dataset_sha256` riêng `59366858…`, `prepare.json` `d2db832b…`. Job `resumable-labels-v1` giữ `plan.json` SHA-256 `1f9c00ff5539aebed88fe45a6a9e56dcc92fd27c9e1263ce0d322297d4ebd862`. Các hash job lấy từ bàn giao.

T9 dùng `.venv/bin/python -B` gọi `src.reporting.new_report_run('label-collection-heldout')`, đọc JSON bằng Python, `rg` và `tail`, kiểm hash bằng `sha256sum`. Không truy cập `data/responses/`, gọi API, chạy lại collector, export, audit, test hay notebook.

Nguồn dưới `data/processed/audits/2026-12-15/` gồm `085801-703366-worker-brief/workers/{T1,T2,T4,T5}/result.json` và `092305-309943-worker-brief/workers/{T6,T7,T8}/result.json`. Không tìm thấy kết quả T7 trong đợt 085801 khi liệt kê các file này. Các log và bằng chứng Free dưới đây thuộc `label-collection-continuous/`.

## Kết quả và kiểm chứng

| Mốc xuất | Nhãn / ID trong bản xuất | Unknown | Nhãn 0 / 1 / 2 / 3 | Findings | Snapshot |
|---|---:|---:|---:|---:|---|
| Job cũ, nhãn thuộc train | 724 / 2.995 | 2.271 | 387 / 324 / 9 / 4 | 189 | `4f0ba5df…` |
| Heldout 008 | 57 / 987 | 930 | 30 / 25 / 1 / 1 | 11 | `9446e699ce13437f` |

Mẫu số 2.995 của job cũ bao gồm cả heldout. Không cộng hai cột unknown giữa các job. Findings là số phát hiện, có thể khác số ID bị ảnh hưởng.

- Theo bàn giao, chunk train 098–100 lần lượt thêm 7, 6 và 7 nhãn, đều `rc=0`. Heldout 001 có 8 nhãn val (6 nhãn 0, 2 nhãn 1), test 0, snapshot `bc016a7a…`.
- `heldout-loop-log.json` ghi chunk 002–008 đều `rc=0`, số nhãn lũy kế lần lượt là 16, 23, 30, 36, 43, 51 và 57. Chunk 008 ghi `LABELS_INCOMPLETE`, `manual_blocked=false`, 192 slot complete và 2.769 pending. Log tổng hợp chưa xác nhận phân bố theo split của 49 nhãn tăng thêm. SHA-256 tại thời điểm đọc là `cc5c4946ae7c0c80c7a10ba8c1575077863cf8eacac68e8dacb5cd2434324774`. Job nền có thể cập nhật log sau mốc này.
- Chi phí **modeled** job cũ khoảng 55,10 USD theo bàn giao. `heldout-chunk-008.json` ghi `modeled_cost_reserved_decimal` bằng `4.544266240000000320` USD lũy kế. Chưa đối chiếu ledger trực tiếp. Hai số này không phải hóa đơn.
- Người dùng xác nhận Groq Billing Free 0 USD. `free-plan-20261215.json` có SHA-256 `cefa12839facb8c25077915b2485d57a7cd072533edc9906e6188afb92008268`, quan sát 15/12 lúc 09:15:18 +07, hạn 16/12 lúc 09:15 +07. **Quota còn lại `unknown`**.
- Theo kết quả pytest do coordinator cung cấp, `tests/test_resumable_collection.py` có 34 passed, `tests/test_collection_crash_recovery.py` có 2 passed và 3 xfailed. Tổng **36 passed / 3 xfailed**. H1, H2 và M1 vẫn mở.

## Lỗi, giới hạn và tác động đã quan sát

Thay đổi `splits` làm lệch hash mã nguồn đã ghim. `export_collection` của job cũ dừng với `Collection input/source hash drift`. Đợt khôi phục dùng `runtime-pin-backup/resumable_collection.py` (SHA-256 `f66ce93584fdb1fca38b5dc788caeeb21317d0b49dc8977267d9d93136a0db47`). T7 triển khai cách 2 với `<job>/runtime/` và `verify_job_pins`. Coordinator xác nhận 13/13 file job cũ khớp và xuất lại được 724 nhãn. **Cách 2 chỉ cô lập việc kiểm hash. Mã thực thi vẫn dùng chung.**

Coordinator ghi nhận H2 của T2 trong lần dừng driver bằng `kill -TERM`. Hai tiến trình con `collect_labels_extended run` (PID 30854) và `worker` (PID 30871) tiếp tục chạy. Vì vậy cần kiểm tra tiến trình con trước khi khởi động lại để tránh chạy chồng. Trạng thái hiện tại của hai PID chưa được T9 xác minh.

## Checkpoint templates và Git

Khi đọc, progress và next-steps dừng ở 8 nhãn val, đầu checklist tuần còn ghi 704 nhãn train. Coordinator cần liên kết báo cáo vào README ngày và cập nhật mốc 724 train, 57 heldout, giữ PARTIAL. Bước tiếp là đối chiếu bản xuất theo split ở checkpoint kế tiếp và kiểm hạn bằng chứng Free trước khi tiếp tục thu nhãn.

`git status --short --branch -- . ':!data/responses'` cho thấy nhánh `feat/week8-offline-prep-and-chunks-67` có thay đổi local từ trước, gồm `src/resumable_collection.py`, `src/collection_ledger.py`, `tests/test_resumable_collection.py` và file mới `tests/test_collection_crash_recovery.py`. T9 chỉ thêm `docs/2026-12-15/reports/111435-711864-label-collection-heldout.md`, không sửa index hay tracking, không stage, commit hoặc push.
