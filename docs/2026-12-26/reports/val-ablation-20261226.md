# Phụ lục: hiệu chỉnh xác suất và ba ablation trên validation

**AP9805 · week07 · WARN** — 26/12/2026, 10:35 ICT (03:35 UTC), run-id `val-ablation-20261226`. Phụ lục phân tích các bảng đã xuất, không phải lần chạy mới.

**Phạm vi.** Dùng 475/493 dòng val (96,35%); loại 18 dòng, không điền nhãn thiếu. Nguồn: [calibration.csv](../../../report/results/val-ablation-20261226/calibration.csv), `method=raw`, cột `n/n_val, coverage`; số loại bằng hiệu hai mẫu số, khớp [manifest.json](../../../report/results/val-ablation-20261226/manifest.json) `expected_panel.excluded`. Có **0 dòng test** trong phân tích (`split=val` ở mọi bảng; manifest `scope`), không có kết quả test. Các số dưới đây làm tròn từ CSV; thông tin cách fit lấy từ `tables.<tên bảng>.scope` trong manifest. Mỗi thí nghiệm có đối chứng riêng. AUC local đo xếp hạng, không cho biết APGR, ngưỡng tối ưu hay hiệu quả triển khai.

## 1. Calibration: xác suất và thứ hạng trả lời hai câu hỏi khác nhau

Nguồn: `calibration.csv` dòng 2–4, khóa `method`, cột cùng tên với bảng dưới. Mỗi dòng có `n=475, seed=42, bins=10, n_splits=5`. Không có CI trong bảng này.

| method | ece ↓ | brier ↓ | auc ↑ |
|---|---:|---:|---:|
| raw | 0,0593 | 0,2378 | 0,6346 |
| platt | 0,0403 | 0,2356 | 0,6323 |
| isotonic | 0,0696 | 0,2324 | 0,6256 |

`raw` đánh giá mô hình logistic BGE-M3 cố định (`C=1`, manifest `tables.calibration.scope`). Platt và isotonic dùng **cross-fitting theo nhóm ngay trên val**: mỗi nhóm được dự đoán bởi bộ hiệu chỉnh học từ các fold còn lại. Vì vậy, điểm gộp ngoài fold không phải đánh giá độc lập một bộ hiệu chỉnh cố định trên dữ liệu mới. Các fold dùng ánh xạ khác nhau nên thứ hạng gộp có thể đổi.

ECE đo độ lệch giữa xác suất dự báo và tần suất quan sát theo bin; Brier đo sai số bình phương xác suất trên từng mẫu. Platt có ECE thấp nhất, isotonic có Brier thấp nhất nhưng ECE cao hơn raw. Cả hai có AUC thấp hơn raw theo ước lượng điểm. Không có cơ sở từ bảng này để khẳng định một phương pháp tốt nhất cho mọi tiêu chí.

## 2. Kích thước train: trung bình tăng nhưng từng seed không nhất thiết tăng

[ablation_train_size.csv](../../../report/results/val-ablation-20261226/ablation_train_size.csv) dòng 2–5, khóa `fraction`: tỷ lệ **nhóm** train cho logistic `lbfgs` trên BGE-M3 chuẩn hóa. `assigned_n=475`, `bootstrap_seed=20261226`; CI bootstrap ghép cặp theo nhóm val (`ci_low, ci_high`, mức danh nghĩa không ghi trong CSV). `apgr` trống nghĩa là chưa đo.

| fraction | mean_auc_local | CI |
|---:|---:|---:|
| 0.1 | 0,5524 | [0,5238; 0,5831] |
| 0.25 | 0,5928 | [0,5551; 0,6357] |
| 0.5 | 0,6216 | [0,5773; 0,6674] |
| 1.0 | 0,6347 | [0,5840; 0,6832] |

[train_size_by_seed.csv](../../../report/results/val-ablation-20261226/train_size_by_seed.csv) dòng 2–21, khóa `(fraction, seed)`, `n_val=475`. Mỗi ô là `n_train` dòng · `auc_local [ci_low; ci_high]`; số nhóm là `n_groups`. Cột cuối gộp các khóa có cùng kết quả.

| seed | 0.1 · 70 nhóm | 0.25 · 175 nhóm | 0.5 · 350 nhóm | 1.0 · 699 nhóm |
|---|---|---|---|---|
| 42 | 71 · 0,4946 [0,4445; 0,5446] | 181 · 0,5920 [0,5422; 0,6458] | 361 · 0,6356 [0,5846; 0,6872] | 724 · 0,6347 [0,5840; 0,6832] |
| 43 | 73 · 0,6368 [0,5883; 0,6861] | 180 · 0,6018 [0,5495; 0,6514] | 362 · 0,6205 [0,5729; 0,6718] | như trên |
| 44 | 73 · 0,6020 [0,5514; 0,6518] | 181 · 0,5999 [0,5524; 0,6483] | 365 · 0,6369 [0,5888; 0,6838] | như trên |
| 45 | 75 · 0,4788 [0,4246; 0,5267] | 180 · 0,5380 [0,4871; 0,5945] | 360 · 0,5927 [0,5419; 0,6444] | như trên |
| 46 | 73 · 0,5499 [0,4978; 0,6018] | 181 · 0,6325 [0,5850; 0,6821] | 364 · 0,6222 [0,5752; 0,6730] | như trên |

