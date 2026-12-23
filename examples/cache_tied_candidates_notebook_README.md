# AP432 — notebook đối chứng hòa cosine

Mở [notebook](../notebooks/cache_tied_candidates_offline.ipynb), Run All từ kernel sạch.
Notebook import nguyên trạng [harness AP347](cache_tied_candidates_offline.py), không chép
logic cache, không sửa tie policy, không fit theta. Fixture literal, seed=null (không dùng RNG),
synthetic / not_reviewed. Hash fixture canonical JSON, source harness và cache được lưu trong output.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/cache_tied_candidates_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_cache_tied_candidates_notebook.py tests/test_cache_tied_candidates_offline.py
git diff --check
```

## Bằng chứng bổ sung week05:55–56

- Bảng 6 ứng viên theo 3 case và cosine từ reference harness trên từng singleton.
- 18 lookup = 3 case × 3 theta × 2 thứ tự chèn; hiển thị entry, answer, similarity và đúng/sai.
- Case conflicting_tie giữ cùng entry set nhưng payload 11/24 cùng cosine 1; bảng ghi winner thật.
  Không khẳng định first/last-in ổn định giữa NumPy/platform; số winner được quan sát trong output.
- Có consistent-tie và unique-maximum controls của AP347; thêm 6 exact-hit control qua public API,
  dùng cùng fixture nhưng query chính xác text entry tổng, không thêm quy tắc lookup.
- Một figure 3 panel, trục theta không đơn vị; trục Y số lookup, bắt đầu 0; mỗi nhóm mẫu số 2.
  Bảng reference abstain chỉ minh họa: abstain không được tính đúng và precision không trả lời là null.

Test đối chiếu JSON output Run All với AP347 mới chạy, kiểm bảng/PNG, exact-hit và provenance.
Không yêu cầu platform phải chọn winner cố định khi hòa. Similarity cao/theta cố định không chứng nhận
correctness; không chọn theta triển khai. Hai thứ tự không phải mẫu độc lập, không tính CI.
Chưa thay thế bộ cặp validation thật 100 câu, không tick hoàn tất tuần 5, không suy metric thực tế.
Không gọi live API; usage/cost provider unknown/null.
