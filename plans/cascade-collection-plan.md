# Kế hoạch: Thu nhãn held-out theo hướng cascade (local-first)

**Ngày lập:** 15/12/2026 · **Trạng thái:** ĐỀ XUẤT, chưa thực thi
**Liên quan:** `LABEL-01/FULL-DATASET`, mục `[ ] Tính trên val và test` (week02 dòng 367)

---

## 1. Vì sao hướng này đúng

### Nhãn hiện tại được định nghĩa thế nào

`src/labeling.py:237`:

```python
out["label"] = next((i for i, t in enumerate(TIERS) if out[f"correct_{t}"]), 3) if complete else None
```

`TIERS = ("local", "flash", "pro")` (`src/labeling.py:16`). Nghĩa là:

| Nhãn | Ý nghĩa |
|---|---|
| 0 | `local` (qwen2.5:3b) trả lời đúng |
| 1 | `local` sai, `flash` đúng |
| 2 | `local` + `flash` sai, `pro` đúng |
| 3 | cả ba sai |

Đây **chính là "tầng tối thiểu đủ"** — không phải cảm nhận độ khó. Vì vậy **cascade là cách tính đúng bản chất**, không phải xấp xỉ.

### Bằng chứng từ dữ liệu thật (70 nhãn val đã có)

| Nhãn | Số lượng | Tỉ lệ |
|---|---|---|
| 0 | 39 | **55,7%** |
| 1 | 29 | 41,4% |
| 2 | 1 | 1,4% |
| 3 | 1 | 1,4% |

### Tiết kiệm dự kiến

| Cách | local | flash | pro | Tổng call API |
|---|---|---|---|---|
| Hiện tại (3 slot/ID) | 987 | 987 | 987 | **1.974** |
| Cascade | 987 (miễn phí) | ~437 | ~28 | **~465** |

**Giảm ~76% call API.** Local chạy trên máy, không tốn quota, không bị rate limit Groq.

> Con số 55,7% / 41,4% là từ **70 nhãn**, chưa đủ lớn để chắc chắn. Khoảng tin cậy 95% cho tỉ lệ nhãn 0 là **44%–67%**. Cascade vẫn có lợi ở mọi mức trong khoảng này.

---

## 2. Ràng buộc kỹ thuật phải xử lý

### 2.1 `plan.json` đóng băng 3 slot/ID

Hiện `plan.json` có `missing_slots` cố định 2.961 = 987 × 3. `_selected_slots()` (`src/resumable_collection.py:355`) chọn **mọi** slot `pending`, không có khái niệm short-circuit.

→ **Phải tạo job thứ ba** với policy cascade. Cơ chế tách job đã có sẵn (đã làm được ở T6/T8), nên không phải xây mới.

### 2.2 Không được sửa file bị pin

13 file `runtime_pins` bị khoá SHA-256. Muốn thêm logic cascade vào `resumable_collection.py` phải:
- Dừng mọi job đang chạy, hoặc
- Dùng snapshot runtime theo job (cơ chế T7), hoặc
- Viết module mới **ngoài pins** (như `scripts/guard_collect.py` đã làm ở T14)

**Khuyến nghị:** viết driver cascade mới trong `scripts/` (ngoài pins), tái dùng `Ledger`/`export_collection` nguyên trạng. Không đụng 13 file bị pin.

### 2.3 Rate limit Groq vẫn là trần cứng

Cascade giảm số call nhưng **không xoá** cooldown ~14,4 phút. Với ~465 call API, số lần chạm cooldown giảm từ ~40 xuống ~10 lần.

---

## 3. Kế hoạch thực thi (5 bước)

### Bước 1 — Đo lại phân bố trên mẫu lớn hơn (rẻ, 0 API)

Trước khi cam kết cascade, cần biết tỉ lệ nhãn 0 chắc hơn.

- Chạy **local-only** cho toàn bộ 905 ID còn lại (không gọi API)
- Chi phí: **$0**, chỉ tốn điện + thời gian máy
- Kết quả: biết chính xác bao nhiêu ID local làm được → quyết định cascade có đáng không
- Artifact: `data/processed/audits/<ngày>/cascade-local-pass/local-labels.jsonl`

**Đây là bước quan trọng nhất và rẻ nhất.** Làm xong bước này là biết toàn bộ bài toán.

