# Train70 qualitative examples — DONE có phạm vi

Ngày 07/12/2026, `Asia/Ho_Chi_Minh`; run `082648-380944-train70-qualitative-examples` tạo bằng `src.reporting.new_report_run`. Task `EDA-01-ROUTING/QUALITATIVE`, tuần02; tiếp nối diagnostic70 đã đóng. [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Plan](../../templates/plans/train70-qualitative.md).

## Phạm vi và câu hỏi Kaggle

Kế hoạch hiện dùng Qwen2.5:3B để suy luận local, chưa có bước fine-tune Qwen đang chạy. Task huấn luyện router R4/PhoBERT trên Kaggle nằm ở tuần04 và chưa đến mốc nghiệm thu. Vì vậy đợt này thực hiện task EDA kế tiếp theo yêu cầu người dùng; ghi nhận ưu tiên notebook Kaggle/export checkpoint cho bước huấn luyện sau, không tạo trọng số hoặc đổi vai trò model.

Đã chọn và đọc toàn văn21câu từ70train có nhãn hiện hành. Quan sát chỉ mô tả đặc trưng văn bản; không đọc lại response/gold để chấm, không đổi nhãn hoặc đánh giá heldout. Mẫu chọn ban đầu giữ `not_reviewed`; observations riêng chuyển21câu sang `assistant_observed` sau khi đọc thực, không gắn human review.

## Input, cách chọn và artifact

Input là [audit train70](../../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/analysis/audit.json) SHA256`374670525687ce9f5694607e6ea0694baf7f5d27f1179c607945dd985cd1f938`, datasetV2 `150506-226498-data-registry-v2` và các nguồn/runtime đã pin trong audit. Mỗi nhãn0/1/2/3 lấy tối đa10IDs, seed42, thứ tự tăng dần theo SHA256 của `seed + NUL + label + NUL + id`, ID làm tie-break. Không cân bằng lại nguồn sau khi xem mẫu, không dùng val/test và không tạo grouped split mới.

| Nhãn | Có sẵn trong70train | Đã chọn | Đã quan sát câu hỏi |
|---|---:|---:|---:|
|0|35|10|10|
|1|34|10|10|
|2|1|1|1|
|3|0|0|0|
|unknown|0|0|0|
|Tổng|70|21|21|

Nguồn trong mẫu: MATH6 / ViGSM8K5 / ViMathQA4 / VNHSGE6. Packet giữ đủ ID, split/group, question text, question/case hash, nhãn được lấy từ audit hiện hành. Ledger có excerpt nguyên văn, tags và ghi chú; tags có thể chồng lặp, số dòng thống kê tag không phải số câu riêng.

- [Selection packet](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/selection-packet.json), fileSHA256`ff723fb98144cf2e89c03505e7785d94c3b138c0203d674cbe8df5a1ef422a74`; semanticSHA256`80b21fd2a13c57e866a092e81d4f29f2d9ec1e873d4adc2794d1e9208b3b0e03`.
- [Observations](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/observations.json), fileSHA256`6a80b900ce7d24daba18fc59ed40605a0fc00d136f245bb4e9fa80765b6d1e55`.
- [Audit](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/analysis/audit.json), SHA256`559a3c3446e96838236da61b958cbbd014ad84cc5da65d1311a10d83b9c0fb53`;4CSV gồm coverage/source-label/feature-count/cases.

## Kết quả quan sát

Các ví dụ nhãn0 gồm cả câu lời văn nhiều quan hệ, câu dài317ký tự, hình học tọa độ, số phức và lựa chọn có LaTeX. `vimathqa-vimathqa_train_v1-372` ở nhãn1 chỉ91ký tự và hỏi so sánh số nguyên. `math-number_theory-94` ở nhãn1 có nhiều điều kiện chữ số nhưng chủ yếu viết bằng lời. Mẫu nhãn2 duy nhất `math-precalculus-116` có114ký tự, hỏi góc giữa hai vectơ theo độ.

Các ví dụ này giúp ghi nhận những dạng biểu diễn đa dạng, chưa chứng minh quan hệ nhân quả giữa độ dài/chủ đề/ký hiệu và nhãn routing. Tags như đơn vị hỗn hợp, đại lượng được hỏi, nhiều thực thể, MCQ và ký hiệu toán là ý tưởng đặc trưng cần đánh giá sau; chưa chọn ngưỡng, fit router hoặc tuyên bố ích lợi dự đoán. Tags không bao phủ hết mọi đặc tính; không được coi tag vắng là đặc tính chắc chắn vắng.

