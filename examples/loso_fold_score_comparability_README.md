# AP451 — thang điểm LOSO (offline)

Notebook: [`../notebooks/loso_fold_score_comparability_offline.ipynb`](../notebooks/loso_fold_score_comparability_offline.ipynb).
Logic trình bày dùng chung: `notebooks/loso_fold_score_comparability_view.py`.
Import harness fit LOSO hiện hành và bộ phân rã cặp AP299; không sửa helper nào.

AP6044 cấp phạm vi rõ ràng cho helper trình bày trên và review tĩnh toàn bộ helper;
việc cấp phạm vi mới không hợp thức hóa hồi tố việc AP451 tạo file ngoài phạm vi.
Regression bổ sung kiểm hệ số cố định, mọi so sánh cặp trong fold (kể cả tie),
ID chuỗi và ba cách tổng hợp AUC từ bảng fold.

Fixture cố định seed 451: 28 ID synthetic, bốn nguồn/fold kích thước 4/6/8/10,
mỗi fold hai lớp. Bốn classifier thực sự fit độc lập. Nhân chứng ghép cùng ID
trước/sau `t_f(s)=0.1*s+b_f`, với b khóa trước là 0/0.25/0.50/0.75.
Không tìm phép biến đổi theo nhãn, không fit calibration. Trạng thái `not_reviewed`.

Notebook assert AUC từng fold và macro giữ nguyên nhưng pooled đổi; phân rã
54 cặp nội bộ và 142 cặp xuyên fold (196 tổng), với concordant/discordant/ties.
Macro, trọng số theo số dòng, trọng số theo số cặp và pooled có mẫu số khác nhau.
Điểm predict_proba cùng [0,1] không tự bảo đảm calibration chung giữa model.
Không diễn giải là metric nào thắng hoặc là nghiệm thu trên nhãn thật.
AP419/AP427 nghiên cứu nguồn một lớp; AP299/AP304 phân rã nguồn nhưng không phải
nhân chứng điểm thực từ các model LOSO fit riêng như ở đây.

Chạy tại gốc repo, không mạng/API/dữ liệu thật:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/loso_fold_score_comparability_offline.ipynb
.venv/bin/python -m pytest tests/test_loso_fold_score_comparability_notebook.py
git diff --check
```

Test kiểm oracle cặp độc lập, membership fit/eval, bất biến cho biến đổi chung,
kernel mới có chặn network, gọi đúng harness, giá trị bar và saved JSON/hash.
Không thay metric, calibration, gold, split hoặc threshold production.
