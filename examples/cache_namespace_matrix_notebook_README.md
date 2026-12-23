# AP566 — notebook ma trận cache namespace

Tái tạo từ repository root, không cần key/server/DB job:

```sh
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_namespace_matrix_offline.ipynb
.venv/bin/python -m pytest tests/test_cache_namespace_matrix_notebook.py tests/test_cache_namespace_example.py -q
git diff --check
```

Mở [notebook](../notebooks/cache_namespace_matrix_offline.ipynb), chọn kernel của `.venv`, Restart Kernel and Run All rồi lưu. Notebook hỗ trợ cwd root hoặc `notebooks/`. Dùng môi trường repo có pandas, nbformat, Jupyter và dependency của harness; không tải thêm model.

Notebook import `examples.cache_namespace_offline.run_matrix` (AP098), chạy hai thứ tự full→hint và hint→full, mỗi thứ tự một SQLite `:memory:` mới. Không sao chép pipeline/router/cache; không thay chính sách runtime. [Hợp đồng harness](cache_namespace_README.md).

## Output và kiểm chứng

- Provenance: SHA-256 fixture (question, thứ tự, DB mode) và helper/pipeline/store/cache; seed null vì deterministic, review status `not_reviewed`, giá provider null.
- Bốn bảng pandas: tổng từng thứ tự, 16 request full→hint, 16 request hint→full, đối soát theo order/mode/label. Không có biểu đồ hay latency benchmark.
- Mỗi request có mode, auto/force, tier, cached, route_reason, generation/router delta và cộng dồn. Số call là số lượt, không phải ms; tổng reset giữa hai lần chạy.
- Mỗi thứ tự: 16 request, 8 hit, 11 fake generation/factory call, 2 fake router call. Assert marker đúng mode, cache hit không gọi model/router và auto sau force dùng chính nội dung/tier vừa ghi.
- Test chạy tất cả code cell với network/DNS/bind/listen/default model factory bị chặn; đối chiếu dataframe với report thật, source hash và output Run All đã lưu. Bộ test harness bổ sung đối chiếu SQLite persisted. Không dùng kernel subprocess trong test vì kernel cần socket IPC; nbconvert riêng kiểm kernel sạch.

**Bypass lookup ≠ cấm ghi cache:** force bỏ lookup/router nhưng request hợp lệ, không lỗi/không rỗng có thể ghi/ghi đè cache theo mode. Đây là quan sát implementation hiện hành, không chính sách mới; nhánh lỗi/đáp án rỗng không được notebook nghiệm thu. Hint/pro có 4 generation C3-mix, full/pro C1 có 1. Không có namespace theo tier/force trong fixture.

Đây là **rehearsal synthetic**, không phải latency benchmark, production safety, chất lượng semantic cache, mô hình hoặc toán. Fake usage/cost không phải giá thật. Phạm vi week06 cache→router→chain và tái tạo; không lặp AP118 tour hay AP490 HTTP faults. Chưa thay kiểm thử live hoặc independent review.