## Code, notebook và kiểm chứng

Logic pandas dùng chung ở [routing_qualitative.py](../../../src/routing_qualitative.py), [CLI](../../../scripts/audit_routing_qualitative.py); [20 tests mới](../../../tests/test_routing_qualitative.py) kiểm thứ tự/seed, giới hạn theo nhãn, unknown, train-only, hash drift, phân biệt chọn mẫu với quan sát, ledger duplicate/extra-field injection/excerpt/attribution. CLI từ chối ghi đè output directory.

[Notebook37](../../../notebooks/37_train70_qualitative_examples.ipynb) có bảng provenance/coverage/source-label/tags, filter theo nguồn/nhãn/tag và21thẻ chứa toàn văn câu hỏi, ID/hash/excerpt/notes. LaTeX giữ nguyên văn; không tải renderer hoặc dataset bên ngoài. Root thực hiện đọc mẫu, quan sát, code/CLI/tests và nghiệm thu; `notebook_analyst` viết notebook, `qa_reviewer` kiểm độc lập read-only.

- `.venv/bin/python -m pytest -q`: **1.139 PASS / 11,15s**, lưu [log](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/pytest-full.txt). Đây là fullsuite green mới; không dùng lại kết quả có lỗi tài liệu của đợt trước.
- Clean Run All Notebook37: **7code / 0errors / 5HTMLtables / 21cards / 1,699s**; exact shared/CLI JSON parity dưới requests/socket deny, kernel shutdown. [Execution](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/notebook-execution.json).
- [QA độc lập](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/agent-qa-final.json),0finding: tái dựng đúng21IDs/thứ tự/nhãn, kiểm30upstreampins+3codepins,21question identities/notes/excerpts,49feature-countrows và toàn bộ savedoutputs. SHA256`61b5c09ca19c21dafe12ad1194f2c21cf281f8538d790f34ea9a1035c29225ec`.
- [Visual QA](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/visual-qa.json): đã xem11Chrome renders bao phủ21cards/5bảng/49tagrows, không clipping/overlap. [Protected hashes](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/protected-verification.json):2.905files và84Pythonfiles có sẵn không lệch;3filecode mới đúng freeze.
- Kiểm cuối191Markdown/40notebooks không thiếu local link; tracked/new-file diff check đạt; đã đọc lại9file bàn giao và20file theo các prefix credential đã biết không finding (không chứng nhận mọi dạng secret). Link/diff/hash cuối và đọc lại bàn giao lưu ở [verification](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/verification.json). Không lặp tests/kernel khi chỉ sửa prose.

## Lỗi thực chạy và giới hạn

Notebook driver ban đầu trỏ nhầm basename từ template runner, thất bại trước khi mở kernel; đã sửa đường dẫn rồi clean Run All đạt. Một helper hash lần đầu thiếu `PYTHONPATH`, thất bại trước checks; đã chạy lại đúng import path và đạt. Giữ hai trace tại [notebook driver](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/notebook-driver-first-failure.json) và [verification helper](../../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/verification-driver-recovery.json), không che lỗi hoặc quy lỗi cho source/model.

Coverage vẫn70/2.008train, còn1.938train/493val/494test. Nhãn2n1 và nhãn3n0 chưa đáp ứng mục tiêu rộng10ví dụ mỗi nhãn; không bù bằng mẫu giả/heldout. EDA tổng thể PARTIAL, baseline heldout chưa có. Provider attestation vẫn BLOCKED_EXTERNAL_EVIDENCE;0API/generation/training mới,0gold/label changes. Unknown cost/usage không biến thành0chi phí của provider.

## Checkpoint và Git

Đã cập nhật dashboard/progress/next-steps/tuần02, scopedqualitative IN_PROGRESS→DONE; giữ checkboxfullcoverage/10mỗi nhãn/baseline chưa đạt. Ghi nhận yêu cầu Kaggle và cập nhật plan/chỉ mục báo cáo; nhiệm vụ tiếp theo nằm tại task board.

Các file mới chính là module/CLI/tests/Notebook37/plan/report; bảo toàn thay đổi từ phiên trước. Git trênmain tại`2aee1fd14076b74faf5cda3ae6be4618407a26ed`,indextrống;chỉlocal,chưa stage/commit/push/merge.
