# AP710 — caller alias walkthrough (offline)

Mở [notebook](../notebooks/cache_caller_alias_walkthrough_offline.ipynb), Run All từ
kernel sạch. Logic giao diện ở [view](../notebooks/cache_caller_alias_walkthrough_view.py)
gọi `src.cache.SemanticCache` thật, không encoder/network, không đổi threshold mặc định.

21 can thiệp độc lập: metadata dict/list và embedding đầu vào; metadata dict/list,
embedding ghi trực tiếp/bật writeable, answer/tier trên entry từ put, exact get,
semantic get. 9 can thiệp chỉ đổi bản sao; 12 bị từ chối. Bảng giữ payload trước/sau,
biến ngoại vi trước/sau và exact/semantic đối chứng không can thiệp. Không sửa private
fields hoặc thử bypass có chủ đích qua object.__setattr__; metadata chỉ là dict/list
thông thường theo hợp đồng deepcopy, không có custom copy hooks.

Ledger đếm 184 get thật: 168 trước/sau ở 21 case × 2 subject × 2 mode × 2 phase,
12 get để lấy alias, 4 get cho đối chứng put hợp lệ riêng. Mỗi cache đối soát
ledger với hits + misses; mutation và put không được tính là lookup. Đối chứng put
đổi answer/tier/metadata hợp lệ ở cả exact và semantic, vector giữ nguyên; không
lặp fault injection hay thử vùng lân cận thay thế của AP706.

Minh chứng chỉ đóng tiểu mục cô lập payload của [week05:55](../docs/templates/weeks/week05.md#L55),
hỗ trợ [week06:22](../docs/templates/weeks/week06.md#L22). Không chứng nhận thread-safety,
chất lượng hit, gold/dataset, pipeline end-to-end hoặc latency thật. Fixture synthetic
cố định có SHA-256 và source hash trong output, `review_status=not_reviewed`.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_caller_alias_walkthrough_offline.ipynb
.venv/bin/python -m pytest tests/test_cache_caller_alias_walkthrough_notebook.py tests/test_cache_entry_isolation.py -q
.venv/bin/python -m py_compile notebooks/cache_caller_alias_walkthrough_view.py
git diff --check
```

Bằng chứng và hash: [AP710/report.md](../data/processed/autopilot/20261222-sol2/artifacts/AP710/report.md).
