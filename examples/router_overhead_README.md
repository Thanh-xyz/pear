# Router overhead: ví dụ tái lập hoàn toàn offline (AP101)

Chạy từ repo root, không cần key, model hoặc network:

```bash
.venv/bin/python -m examples.router_overhead_offline
.venv/bin/python -m pytest tests/test_router_overhead_example.py tests/test_proxy_router_accounting.py -q
```

Wiring thật: `LLMRouter(client_factory=fake_router)` → `ProxyPipeline(client_factory=fake_solver)`
→ `RequestStore(:memory:)`. Không sửa accounting AP058, parser AP026 hoặc module AP096.
Cache tắt; không cascade; Pro dùng C1 nên một solver call. Mỗi router tier dùng một
pipeline/store suốt năm request, cùng câu `Tính 12 + 35.` và difficulty fixture 3.
Difficulty là phản hồi giả để chọn Flash ở threshold 0.5, không phải nhãn đã đánh giá.
Parse lỗi trả Pro theo chính sách hiện hành, không phải difficulty 3 hoặc model trả lời sai.

## Bảng đối soát

Mọi khoản tiền dưới đây là **USD giả lập tùy ý, khác 0**, không phải báo giá Local/Flash/Pro.
`null` là unknown, không phải miễn phí. `0` ở bypass là xác minh không có router call.
Số call lấy từ ledger của `generate`, không suy từ tầng cuối. `repeat` chạy lại nguyên
câu hỏi và thay router fixture cost để phát hiện việc dùng lại observation trước.

| router_tier | scenario | solver tier | router_calls | solver_calls | router_cost | solver_cost | total_cost |
|---|---|---|---:|---:|---:|---:|---:|
| local | valid | flash | 1 | 1 | .001 | .020 | .021 |
| local | repeat | flash | 1 | 1 | .002 | .020 | .022 |
| local | usage_unknown | flash | 1 | 1 | null | .020 | null |
| local | parse_fallback | pro | 1 | 1 | .004 | .020 | .024 |
| local | force_bypass | flash | 0 | 1 | 0 | .020 | .020 |
| flash | valid | flash | 1 | 1 | .003 | .020 | .023 |
| flash | repeat | flash | 1 | 1 | .006 | .020 | .026 |
| flash | usage_unknown | flash | 1 | 1 | null | .020 | null |
| flash | parse_fallback | pro | 1 | 1 | .012 | .020 | .032 |
| flash | force_bypass | flash | 0 | 1 | 0 | .020 | .020 |

Mỗi dòng kiểm `router_cost + solver_cost = total_cost = pipeline_cost = store_cost`
(unknown lan truyền). Token input/output/thinking cũng đối soát với SQLite. Router
telemetry history được chèn sẵn một entry giả cost 999 để bắt lỗi cộng lịch sử.
Store mỗi tier có 5 request, 1 unknown; tổng toàn bộ unknown, phần tổng các request
biết cost là .087 (local) và .101 (flash). Phần known này **không** bao gồm solver .020
của request unknown, vì store chỉ lưu tổng theo request, không lưu từng thành phần.

JSON `x_router` là bảng diễn giải của **ví dụ**, không tuyên bố proxy HTTP có trường
hay header mới. Nó tách tier/cost/bypass khỏi solver tier và cost tổng; không được
cộng `x_router.cost_usd` lần nữa vào `pipeline_cost` vốn đã bao gồm router.

## Latency và giới hạn

`synthetic_logged_latency` có đơn vị giây: router [9], solver [17], bypass router [].
Đó là số ghi trên phản hồi giả; không sleep, không cộng vào latency pipeline.
`measured_in_process_wall_clock_ms` là cột riêng đo thực thi Python cục bộ (router/request),
không cố định giữa các lần chạy và **không** dùng so sánh tốc độ triển khai local/flash.
Không có catalog, inference thật, benchmark hay giá thật được xác minh: tất cả unknown.
Ví dụ đóng phần minh họa offline week04:34–35/week06:32, không nghiệm thu triển khai live.
