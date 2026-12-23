# AP631 — khóa HTML routing denominators (offline)

Chạy từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest tests/test_route_label3_denominators_output_regression.py tests/test_route_label3_denominators_notebook.py -q
git diff --check
```

Test mới parse đủ **10 bảng HTML đã lưu**, chạy lại cả notebook bằng kernel mới
(xóa output trong bộ nhớ trước chạy), đối chiếu toàn bộ cell text với output lưu,
và kiểm cả hai bằng oracle hand-count độc lập, không gọi helper để tạo expected.
Không ghi đè notebook, không sửa view/helper hay module production.

Oracle khóa coverage bảy scenario và bốn nguồn, ba excluded witnesses, bốn ma
trận được hiển thị, 49 dòng fractions overall, 28 dòng fractions theo nguồn và
witness correctness. Ma trận full là `[[1,1,2,1],[1,1,1,1],[1,1,1,1]]`;
hàng predicted tier 0–2, cột routing label 0–3. Coverage full 13/16, excluded 3.
Exact/under/over có tử số 3/4/3, mẫu số all-valid 13 và conditional-solvable 10.
Label3 là nhóm riêng; empty, only_unknown và only_label3 không tương đương.
Mẫu số 0 hiển thị `unknown/null`; 0/3 là số 0 thực. Witness label0/tier2 có
`correct_local=True`, `correct_pro=False`, `review_status=not_reviewed`: không
suy correctness từ routing label.

Negative controls dựng HTML hỏng và parse lại: transpose ma trận, loại label3
khỏi valid, thay denominator 13→10 kèm rate nhất quán, đổi null thành 0 và đổi
correctness witness đều phải bị oracle từ chối. Chỉ bỏ qua thuộc tính style/UUID;
không bỏ qua cell, nhãn trục hay chữ số hiển thị (rate sáu chữ số thập phân).
Sentinel nguồn `<missing>` hiện được Styler ghi dưới dạng tag chưa escape;
parser giữ nguyên sentinel này, không gộp với chuỗi rỗng hay `unknown`.

Đây là kiểm chứng synthetic/offline cho week07:13–17, **không phải held-out
test**, không gọi API, không thu nhãn, không sửa gold/split và **không phải
review tay 30/20 câu**. Dữ liệu test thật và đọc tay week07:18–19 vẫn mở.
Không kiểm lại marginal bounds của AP623. Provenance paths được khóa và giá trị
hash fresh được đối chiếu SHA-256 của file hiện tại (cho phép display rút gọn).
Hash saved là provenance lịch sử, không buộc bằng hash fresh: `eval/error_analysis.py`
đã đổi từ prefix `ba011cdb` sang `fe0761e5`, trong khi chín bảng dữ liệu vẫn
khớp. Không coi hash bị rút gọn trong HTML là bằng chứng toàn vẹn của toàn bộ
nguồn. Notebook gốc vẫn giữ nguyên.
