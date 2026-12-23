# AP539 — Weighted BCE score không mặc nhiên là xác suất correctness

Chạy offline từ root repo:

```bash
.venv/bin/python examples/phobert_pos_weight_scores_offline.py
.venv/bin/python -m pytest tests/test_phobert_pos_weight_scores_offline.py -q
```

Chỉ dùng NumPy/pandas và fixture xác định, không seed ngẫu nhiên, torch, API,
checkpoint hoặc training. File mới được tạo theo brief; không cần file đầu vào.

## Nghiệm population lý tưởng

Với từng tầng và một x cố định, đặt `p=P(Y=1|x)` là xác suất correctness
Bernoulli gốc và `w>0` là trọng số **chỉ hạng positive** (`pos_weight`), không
phải nhân cùng một trọng số cho toàn bộ BCE. Với `q=sigmoid(z)`:

`L(q) = -w*p*log(q) - (1-p)*log(1-q)`.

`dL/dq = -w*p/q + (1-p)/(1-q)` cho nghiệm
`q* = w*p/(1-p+w*p)`; ở `0<p<1`,
`z* = logit(p)+log(w)` và
`d²L/dz² = (w*p+1-p)*q*(1-q)>0`.
Do đó đây là cực tiểu duy nhất, không chỉ là một nghiệm dừng.
Biên p=0 hoặc 1 có optimum score tại biên (logit tiến ra vô cực).
Chương trình kiểm đạo hàm số bằng loss logaddexp độc lập với công thức q*;
test còn đối chiếu BCE trực tiếp và loss tại các logit lân cận.

Phép nghịch đảo lý tưởng là `p=q/(w*(1-q)+q)`, tương đương
`logit(p)=logit(q)-log(w)` ở miền trong. Weight=1 là đối chứng đồng nhất.
Weighted score không cần cộng thành 1, không dùng softmax.

## Fixture ba tầng và routing minh họa

Cả ba case giữ nguyên p `(0.60, 0.75, 0.90)` theo thứ tự local/flash/pro.
Đây là p **có điều kiện tại x**, không phải tỷ lệ positive toàn train.
Weights là hằng số minh họa, không ước lượng từ fixture. Trong training,
`neg/pos` theo tầng được tính trên nhãn train hợp lệ; tỷ lệ marginal đó không
đồng nhất với p tại từng x. Ví dụ w có thể nhỏ hơn hoặc lớn hơn 1.

Ngưỡng cố định `0.70`: chọn local đầu tiên nếu đạt, rồi flash, còn lại pro
(pro cũng là fallback, không có nghĩa pro đạt ngưỡng). Không đổi nhãn routing.

| case | weights local/flash/pro | weighted scores (xấp xỉ) | route gốc → weighted → nghịch đảo lý tưởng |
|---|---|---|---|
| unit_control | 1 / 1 / 1 | .6000 / .7500 / .9000 | flash → flash → flash |
| promote_local | 3 / .5 / .25 | .8182 / .6000 / .6923 | flash → local → flash |
| suppress_early | .5 / .5 / 2 | .4286 / .6000 / .9474 | flash → pro → flash |

Bảng pandas in 9 dòng: p gốc, weight, logit/score weighted, p nghịch đảo,
quyết định đạt ngưỡng từng tầng và routing theo từng bộ score.
Hai witness đổi routing dù correctness nền không đổi. Không có outcome thực
để tuyên bố accuracy, lợi ích chi phí hoặc chất lượng model tăng/giảm.

## Không thay thế calibration theo tầng

Đây là biến dạng population do **hàm mục tiêu có trọng số**, khác với bước
fit/đánh giá calibration theo tầng bằng outcomes validation đại diện, độc lập
với train và không tune trên test. Mô hình hữu hạn có thể không đạt optimum,
có regularization, lệch phân phối, missingness/selection theo tầng và sai số
ước lượng; trừ `log(w)` không tự giải quyết các vấn đề đó. Nếu missingness
phụ thuộc correctness sau khi điều kiện hóa x, p học được còn có thể là p
trong tập quan sát thay vì p đích. Không ép missing thành negative.

**Không áp phép nghịch đảo vào checkpoint thật, không khuyến nghị tự động sửa
score hay threshold.** Đây không phải một lần fit calibration, cũng không
phải chứng nhận checkpoint calibrated. Weight=1 cũng không chứng nhận model
thật calibrated. Mỗi tầng vẫn cần quy trình calibration và đánh giá riêng.

Chỉ bổ sung bằng chứng offline cho week04:22 (BCE/pos_weight) và :49
(phân biệt calibration), không tick training/Kaggle/calibration thật.
Giữ nguyên `src/routers/{base,phobert,threshold}.py` và notebook training.
