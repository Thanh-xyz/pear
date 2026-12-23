# AP280 — giao diện notebook cho AP188

Mở [notebook](../notebooks/llm_fewshot_order_offline.ipynb), chọn kernel Python
của `.venv`, rồi Run All từ repo root hoặc `notebooks/`.
Notebook gọi trực tiếp `examples.llm_fewshot_order_offline.run_experiment` hai
lần (query gốc và đảo), không đổi helper, router, prompt production hay threshold.
Không cần API/key/dataset thật. Không chọn một thứ tự thắng.

Các view: sáu thành viên train synthetic cùng hash từng ví dụ/toàn bộ/query;
ba thứ tự; 16 cặp theo `(mode, id)` so với original; bảng lỗi/fallback;
biểu đồ fraction chuyển tầng với tử số/mẫu số 4 query mỗi mode/order;
telemetry unknown là JSON null; `filter_cached(id, mode, order)` không gọi lại helper.
Control: 0/8 đổi tầng; sensitive: 4/8; 24 observations mỗi chiều, 12 fallback.
Latency 0.001 s/call chỉ là hằng số mô phỏng, không phải latency model đo thật.
Cost/token unknown không được xem là 0. Mọi mẫu mặc định `not_reviewed`;
toàn bộ kết quả `synthetic_only`, không có gold đã review.

Kiểm:

```bash
.venv/bin/python -m pytest tests/test_llm_fewshot_order_notebook.py tests/test_llm_fewshot_order_offline.py
git diff --check
```

Test thực thi kernel sạch, kiểm output lưu HTML/PNG, spy lời gọi helper,
chặn socket/DNS/default client trên đường code notebook, đối chiếu payload
và ghép ID khi đảo query; kiểm filter chỉ đọc cache và null telemetry.
Jupyter kernel dùng local IPC; chặn mạng áp dụng riêng khi thực thi code cell
trong process test để không cản kernel startup.

Chỉ hoàn thiện bằng chứng **giao diện offline week04:31–33**. Không đóng
week04:34: vẫn chờ API/nhãn thật/validation thật. Không kết luận độ nhạy,
độ ổn định, chất lượng routing hoặc overhead của model thật.