Ở `fraction=0.1`, kết quả của seed 43 và 45 khác xa nhau; riêng seed 43 giảm khi chuyển sang `0.25`. Khi dùng toàn bộ train, các seed không tạo ra các tập train độc lập. CI từng mức không phải CI cho chênh lệch giữa hai mức; đường cong chưa chứng minh lợi ích của từng lần tăng dữ liệu.

## 3. Đặc trưng: chưa tách được lợi ích của từng khối bổ sung

[ablation_features.csv](../../../report/results/val-ablation-20261226/ablation_features.csv) dòng 2–4, khóa `variant`; `n_train=724, n_eval=475, seed=bootstrap_seed=42`. Logistic `lbfgs` chuẩn hóa từng khối theo train. Δ và CI 95% lấy từ `delta_vs_embedding, delta_ci95_low/high`, luôn so với `embedding_only` trong bảng này.

| variant | n_features | auc_local | Δ [CI 95%] |
|---|---:|---:|---:|
| embedding_only | 1024 | 0,5651 | 0 [0; 0] (tự đối chiếu) |
| embedding_manual | 1046 | 0,5685 | +0,0034 [−0,0041; +0,0107] |
| embedding_manual_source | 1050 | 0,5714 | +0,0063 [−0,0014; +0,0139] |

Cả hai CI của phần tăng đều chứa 0: chưa chứng minh cải thiện, cũng **không chứng minh tương đương**. Biến thể thêm nguồn chỉ để chẩn đoán (`diagnostic_only=True`); CI của nó không đo riêng tác động của nguồn sau khi đã thêm đặc trưng thủ công.

**Giới hạn số học:** theo trích đoạn review AP9406 trong brief (`next-steps.md:3`), tái lập với float32/float64 có chênh lệch khoảng 0,00005 (WARN). Đây là ghi chú review, không phải một cột CSV hay CI; chưa xác minh độc lập độ lệch này. Bảng giữ số theo bản xuất, không tự điều chỉnh.

## 4. LOSO: tác động khi bỏ một nguồn khỏi train

[ablation_loso.csv](../../../report/results/val-ablation-20261226/ablation_loso.csv) dòng 2–5, khóa `source`. Mỗi hàng so sánh logistic `liblinear` dùng toàn bộ train (`full_train.rows=724`) với mô hình bỏ nguồn, trên **cùng các dòng val của nguồn đó**. StandardScaler chỉ fit trên dữ liệu huấn luyện tương ứng. `seed=42`; cả ba đại lượng có `valid_bootstraps/requested_bootstraps=1000/1000` mỗi nguồn.

| source | train còn | val dùng / loại | Full [CI 95%] | LOSO [CI 95%] | Δ LOSO − Full [CI 95%] |
|---|---:|---:|---|---|---|
| math_vi | 584 | 131 / 17 | 0,5694 [0,4597; 0,6839] | 0,5262 [0,4083; 0,6408] | −0,0432 [−0,1093; +0,0207] |
| vigsm8k | 506 | 165 / 0 | 0,5516 [0,4579; 0,6384] | 0,5349 [0,4486; 0,6249] | −0,0168 [−0,0848; +0,0547] |
| vimathqa | 475 | 148 / 0 | 0,4606 [0,3636; 0,5573] | 0,4866 [0,3900; 0,5863] | +0,0260 [−0,0538; +0,1104] |
| vnhsge | 607 | 31 / 1 | 0,5458 [0,3333; 0,7546] | 0,3792 [0,1762; 0,5983] | −0,1667 [−0,3553; +0,0375] |

Cột đếm: `loso_train.rows, val.rows, excluded.rows`; các cột điểm và khoảng: `.value, .ci95` của `full_auc, loso_auc, delta_loso_minus_full`. `vnhsge` giảm mạnh nhất theo ước lượng điểm nhưng có mẫu val nhỏ nhất. CI của Δ vẫn bao gồm cả mức tăng nhẹ, như vậy chưa thể kết luận chắc chắn là suy giảm. Mọi CI của Δ đều chứa 0. Bỏ nguồn đồng thời làm giảm số dòng train, nên không tách được ảnh hưởng của quy mô khỏi thay đổi thành phần nguồn.

---

**Bàn giao và Git.** Đã dùng `wc -l`, `head`, `cut`, `rg -n` để đọc bảng và tài liệu; `sha256sum report/results/val-ablation-20261226/* report/draft.md` cho tiền tố khớp brief, SHA-256 của manifest là `02a4ba4ad42471d0d9924ac6e59a14888a77382a6b57543c97c0211f35ae9f91`. Hash CSV và đầu vào gốc tra `tables.*.sha256` và `inputs.*.sha256`; không kiểm lại dữ liệu gốc, không chạy pipeline, test hay notebook. `git status --short --branch` ghi nhận nhánh `feat/train-cv-diagnostics-and-fix-wave` có thay đổi sẵn, gồm cả draft. Worker chỉ thêm phụ lục này, không commit. Coordinator cần đối chiếu ghi chú AP9406 và cập nhật chỉ mục, progress, next-steps cùng checklist tuần; chưa xác minh các checkpoint đó.
