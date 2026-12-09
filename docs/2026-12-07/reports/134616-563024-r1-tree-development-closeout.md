# R1 Decision Tree — DONE scoped train70

- Run: `134616-563024-r1-tree-development-closeout`, ngày 07/12/2026, múi giờ Asia/Ho_Chi_Minh; tạo bằng `src.reporting.new_report_run`.
- Task/tuần: `ROUTER-01/R1-TREE-DEVELOPMENT` /03. Tiếp tục từ [bàn giao readiness](115514-601704-r1-tree-development.md), giữ nguyên report cũ.
- Trạng thái: **DONE trong phạm vi development train70**. Router tổng thể và heldout chưa nghiệm thu.
- Theo dõi: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [plan](../../templates/plans/r1-tree-development.md), [week03](../../templates/weeks/week03.md).

## Công việc và phạm vi

Hoàn thiện shared audit/CLI và Notebook41 trên code có sẵn. Input gồm 70 train IDs /69 nhóm, 22 đặc trưng văn bản cố định và 210 correctness targets /0 unknown. MATH/ViGSM/ViMath/VNHSGE có 18/18/17/17 câu; Local/Flash/Pro đúng 35/67/68. Không sửa, loại hoặc quarantine mẫu; không đổi gold, nhãn hay split.

Fit ba `DecisionTreeClassifier(max_depth=4, random_state=42, class_weight=None)` độc lập. Matrix chỉ có 22 feature từ câu hỏi; ID, source, group, answer, gold và routing label không làm predictor. Ngưỡng 0,5 và 5-fold GroupKFold đã cố định trong plan trước fit. Mỗi build fit 3 cây cuối và 15 cây CV; parity/QA lặp cùng protocol để kiểm tái lập. Con số 18 là số fit **mỗi build**, không phải toàn phiên.

Sửa serialization của fit_metrics và fixture 69 nhóm. QA tìm thấy HIGH finding correctness không hợp lệ bị ép True, cùng MEDIUM finding text/features chưa đối chiếu thực với audit; đã thêm strict validation và test hồi quy. Notebook sửa field names, thư mục output tạm, CWD, fit count và cách hiển thị baseline/rules. Export router và ba estimator vào ignored `analysis/models`; kiểm nạp lại khớp.

## Kết quả cố định

| Policy | Đúng/70 | Local/Flash/Pro | Modeled total USD |
|---|---|---|---|
| B0 Local |35|70/0/0|0 theo log; hardware unknown|
| B1 Flash |67|0/70/0|0.01571869|
| B2 Pro |68|0/0/70|0.03028029|
| R1-tree in-sample |63|34/35/1|0.00914714|
| R1-tree GroupKFold OOF |50|46/23/1|0.00630466|

Giảm chi phí mô hình hóa đi kèm giảm độ chính xác. In-sample dùng kiểm fit; OOF vẫn thuộc development train70, chưa chứng minh khả năng tổng quát hóa. Scores là leaf fractions chưa calibrate; không ép monotonicity. Pro chỉ có hai negative và Flash có ba. Phân bố nhãn cheapest-tier diagnostic là 35/34/1/0; không export canonical labels hoặc thêm semantic/human review. Billing và hardware cost unknown; logged latency chưa phản ánh deployment latency. Có 70 quan sát overhead router của run local.

[Audit](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/analysis/audit.json) · [Routes](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/analysis/routes.csv) · [Fold assignments](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-fold-assignments.json) · [Timing](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/measured/routes.csv).

## Kiểm chứng thực chạy

- Targeted ban đầu 16 PASS /2 FAIL do fixture scope; sau sửa 23 PASS /3,34s. Fullsuite **1.287 PASS /14,01s**. Giữ [trace ban đầu](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/pytest-targeted-initial.txt) và [fullsuite](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/pytest-full.json); không lặp fullsuite sau thay đổi trình bày/prose.
- Independent `qa_reviewer` tái dựng trực tiếp bằng sklearn, khớp 420 scores, tám bảng JSON/CSV, 70 OOF assignments, năm fold không giao nhóm, importance/rules và bốn model xuất. Bốn invalid-input probes đều bị từ chối. [Actual QA](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-actual.json).
- [Notebook41](../../../notebooks/41_r1_tree_development.ipynb) final clean Run All: **7 code cells /0 errors /9 bảng /1 hình /2,384s**. Shared/saved/CLI parity khớp dưới network deny; kernel đã shutdown rõ ràng. [Receipt](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/notebook-execution.json) · [Saved-output QA](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-notebook.json). Preview 12 mẫu giữ `not_reviewed`.
- Coordinator xem ba panel của render 1600×10000, đủ chín bảng, 66 importance rows, ba cây, 12 previews và chart. Đã sửa clipping của baseline và literal newline của rules; giữ render đầu. [Visual review](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/visual-review.json) · [Render cuối](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/visual/notebook41-final.png). Run All đầu đạt nhưng external KernelManager chỉ được dọn khi parent thoát; lượt cuối dùng shutdown trong finally và đã xác minh thành công.
- Snapshot đầu phiên: **3.210 paths**, trong đó 3.206 giữ hash và bốn thay đổi đúng phạm vi; không missing/unexpected. **105 source freeze pins /0 drift**. [Protected check](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/protected-check.json). Tám input/runtime pins của QA giữ hash. Dataset V2 SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; feature CSV SHA `e517e2c4d45b1b199c96e4c21d8d5a56e11af9982aa23e6b402e1d2987f2cb7b`.
- Documentation/navigation: **17 PASS /0,20s**. [Final verification](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/verification.json) lưu kiểm link, hash, diff, đọc lại và Git cuối.

## Templates và Git

Coordinator cập nhật README/progress/next-steps, week03 và plan từ IN_PROGRESS sang DONE scoped; docs index/day index trỏ report này. Bốn file code/notebook thực sửa trong phiên: `src/r1_tree_development.py`, `scripts/audit_r1_tree.py`, `tests/test_r1_tree_development.py`, `notebooks/41_r1_tree_development.ipynb`; cùng tracking, plan, index và report mới. Giữ thay đổi R1 rules/tree, requirements và launcher đã có trước phiên.

Coverage vẫn 70/2.008 train; còn 1.938 train /493 val /494 test. Provider attestation vẫn BLOCKED_EXTERNAL_EVIDENCE. Không project API/generation mới, heldout access hoặc production label export. Main hiện ở `5010090` (docs commit sau merge PR#8), đồng bộ origin/main; working tree chứa cả thay đổi trước phiên và đợt này. Không stage/commit/push/merge. Bước tiếp nằm trong next-steps dùng chung.

Final-check driver ban đầu diễn giải exit1 của `git diff --no-index --check` thành FAIL dù không có whitespace diagnostic. Đã giữ trace riêng và sửa tiêu chí: exit0/1 với output rỗng là hợp lệ; exit>1 hoặc diagnostic là lỗi. Hash/link không fail. Git reflog xác nhận `5010090` đã có từ 10:25:22 VN, trước phiên này.
