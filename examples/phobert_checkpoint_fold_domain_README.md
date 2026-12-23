# AP530 — miền metadata fold (offline)

Invariant provenance: `type(payload["fold"]) is int` và `fold >= 0`.
Không ép kiểu, chặn bool dù bool là subclass của int; không đặt trần số fold.
Fold 0 và mọi Python int không âm được giữ nguyên trong metadata trả về.
Fold không hợp lệ gây `ValueError` nhắc `fold` trước khi dựng AutoModel hoặc
AutoTokenizer; không trả tuple/metadata hợp lệ giả, không phát warning smoke
như một lần nạp thành công. Semantics smoke_test, label_order, CPU, strict
state loading, weights_only=True và local_files_only=True không đổi.

## Regression và bằng chứng

- `tests/test_phobert_checkpoint_fold_domain.py`: backend torch/transformers giả,
  socket bị chặn; 26 ca lỗi (13 giá trị × 2 smoke_test) và 10 ca hợp lệ.
- Giá trị gồm -1, -2, -1000000, -(10**100), bool, float, chuỗi, None;
  hợp lệ gồm 0, 1, 2, 1000000, 10**100, chứng minh không tự đặt trần.
- Kiểm baseline bằng bỏ đúng guard mới **trong bộ nhớ**, không sửa file:
  nhóm invalid-fold cho 8 failed / 18 passed / 10 deselected; cả 8 lỗi là
  `DID NOT RAISE ValueError` với fold âm. Bản có guard vượt cả 36 ca mới.
- Lần chạy chung đầu: 71 passed, 17 skipped, 2 failed do fake Module cũ
  thiếu named_parameters/named_buffers cho kiểm post-load đã có sẵn.
  Bổ sung hai iterator rỗng cho fake không đăng ký parameter/buffer; không
  thay kiểm tensor nguồn hay kiểm destination thật. Kết quả chạy lại cuối
  được worker trả kèm JSON bàn giao (không suy pass trước khi chạy).

Lệnh kiểm chạy từ repo root:

```bash
.venv/bin/python -m pytest -q tests/test_phobert_checkpoint_fold_domain.py tests/test_phobert_checkpoint.py tests/test_phobert_checkpoint_tensor_validation.py tests/test_phobert_checkpoint_postload_finite.py
.venv/bin/python -m py_compile src/routers/phobert_checkpoint.py
git diff --check
```

Hai lệnh compile/diff đã thành công ở lần đầu. Report chi tiết:
`data/processed/autopilot/20261222-sol2/artifacts/AP530/report.md`.

## Giới hạn nghiệm thu

Đóng phần kiểm miền metadata offline phục vụ week04 dòng 25–26, không đóng
nghiệm thu export/inference thật. Không tải model/checkpoint, không live API,
không sửa notebook, phobert.py, gold/split/threshold. Môi trường thiếu real
torch nên 17 kiểm numerical/post-load CPU bị skip; không chứng nhận checkpoint
production, chất lượng, độ trễ hay inference CPU thực tế. Usage/cost chưa đo:
unknown. Các thay đổi local có sẵn được bảo toàn; templates do coordinator cập nhật.
