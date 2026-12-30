# Phụ lục: Tầng local thay thế bao nhiêu lượt cloud trên validation?

AP9907 · Tuần 07 · `val-tier-contribution-20261226` · 26/12/2026, 12:15 ICT (05:15 UTC) · **WARN**

Trên cùng 475 câu validation đã gán nhãn, giữ tầng local tránh được **58–295 lượt cloud danh nghĩa (12,21–62,11%)** tùy router. Cả năm khoảng chênh lệch accuracy đều chứa 0: chưa xác định được local giúp hay làm giảm accuracy. Chưa đủ dữ liệu để tính số tiền tiết kiệm.

## Việc đã thực hiện và artifact

Tổng hợp kết quả AP9701 từ [manifest AP9804](../../../report/results/val-tier-20261226/manifest.json) (SHA-256 `29c435a1c78391323f15d5103260e6fcdc6b7d6882aaf4ed3b6b57a989a996ad`). `sha256sum` cho hai CSV khớp `outputs.*.sha256` và hash đầu vào tương ứng. `rg -n` và `sed -n` dùng để đối chiếu [mã tính, dòng 68–97](../../../scripts/val_tier_ablation.py#L68-L97) và kết quả review. Không chạy lại pipeline, test hay inference.

Trong 493 câu validation, loại 18 câu (17 `unknown_review`, 1 `incomplete`). Mỗi router giữ nguyên quyết định AP9603 trên 475 câu còn lại, **kể cả nhãn 3**. Policy ba tầng `three_tier` chọn local, Flash hoặc Pro. Đối chứng hai tầng `local_to_flash` chỉ đổi lựa chọn local thành Flash, giữ nguyên mọi lựa chọn Flash và Pro. Đây là so sánh offline, không huấn luyện lại, chọn router hay tối ưu ngưỡng (seed 42, ngưỡng chẩn đoán 0,5).

## Kết quả và kiểm chứng

### Lượt cloud khi thêm tầng local

Mỗi lựa chọn Flash hoặc Pro tính một lượt. Số tránh được bằng lượt hai tầng trừ lượt ba tầng, cũng là số câu chuyển sang local. Tỷ lệ giảm lấy số tránh được chia cho 475 lượt của đối chứng.

| Router | Hai tầng | Ba tầng | Lượt tránh được | Giảm tương đối |
|---|---:|---:|---:|---:|
| R1_rule | 475 | 417 | 58 | 12,21% |
| R1_tree | 475 | 180 | 295 | 62,11% |
| R2_tfidf_binary | 475 | 224 | 251 | 52,84% |
| R2_tfidf_multiclass | 475 | 219 | 256 | 53,89% |
| R3_embed | 475 | 214 | 261 | 54,95% |

Nguồn: [policies.csv](../../../report/results/val-tier-20261226/policies.csv), 10 dòng, khóa `(router, policy)`, `cloud_calls = pred_flash + pred_pro`; [paired.csv](../../../report/results/val-tier-20261226/paired.csv), khóa `router`, các cột `cloud_calls_two`, `cloud_calls_three`, `cloud_calls_avoided`, `avoided_rate_of_two` (nhân 100, làm tròn hai chữ số).

### Chênh lệch accuracy: ba tầng trừ hai tầng

Trên câu chọn cùng tầng, kết quả triệt tiêu kể cả khi chưa quan sát. Trong nhóm đổi tầng, nhãn 0 nghĩa là local đúng nhưng Flash bị bỏ qua, nên đóng góp từ 0 đến +1 câu đúng. Nhãn 1 đóng góp −1 vì chỉ Flash đúng; nhãn 2 và 3 đóng góp 0 vì cả hai sai. Gọi U là số câu chưa quan sát Flash và W là số câu Flash đúng trong nhóm đổi tầng. Cận hiệu số câu đúng là **[−W, U − W]**; chia cả hai đầu cho 475 để có cận Δ accuracy.

| Router | U | W | Δ số câu đúng | Δ accuracy (điểm phần trăm) |
|---|---:|---:|---:|---:|
| R1_rule | 34 | 21 | [−21, 13] | [−4,42; 2,74] |
| R1_tree | 162 | 117 | [−117, 45] | [−24,63; 9,47] |
| R2_tfidf_binary | 136 | 101 | [−101, 35] | [−21,26; 7,37] |
| R2_tfidf_multiclass | 135 | 105 | [−105, 30] | [−22,11; 6,32] |
| R3_embed | 145 | 103 | [−103, 42] | [−21,68; 8,84] |

Nguồn: [paired.csv](../../../report/results/val-tier-20261226/paired.csv), 5 dòng, khóa `router`; `moved_flash_skipped_n`, `moved_flash_correct_n`, `delta_lower_count`, `delta_upper_count`, `assigned_n`, `delta_lower_bound`, `delta_upper_bound` (hai cột cuối nhân 100, làm tròn hai chữ số). Đây là **cận nhận dạng** do thiếu kết quả Flash, không phải khoảng tin cậy hay bằng chứng hai policy tương đương.

## Lỗi, giới hạn và tác động đã quan sát

- AP9803 (`data/processed/autopilot/20261222-sol2/tasks/AP9803/result.json`, SHA-256 bắt đầu `2db8abd6e622cf7d`) đối chiếu độc lập 2.375 dự báo, xác nhận cùng 475 ID trên 5 router và không phát hiện sai số tính toán. Cảnh báo **MEDIUM**: thiếu cột split hoặc danh sách ID test độc lập để chứng minh giao rỗng. Có 34 ID chứa chữ `test` trong tên nguồn; đây không phải bằng chứng rò rỉ. Manifest ghi `test_evaluated=0`; 29 ở `test_excluded_total` chỉ là thông tin từ brief, không phải kết quả test.
- Lượt danh nghĩa không đo lưu lượng hay retry. Chưa xác minh usage từng lượt và đơn giá cho cả hai policy, nên `cost_usd = null`, `cost_savings_rate = null`. Không quy tỷ lệ giảm lượt thành tỷ lệ tiết kiệm tiền.

## Checkpoint templates và Git

`git status --short --branch` ghi nhận nhánh `feat/train-cv-diagnostics-and-fix-wave` có thay đổi từ trước. AP9907 chỉ thêm `docs/2026-12-26/reports/val-tier-contribution-20261226.md`, không sửa bản thảo, dữ liệu hay tracking, không stage/commit/push. Coordinator cần đối chiếu 475 ID với split đã pin trước khi gỡ cảnh báo và cập nhật `docs/templates/{progress,next-steps}.md` cùng tuần 07; chưa xác minh cập nhật này. Mục tiết kiệm tiền vẫn mở.
