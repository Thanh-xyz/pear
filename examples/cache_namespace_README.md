# Cache namespace — ví dụ in-process, hoàn toàn offline

Chạy từ repository root:

```sh
.venv/bin/python -m examples.cache_namespace_offline
.venv/bin/python -m pytest tests/test_cache_namespace_example.py -q
```

Không mở server/Gradio/SDK, không đọc key, không gọi default client factory.
Router giả luôn chọn local; client giả trả nội dung có marker full/hint khác nhau.
Encoder SHA-256 deterministic chỉ là placeholder, **không phải semantic encoder**.
Usage và cost 0.01 USD/mỗi generation đều là dữ liệu giả để kiểm cộng dồn;
giá provider thật là `unknown` (`null` trong JSON), không phải miễn phí.

## Ma trận và semantics hiện hành

Cùng một câu hỏi `12 + 35`, trên một pipeline và hai namespace mode:

| Request | Mode | cached | Tier | Router mới | Generation mới |
|---|---|---|---|---:|---:|
| auto cold | full | false | local | 1 | 1 |
| auto repeat | full | true | local | 0 | 0 |
| auto cold | hint | false | local | 1 | 1 |
| auto repeat | hint | true | local | 0 | 0 |
| force local/flash/pro, mỗi tier một request | full | false | tier ép | 0 | 1 mỗi request |
| auto ngay sau mỗi force | full | true | tier vừa ép | 0 | 0 |
| force local/flash/pro, mỗi tier một request | hint | false | tier ép | 0 | 1/1/4 |
| auto ngay sau mỗi force | hint | true | tier vừa ép | 0 | 0 |

**Bypass lookup không phải bypass write:** `force_tier` bỏ qua tra cache và router,
nhưng câu trả lời không lỗi, không rỗng vẫn ghi/ghi đè cache theo mode khi enable_cache=True.
Auto sau force đọc nội dung mới và tier vừa ép, không phải nội dung auto cũ.
Không có namespace theo force/auto hoặc tier; namespace quan sát ở đây là **mode**.
Ví dụ giữ nguyên runtime, không đề xuất chính sách bypass-write mới.

Để tập trung cache, full/pro dùng cấu hình hiện hành tùy chọn `C1` (1 generation).
Hint/pro vẫn theo runtime `C3-mix`: analyze flash → solve pro → verify flash → tutor pro,
4 generation giả với JSON hợp lệ. Đây không phải kiểm chất lượng tutor hoặc verifier.

Tổng: **16 request, 8 hit, 2 lượt router, 11 generation/client-factory call**.
RequestStore có 16 dòng; tier_counts đếm request kể cả hit, không đếm model call:
local=8, flash=4, pro=4. Token giả tổng 110 input, 44 output, 11 thinking;
cost giả tổng 0.11 USD. Hit có token/cost/router_ms bằng 0 vì không phát sinh lượt mới,
không cộng lại usage/cost của request đã làm ấm cache. Latency thực thi Python/SQLite
vẫn được đo nhưng không dùng làm benchmark nhà cung cấp.

Test chạy cả thứ tự full→hint và hint→full, đối chiếu từng telemetry record với
SQLite đã đóng/mở đọc lại, và chặn default factory/socket connect.
`run_matrix()` mặc định dùng memory DB; nếu truyền `db_path`, dùng đường dẫn DB **mới**.

## Phạm vi nghiệm thu

Minh họa phần kiểm được cache→router→chain (week06) và lưu/tra cache (week05),
không thay demo tích hợp rộng AP041, không sửa pipeline/cache/store hay file bị pin.
Không đánh giá semantic paraphrase, threshold, false hit, concurrency, eviction,
live API, giá/usage thật hoặc chất lượng routing/toán. AP013 vẫn là audit namespace;
đây là ví dụ thực thi bổ sung, không nghiệm thu semantic cache production.
