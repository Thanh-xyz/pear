# AP265 — notebook tail dependence

Mở `notebooks/91_chain_tail_dependence_offline.ipynb`, Run All với kernel Python của `.venv`.
Notebook import `examples.chain_tail_latency_offline.run_example` đúng hai lần
(`missing=False/True`); không sửa lịch hoặc quantile của AP208.

- 200 requests / 600 traces / 6 step rows / 2 summary rows mỗi mode.
- p95 request aligned/disjoint = 30/12 giây; tổng step p95 = 30/30 giây.
- Missing mode: 99/100 known requests mỗi schedule, analyze 99/100 known calls,
  hai bước khác 100/100. Không impute zero.
- Hai panel phân bố đếm request known theo tổng giây, legend có mẫu số.
- `filter_cached` chỉ lọc bản sao pandas theo schedule/step, không gọi chain;
  step filter trên request totals bị từ chối để tránh diễn giải sai tổng.
- Hash SHA-256 schedule actual ordered traces giữ null; hash harness và
  `not_reviewed` được lưu trong output. Lịch cố định nên seed không áp dụng.

Đây là **synthetic serial telemetry**, không phải wall-clock đo được hay benchmark
deployment. Không mạng, không sleep, không API, không CI thực nghiệm. Missing có
thể làm quantile known khác quantile toàn bộ. Không kết luận tổng p95 luôn là cận trên.
Không nghiệm thu week05 p50/p95 deployment hay week06 test-once/wall-clock/CI.

Kiểm: `.venv/bin/python -m pytest tests/test_chain_tail_dependence_notebook.py tests/test_chain_tail_latency_offline.py -q`
và `.venv/bin/jupyter nbconvert --to notebook --execute notebooks/91_chain_tail_dependence_offline.ipynb --inplace`.
