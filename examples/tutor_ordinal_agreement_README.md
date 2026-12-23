# AP511 — Synthetic ordinal Tutor agreement (offline only)

Liên hệ [week05 rubric/đồng thuận, dòng 50–51](../docs/templates/weeks/week05.md):
đây chỉ là chuẩn bị minh họa phương pháp cho rubric 1–5 (correctness, clarity,
pedagogy, natural_vi), **không đóng yêu cầu chấm thật**, không gọi Gemini/judge,
không sửa evaluator/metric production hay packet thật. Hai phía là các mảng
điểm tự tạo có provenance synthetic, không phải human rating giả danh.

## Chạy

Từ gốc repo:

```sh
.venv/bin/python -m examples.tutor_ordinal_agreement_offline
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/tutor_ordinal_agreement_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_tutor_ordinal_agreement_offline.py tests/test_tutor_ordinal_agreement_notebook.py
```

Notebook import helper; Pearson/Spearman tái dùng `eval.chain_eval`, không chép
lại logic audit. Kappa chỉ có trong helper minh họa riêng, không đưa vào production.
Không có RNG (fixture xác định); SHA-256 ghi trong output. Mẫu tự chọn giữ
`not_reviewed`. Chọn config/mode/criterion trên kết quả cache, không gọi API.

## Hợp đồng và mẫu số

Outer join 1:1 theo ID chuỗi + config + mode + criterion, không ghép theo vị trí.
Từ chối khóa trùng, khóa rỗng, tiêu chí/mode lạ, bool và điểm không nguyên 1–5.
`None`/NA là thiếu, không phải điểm 0; số thực 2.0 không được ngầm ép thành 2.
Với dữ liệu nhập có missing, dùng dtype object hoặc nullable integer để giữ kiểu.
`n_union_keys` là hợp khóa quan sát ở ít nhất một phía, không phát hiện được ID
vắng ở cả hai phía nếu không có roster ngoài. `n_present_both` đếm khóa có hai
dòng, còn `n_pairs` chỉ đếm hai điểm hợp lệ. Báo missing mỗi phía và số cặp thiếu
riêng; missing hai phía có thể chồng nhau nên không cộng số missing để suy số cặp.

Confusion 5×5: hàng=phía A, cột=phía B, nhãn cố định 1–5, đơn vị=cặp điểm.
Các metric dùng cùng `n_pairs` trong MỘT config/mode/criterion; không gộp tiêu chí
thành quan sát độc lập, không bootstrap/CI hoặc thay đơn vị cụm (AP506), không
phân tích triệt tiêu bất đồng giữa các tiêu chí (AP494).

`W[i,j]=(i-j)^2/16`; `O=C/n`; `E=outer(row_counts,col_counts)/n²` từ tích phân bố
biên. `D_o=sum(W*O)`, `D_e=sum(W*E)`, `kappa=1-D_o/D_e`.
Khi `D_e=0`, kappa=null với lý do `zero_expected_disagreement`, không ép 0/1.
Không có cặp: null với `no_valid_pairs`. Pearson/Spearman null khi hằng.
MAE có đơn vị điểm rubric; exact agreement là tỷ lệ cặp bằng điểm; correlation,
kappa không đơn vị. Bình phương khoảng cách mặc định các mức 1–5 cách đều:
đó là lựa chọn trọng số minh họa, không chứng minh rubric là thang đo khoảng.

## Đối chứng

- systematic_shift: A=[1,2,3,4], B=[2,3,4,5], Pearson/Spearman=1 nhưng exact=0,
  MAE=1 điểm: liên hệ tuyến tính không đồng nghĩa bằng điểm.
- broad_margins/narrow_margins cùng exact=0.5, MAE=0.5 và cùng D_o, nhưng D_e
  và kappa khác vì phân bố biên. Narrow A hằng nên correlation không xác định.
- perfect_nonconstant có kappa=1; constant có exact=1 nhưng kappa=null.
- partial minh họa dòng vắng khác điểm thiếu: mỗi nhóm union=4, present_both=3,
  valid=2, missing mỗi phía=1; không điền giá trị thiếu.

Kappa không phải correctness toán học, không phải human agreement thật, không
có ngưỡng nghiệm thu từ fixture. Không suy chất lượng Tutor hay thiên vị judge
thật từ các mảng synthetic. Mọi bảng notebook đều có nhãn synthetic và mẫu số.
