# AP390 — đọc metric khi chỉ đổi prevalence

[Notebook](../notebooks/ablation_class_prevalence_offline.ipynb) gọi trực tiếp
[harness AP315](ablation_class_prevalence_offline.py), không sao chép logic audit.
Chạy từ repo bằng `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/ablation_class_prevalence_offline.ipynb`.
Kiểm bằng `.venv/bin/python -m pytest tests/test_ablation_class_prevalence_notebook.py tests/test_ablation_class_prevalence_offline.py -q`.

## Đã đóng: phần diễn giải offline

8 ID synthetic, target và hai cột score cố định; threshold minh họa 0.5 không đổi.
Ba prevalence 0.2/0.5/0.8 chỉ đổi trọng số lớp, tổng mass luôn 8.
Notebook lưu bảng mỗi ID/score/trọng số, confusion counts có trọng số,
6 dòng metric và một figure 4 panel có đơn vị fraction, trục và legend.
ROC-AUC đều 0.75; precision và average precision tăng theo prevalence.
Accuracy embedding_only là 0.55/0.625/0.70, embedding_manual luôn 0.50.
Accuracy phụ thuộc prevalence nói chung nhưng không nhất thiết đổi ở mọi fixture.
Precision đối soát TP/(TP+FP), accuracy đối soát (TP+TN)/8;
ranking AUC/AP kiểm độc lập bằng integer replication trong test.
Điểm vẽ được kiểm khớp bảng, không chọn winner và không refit.

`average_precision_is_apgr=false`: average precision nhị phân không phải APGR.
Giới hạn label-shift synthetic: giữ nguyên phân bố score có điều kiện theo lớp,
không chứng minh khả năng tổng quát hóa khi score/domain cũng thay đổi.
Mẫu mặc định `not_reviewed`; provenance có fixture/harness SHA-256, phiên bản
thư viện, seed null (deterministic), usage/cost null (unknown).
Notebook chặn socket outbound trước khi gọi harness, không tải dữ liệu hoặc gọi API.
Guard không phải sandbox hệ điều hành; không chạy mã không tin cậy trong notebook.

## Giữ mở: ablation thật tuần 7

Không tick hoàn tất ô embedding / +thủ công / +nguồn: chưa train classifier,
chưa có score học thật, chưa đo biến thể +nguồn. Cần kết quả thật trên split/head/seed
được kiểm soát và review độc lập. Không sửa gold/split/ngưỡng project hay
`eval/feature_ablation.py`; AP390 chỉ hoàn thiện giao diện giải thích AP315.