### Bước 2 — Tạo job cascade

- `prepare_collection(..., splits=('val','test'), policy='cascade')` — cần thêm tham số policy
- Hoặc tạo job mới rồi ghi đè `missing_slots` theo kế hoạch cascade
- Job dir đề xuất: `data/responses/resumable-labels-heldout-cascade-v1`
- `dataset_sha256` riêng để qua registry

### Bước 3 — Chạy cascade theo tầng

```
cho mỗi ID:
  chạy local  → đúng? label=0, DỪNG
  chạy flash  → đúng? label=1, DỪNG
  chạy pro    → đúng? label=2 : label=3
```

Mỗi ID chỉ ghi slot đã thực sự chạy. Slot không chạy đánh dấu `skipped_cascade` (không phải `pending`, để không bị chọn lại).

### Bước 4 — Đối chiếu với 70 nhãn cũ

Chạy cascade trên 70 ID đã có nhãn đầy đủ, so sánh nhãn cascade với nhãn 3-slot. **Phải khớp 100%** vì cùng định nghĩa. Nếu lệch → có bug, dừng lại.

Đây là **kiểm chứng bắt buộc** trước khi tin kết quả cascade.

### Bước 5 — Export + eval

- `export_collection` → `labels.jsonl`
- `scripts/run_heldout_eval.py --mode val` rồi `--mode test --confirm-test-once`
- Ghi hash vào `progress.md` (mở khoá mục `[ ] Đóng băng test set`)

---

## 4. Chống OOM khi chạy local

Đây là phần bạn dặn kỹ. Số đo thật hiện tại:

| Chỉ số | Giá trị |
|---|---|
| RAM tổng | 22,9 GiB |
| RAM khả dụng | **20,5 GiB** (lúc rảnh) |
| `llama-server` (qwen2.5:3b) | **2,73 GiB** RSS |
| Ngưỡng guard hiện tại | 3.072 MiB (3 GiB) |
| Context window | 4096 |
| Parallel slots (`-np`) | **1** |

### Nguyên tắc bắt buộc

**1. Một process local duy nhất.** `-np 1` đã đúng. Không chạy 2 driver song song — mỗi process Python load pandas + dataset (~1–2 GiB) cộng thêm.

**2. Nâng ngưỡng guard từ 3 GiB lên 6 GiB.** Ngưỡng 3 GiB quá sát: nếu còn 3,5 GiB mà Ollama cần thêm cho context dài, OOM xảy ra trước khi guard kịp chặn. Sửa ở **driver mới ngoài pins**, không sửa `resumable_collection.py`.

**3. Không load toàn dataset vào RAM.** Dùng `pd.read_json(..., lines=True, chunksize=200)` hoặc đọc theo `ordered_ids`. Dataset 2.995 dòng không lớn, nhưng 987 × 3 tier response body có thể phình.

**4. Giới hạn context.** Giữ `-c 4096`. Không tăng. Câu toán trong dataset này ngắn; 4096 là đủ. Tăng context = tăng KV cache = tăng RAM theo cấp số.

**5. Giải phóng giữa các chunk.** Sau mỗi chunk, gọi `gc.collect()`. Không giữ list response trong bộ nhớ — ghi xuống SQLite ngay.

**6. Monitor RAM mỗi 5 giây, không phải mỗi chunk.** Đọc `/proc/meminfo` `MemAvailable`. Nếu < 6 GiB → dừng, ghi log `ram_below_threshold`, không cố.

**7. Kill `llama-server` khi xong.** Hiện nó chạy thường trú 2,73 GiB. Sau khi thu nhãn xong, `ollama stop qwen2.5:3b` để trả RAM.

### Ước tính RAM khi chạy cascade

| Thành phần | RAM |
|---|---|
| `llama-server` qwen2.5:3b | 2,73 GiB |
| Python driver + pandas | ~1,5 GiB |
| SQLite + WAL | ~0,2 GiB |
| Hệ điều hành + app khác | ~4 GiB |
| **Tổng dùng** | **~8,4 GiB** |
| **Còn dư** | **~14,5 GiB** |

Dư nhiều. OOM chỉ xảy ra nếu: chạy 2+ process, hoặc tăng context, hoặc mở notebook load dữ liệu lớn cùng lúc.

### Nếu sau này train router model local

