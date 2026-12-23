# T4w6 — Kiểm toán checklist tuần 6 (đề xuất tick)

Phạm vi: từng ô checklist ngày 1–7 và bàn giao cuối tuần; chỉ đọc. A = artifact/kết quả thật; B = code/test offline hoặc chưa đủ chắc; C = không thấy bằng chứng. Dòng B không chứng minh chạy live. `report/results/` không tồn tại tại repo được dò. Checklist chưa được tick.

| Tuần | Ô | Nhóm | Bằng chứng/đường dẫn | Còn thiếu |
|---|---:|:---:|---|---|
| 6 | 22 | B | `tests/test_proxy_pipeline.py; report 145900...` | Live/model-backed execution and real test-set measurements absent. |
| 6 | 28 | B | `tests/test_proxy_pipeline.py; report 145900...` | SQLite contract tested offline; no observed live request artifact. |
| 6 | 32 | B | `tests/test_proxy_app.py; tests/test_proxy_openai_compat.py` | Endpoint contract tested with mocks; live curl/SDK evidence absent. |
| 6 | 34 | B | `tests/test_proxy_app.py` | Stats endpoint logic exists; no live usage/latency artifact. |
| 6 | 35 | B | `tests/test_proxy_app.py` | Health contract tested offline; no live server evidence. |
| 6 | 36 | B | `tests/test_proxy_openai_compat.py` | Compatibility test exists; no real curl/OpenAI SDK run evidence found. |
| 6 | 40 | B | `demo/app.py; tests/test_demo_app.py` | UI logic exists; report says gradio not installed/live UI not run. |
| 6 | 41 | B | `demo/app.py; tests/test_demo_app.py` | Badge/trace rendering covered offline; no live UI artifact. |
| 6 | 42 | B | `demo/app.py; tests/test_demo_app.py` | Comparison code/test exists; no live comparative run artifact. |
| 6 | 43 | B | `demo/app.py; tests/test_demo_app.py` | Stats integration exists; no live UI/API evidence. |
| 6 | 44 | B | `demo/app.py; tests/test_demo_app.py` | 10 demo questions documented/tested offline; no live demo run. |
| 6 | 48 | B | `eval/benchmark_live.py; tests/test_benchmark_live.py` | Runner/test only; no one-shot live test-set results. |
| 6 | 51 | B | `eval/benchmark_live.py; tests/test_benchmark_live.py` | Metrics implemented; no actual live measurements. |
| 6 | 52 | B | `eval/benchmark_live.py; tests/test_benchmark_live.py` | Bootstrap implementation tested; no real benchmark CI artifact. |
| 6 | 53 | B | `eval/benchmark_live.py; report 153524...` | Simulation comparison implemented; live side absent. |
| 6 | 54 | B | `tests/test_benchmark_live.py` | Expected plot names tested, but no final plot artifacts found. |
| 6 | 58 | C | `No video artifact located in searched docs/reports` | No recorded video evidence found. |
| 6 | 59 | B | `README.md` | Run instructions exist; reproducible live results/setup evidence absent. |
| 6 | 60 | A | `Dockerfile; docs/2026-12-18/reports/112545-049947-autopilot-run.md` | AP015 independent review PASS; code/artifact exists (not a live deployment). |
| 6 | 61 | C | `No week-6 final results table found` | No final test-set result evidence. |

## Tổng theo tuần

Tuần 6: A = 1, B = 17, C = 2 (20 ô).

Ghi chú: report 13/12 ghi rõ chưa cài Gradio, chưa chạy HTTP live, chưa quay video và chưa chạy benchmark one-shot trên test. Ô Dockerfile là A vì artifact cụ thể kèm review độc lập, dù không phải kết quả live.
