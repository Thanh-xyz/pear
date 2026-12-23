# AP338 — notebook đối chứng output-token offline

[Notebook](../notebooks/self_consistency_token_budget_offline.ipynb) nhập
`run_example` và `replay` từ [AP322](self_consistency_token_budget_offline.py),
không sao chép majority/replay, không sửa policy hay gold.

Chạy từ gốc repo (không cần key; notebook chặn socket connect trước import project):

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/self_consistency_token_budget_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_self_consistency_token_budget_notebook.py tests/test_self_consistency_token_budget_offline.py -q
git diff --check
```

12 hàng ID/schedule/policy, 30 completion ledger, bảng tổng hợp 4 nhóm (mỗi nhóm 3 ID),
một hình 2 panel so sánh output token và số lượt. Hai witness riêng hiển thị overshoot
5 token và usage unknown. JSON output là hợp đồng kiểm số liệu: test so cả saved
output và Run All kernel mới với example public, kiểm prefix/suffix, null và bảng/hình.

Fixture/hash cố định, không RNG; witness có hash riêng. Tất cả `not_reviewed`.
Giá giả định output-only 2 USD/triệu token, không phải giá provider. Usage unknown
giữ null, known subtotal không thay tổng. Threshold dừng sau completion, **không hard cap**.
Không consensus early stopping; cùng k khác token, cùng threshold không luôn bằng
token thực dùng. Toy correctness không là đánh giá model/nhãn thật; latency và chi phí
thật unknown. Phần week04 về latency cộng dồn vẫn cần đo riêng có hợp đồng live.
