# Chuẩn bị gỡ cascade (22/12/2026 ~08:45)

**22/12/2026 10:55 — CASCADE `d22` TẠM DỪNG THEO YÊU CẦU NGƯỜI DÙNG:** đã dừng PID 68715 khi không có attempt đang gửi; không có slot `uncertain`. Lần đếm gần nhất theo split (10:54): val 413 xong/80 `unknown`; test 76 xong/409 còn/9 `unknown`. Chỉ chạy lại khi người dùng yêu cầu: cần proof Free còn dưới 24 giờ (proof hiện tại hết khoảng 22:38 ngày 22/12) và `--tag` mới. Nhãn `adjudicate-v1` chưa áp. Chưa commit.

**22/12/2026 ~10:15 — LUẬT CHẤM LƯỢT HAI `adjudicate-v1` (chưa áp):** `src/answer_adjudicate.py` + `tests/test_answer_adjudicate.py` (26 pass), offline, không nằm trong `runtime_pins`, không đụng ledger. Trên 80 `unknown` val: đúng 14 (11 local, 3 flash), sai 18 (local), chưa quyết 48; không mâu thuẫn với đề xuất chấm tay (21 câu, trong đó 7 câu luật không quyết). Kết quả `not_reviewed`: `data/processed/audits/2026-12-22/cascade-collection/val-unknown-adjudicate-v1.jsonl`. Luật viết sau khi đã xem lỗi của val (chưa kiểm độc lập); áp cho test phải giữ nguyên luật. Cascade 10:09: complete 748, pending 1.283, skipped 683, unknown_review 245, không `uncertain`. Chưa tick checklist.

**22/12/2026 ~09:50 — RÀ 80 `unknown` VAL (chỉ đọc, chưa đổi nhãn):** 68 ở local, 12 ở flash; 8 response flash không có nội dung. Coordinator đọc gold/đáp án trích: 21 câu trông trả lời đúng nhưng `strict-output-v3` từ chối (17 local, 4 flash); 59 câu còn lại chưa kết luận (nhiều câu trông sai). Đề xuất, `not_reviewed`: `data/processed/audits/2026-12-22/cascade-collection/val-unknown-review.jsonl`. **Không sửa `src/answer_extract.py` khi job còn chạy** (file nằm trong `runtime_pins`); áp nhãn cần người dùng duyệt. Chưa tick checklist.

**22/12/2026 09:37 — CASCADE `d22`: VAL ĐÃ CHẠY HẾT LƯỢT:** val 493 = 413 xong + 80 `unknown`/defer (16%), không còn câu chờ; test 494 chưa câu nào xong. Slot: complete 657, skipped_cascade 595, pending 1.481, unknown_review 226, deferred 1. Groq còn 41/100 request; tiến trình PID 68715 vẫn chạy. Việc tiếp: rà nhóm `unknown` của val (không tốn quota). Chưa tick checklist.

**22/12/2026 ~08:50 — CASCADE ĐANG CHẠY NỀN (người dùng duyệt):** đã apply defer `math-geometry-520/flash` (`APPLIED_DEFERRED_NO_REQUEUE`; sao lưu `data/processed/audits/2026-12-22/cascade-collection/ledger-before-defer.sqlite`), rồi chạy `scripts.run_cascade` tag `d22` (PID 68715, `run-d22.json`/`.out` cùng thư mục). Sau ~11 phút: complete 485→521, skipped_cascade 446→477, unknown_review 174→189, pending 1.855→1.772, không có `uncertain`; Groq còn 88/100 request trong cửa sổ hiện tại. Proof Free hết hạn khoảng 22:38 ngày 22/12, sau đó tiến trình sẽ dừng và cần proof mới. Chưa tick checklist.

**22/12/2026 ~08:45 — CASCADE: ĐÃ CHUẨN BỊ GỠ SLOT `uncertain`, CHỜ NGƯỜI DÙNG DUYỆT APPLY:** (1) Đính chính mục 00:10: slot `math-geometry-520/flash` **có** bản ghi HTTP generation (http_id 924, không status/transport body), không phải "chưa có bản ghi". (2) Gọi lại flash 1 lần ngoài ledger (tốn 1 request Groq): không lỗi transport, 3,7 s, `finish=incomplete`, rỗng → lỗi tối 21/12 được coi là tạm thời, nguyên nhân gốc vẫn chưa biết. (3) Code: defer nhận thêm lý do `cascade_error`; cascade/`pending_ids` bỏ qua ID đã defer (không gửi lại); CLI defer có `--registry`; 128 test cascade/ledger pass, `git diff --check` sạch. (4) Đề xuất defer (chưa áp dụng): `data/processed/audits/2026-12-22/cascade-collection/defer-math-geometry-520.json`, sha256 `09466da9…`. (5) Đếm theo split: val 307 xong / 125 còn / 61 `unknown_review` (52 không chấm được ở local, 9 ở flash); test 494 chưa chạy. (6) BGE-M3: 2995×1024, ID duy nhất, norm 1,0, phủ đủ 987 ID held-out, bản ở `data/processed/` trùng hash. (7) Thêm cell `HF_TOKEN` vào `notebooks/kaggle_train_phobert_template.ipynb` (84 test liên quan pass, chưa chạy lại trên Kaggle). Proof Free hiện tại hết hạn khoảng 22:38 ngày 22/12. Chưa tick checklist. Report: `docs/2026-12-22/reports/0845-cascade-unblock-prep.md`.

## Lệnh sau khi được duyệt

```bash
.venv/bin/python -m scripts.defer_cloud_uncertain apply \
  --job data/responses/resumable-labels-cascade-v1 \
  --registry data/processed/label-collection-cascade-registry.json \
  --proposal data/processed/audits/2026-12-22/cascade-collection/defer-math-geometry-520.json \
  --sha256 09466da97d82be932734f7f72f42d212ce1a2503faeb80f46e007e64bff078d0
```

Sau đó chạy `scripts/run_cascade.py` với tag mới và proof `data/processed/audits/2026-12-21/cascade-collection/free-plan-20261221.json`.
