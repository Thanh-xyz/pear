# AP396 — giao diện notebook cho harness AP191

Mở [notebook](../notebooks/error_sampling_stability_offline.ipynb), chọn kernel
Python của `.venv`, Restart Kernel and Run All. Từ repo:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/error_sampling_stability_offline.ipynb
.venv/bin/python -m pytest tests/test_error_sampling_stability_notebook.py tests/test_error_sampling_stability_offline.py
git diff --check
```

Notebook import `compare_sampling`, `SEEDS`, fixture và thứ tự sampler/route từ
[harness hiện có](error_sampling_stability_offline.py); không chép sampler,
không đổi audit/gold. Chi tiết phương pháp: [AP191](error_sampling_stability_README.md).
Không dataset thật, API, ghi packet hoặc chấm tay. Seed cố định 7/19/42/101/2026;
mọi lần đều ngân sách 30 under-route / 20 over-route, không chọn seed đẹp nhất.

432 dòng synthetic; bảng summary 20 dòng, membership 500 lượt chọn (không phải
500 ID khác nhau), overlap 40 cặp seed trong từng sampler/route. Chỉ preview
10 lượt chọn, không dump fixture. Hash fixture và harness được lưu trong output.
Requested/available/selected/shortfall là số dòng; mẫu số coverage là 5 nguồn
under-route hoặc 4 nguồn over-route. Bảng capacity 12 dòng giữ cả sáu bucket,
bảng ineligible riêng có 3 dòng route/source. `source_missing=True` khác chuỗi
literal `<missing>`; không dùng sentinel hiển thị để gộp nhóm.

Hai figure có caption, legend, trục [0,1], đơn vị và mẫu số: coverage theo tất cả
seed; Jaccard ID theo mọi cặp seed. Intersection/union có bảng đối soát riêng.
Các biến bảng giữ nguyên DataFrame harness; test đối chiếu semantic, chiều cao
bar, seed, ngân sách, source identity, nonmutation, socket bị chặn và clean kernel.
`membership_view` chỉ trả bản sao lọc, seed mặc định là seed đầu đã khóa;
lọc metadata thiếu bằng `source_missing=True`, literal bằng `source='<missing>'`.

**Giới hạn:** độ phủ tốt không phải đại diện phân bố nguồn hay ước lượng prevalence
lỗi toàn tập; overlap cao không chứng minh review tốt. Nguồn singleton có thể lặp
ID. Không suy CI quần thể từ các seed. Mọi mẫu vẫn `not_reviewed`, số review người
đã làm bởi notebook là 0. Công cụ không tick thay hai ô review tay tuần 7 dòng
18–19 (30/20), cũng không hoàn tất ma trận toàn tập dòng 13. AP311 là phân tích
selection-bias/prevalence khác, không bị thay thế hoặc sửa ở task này.
