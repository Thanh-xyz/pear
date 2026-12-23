# AP535 — quy nguồn và phạm vi ảnh hưởng lỗi cache (offline)

Replay dùng `SemanticCache` thật, encoder trực giao fixture, gold/answer tổng hợp.
Không inference, không dữ liệu thật, không đổi cache/proxy/threshold (mặc định 0.95).
Đây không phải benchmark end-to-end, phép đo latency hay ước lượng xác suất lỗi thực tế.

## Chạy

```bash
.venv/bin/python -m examples.cache_error_amplification_offline
.venv/bin/python -m pytest tests/test_cache_error_amplification_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/cache_error_amplification_offline.ipynb --output cache_error_amplification_offline.ipynb --ExecutePreprocessor.timeout=180
```

Notebook: [cache_error_amplification_offline.ipynb](../notebooks/cache_error_amplification_offline.ipynb).

## Đơn vị và mẫu số

- `events`: một dòng cho mỗi lần publish/upsert, phân biệt `miss_fill` và `repair`.
  `origin_entry_id` ổn định theo khóa; `entry_version` tăng mỗi lần upsert.
  Version do fixture writer quản lý, không khẳng định production cache có version tự động.
- `ledger`: một dòng/request, giữ request ID, đáp án thực phục vụ, gold, tier,
  origin event/request, entry/version, hash payload. Hit quy nguồn từ metadata của
  chính entry do `get` trả về, không suy từ trạng thái cache cuối lịch.
- `attribution`: một dòng/entry-version, tổng request/hit sai và đúng đã phục vụ.
- Lỗi nguồn = số **phiên bản entry sai được đưa vào**, không phải số hit sai;
  báo thêm số entry ID sai riêng biệt. Một ID có thể có nhiều phiên bản.
- `wrong_replay_hits`: request sai qua hit, tách khỏi request miss nguồn sai.
- `total_wrong_requests` = request miss sai + hit sai.
- Hệ số khuếch đại = tổng request sai / số phiên bản entry sai được đưa vào.
  Báo riêng hit sai / cùng mẫu số; mẫu số 0 trả `null`, không giả bằng 0.
  Vì fixture chỉ một nguồn sai, không có semantic cross-gold collision, các tỷ số
  này biểu diễn blast radius lỗi nguồn; không ngoại suy sang nguyên nhân lỗi khác.

## Đối chứng dự kiến được kiểm bằng test

Mỗi lịch 8 request, 2 miss/6 hit. `low_reuse` và `high_reuse` cùng một
entry-version nguồn sai nhưng lần lượt 1/5 hit phát lại sai, 2/6 request sai,
hệ số 2x/6x. `high_reuse_repaired` upsert sửa sum trước request vị trí 3 (0-based):
2 hit sai, 3 request sai, hệ số 3x; hit tiếp theo về version 2 đúng, ledger cũ
vẫn giữ version 1 sai. Upsert sửa là maintenance event, không cộng vào 8 request.
`clean_control` không nguồn sai: tỷ số `null`.

Exact lẫn semantic hit đều có thể đúng hoặc sai. Không dùng match type làm gold.
Không phân tích lại trade-off tần suất/chi phí AP215/AP507; trọng tâm là truy nguyên
entry-version và tách số sự cố nguồn khỏi số request bị ảnh hưởng. Fixture ID seed
535, không lấy mẫu ngẫu nhiên; hash bao gồm fixture và lịch. Usage/giá/latency chưa
đo ghi `null`; mẫu chọn mặc định `not_reviewed`.