**CẢNH BÁO (T17 phát hiện, đã sửa):** 987 ID heldout = **493 val + 494 test**, **0 train**. Train classifier trên tập này là **leakage** — mô hình sẽ học chính tập dùng để báo cáo kết quả. Phải **tuyệt đối không**.

Đúng quy tắc:
- Fit trên **train** (724 nhãn đã có trong job cũ `resumable-labels-v1`)
- Chọn hyperparam trên **val** (493 ID)
- **Test một lần duy nhất** sau khi đóng băng, có `--confirm-test-once`

Nếu muốn thêm mẫu để fit classifier thì phải thu thêm **train**, không phải chia heldout.

Về tài nguyên khi train trên 724 mẫu train thật:

- 724 × vài chục feature là **rất nhỏ** — sklearn logistic regression / gradient boosting dùng **< 100 MB**
- Không cần GPU
- Rủi ro OOM gần bằng 0
- Chỉ cần tránh: load toàn bộ response body vào pandas DataFrame cùng lúc (dùng `usecols` + dtype tường minh)

---

## 5. Nghiệm thu

| # | Tiêu chí | Cách đo |
|---|---|---|
| 1 | Local-only pass xong 905 ID | số dòng trong `local-labels.jsonl` |
| 2 | Tỉ lệ nhãn 0 đo được | đếm từ file trên |
| 3 | Cascade khớp 100% với 70 nhãn cũ | so sánh từng ID |
| 4 | Số call API giảm ≥ 50% | đếm từ ledger |
| 5 | Không OOM | `MemAvailable` không xuống < 6 GiB; không có process bị kill |
| 6 | 13 runtime pin không drift | so hash |
| 7 | Export ra đủ 987 nhãn | `assigned_rows == 987` |

---

## 6. Rủi ro và cách xử lý

| Rủi ro | Mức | Xử lý |
|---|---|---|
| Phân bố nhãn 0 thấp hơn 55% → cascade ít lợi | Trung bình | Bước 1 đo trước, quyết định sau |
| Sửa `resumable_collection.py` làm chết job | Cao | Viết driver mới **ngoài pins**, không sửa file bị pin |
| Rate limit Groq vẫn chặn | Chắc chắn | Driver tự sleep theo `not_before` (đã có từ T10) |
| OOM khi chạy local | Thấp (dư 14,5 GiB) | Ngưỡng 6 GiB, 1 process, context 4096, monitor 5s |
| Cascade và 3-slot cho kết quả khác nhau | Thấp | Bước 4 đối chiếu 70 ID, phải khớp 100% |
| Server restart giết process | Đã xảy ra | `setsid nohup ... & disown` (đã áp dụng) |

---

## 7. Thứ tự ưu tiên đề xuất

**Làm ngay, không cần chờ:**
- **Bước 1 (local-only pass)** — $0, không đụng file bị pin, cho dữ liệu quyết định. Có thể chạy **song song** với job heldout hiện tại vì chỉ dùng Ollama local, không cạnh tranh quota Groq. Nhưng **phải kiểm RAM** vì job heldout cũng dùng Ollama.

**Sau khi job heldout hiện tại xong:**
- Bước 2–5

**Thay đổi theo review T17 (bắt buộc):**
- **Replay TRƯỚC live.** Đóng băng snapshot 88 ID đủ response, đối chiếu toàn bộ nhãn hợp lệ, tách riêng `assigned` / prefix-unknown / suffix-unknown.
- **Export cascade phải riêng.** `export_collection` chuẩn trả `label=null` khi thiếu tier (`src/labeling.py:228`); `run_heldout_eval.py:124-131` cũng tính unknown. Cần đường đọc nhãn trực tiếp từ ledger cascade.
- **Xử lý `grade=None`.** `src/answer_extract.py:353-418` trả `(None, None)` cho response rỗng/malformed. `collect_one` hiện ghi `complete` rồi `next_tier` raise `ValueError` ở vòng sau → resume lặp lỗi. Phải xử lý unknown theo ID: lưu lý do, đưa vào review, không gọi tier tiếp, không gán nhãn 3.
- **Không train trên heldout** (xem mục train ở trên).

**Không làm:**
- Sửa 13 file `runtime_pins`
- Gộp nhãn cascade với nhãn 3-slot nếu chưa đối chiếu Bước 4
