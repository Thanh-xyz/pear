# Train70 routing diagnostic — DONE có phạm vi

Ngày 07/12/2026, múi giờ `Asia/Ho_Chi_Minh`; run `081736-971191-train70-routing-diagnostic-closeout` sinh bằng `src.reporting.new_report_run`. Task `EDA-01-ROUTING/TRAIN70-DIAGNOSTIC`, tuần 02; tiếp tục nghiệm thu đợt ngày 06/12. EDA toàn bộ vẫn PARTIAL.

[Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Plan](../../templates/plans/train70-routing-diagnostic.md) · [Notebook36](../../../notebooks/36_train70_routing_diagnostic.ipynb).

## Việc đã thực hiện và artifact

Phiên này bảo toàn thay đổi local có sẵn, đối soát bằng chứng EDA chưa được bàn giao và giao `qa_reviewer` kiểm độc lập read-only. Đã chạy fullsuite tích hợp, sửa lỗi thiếu mục lục ngày mới, kiểm lại tài liệu, xem bảng HTML bằng headless Chrome và kiểm hash. Module, CLI và notebook đã có từ phiên trước; không chạy lại kernel hoặc collection, không có API/generation mới.

Dataset V2 `150506-226498-data-registry-v2` có 2.995 dòng: 2.008 train / 493 val / 494 test. Chỉ phân tích 70 train IDs / 69 nhóm đầy đủ / 210 responses từ 9 raw sources đã có quyết định review. Không phân tích nội dung val/test hoặc dùng heldout để tuning. Seed 42; các hash đầy đủ:

- Dataset: `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`.
- Ordered 70 IDs: `bb8d27cd5e937ac724e254ac6325ed1372d688e15a462f1a7ea5dccbe00c19fb`.
- [Audit](../../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/analysis/audit.json): `374670525687ce9f5694607e6ea0694baf7f5d27f1179c607945dd985cd1f938`.

[routing_eda.py](../../../src/routing_eda.py), [CLI](../../../scripts/audit_routing_eda.py), [tests](../../../tests/test_routing_eda.py) và Notebook36 dùng chung logic pandas. Audit có 11 CSV cho coverage, provenance, source/tier, source/label, độ dài, MATH level, tokens, correctness patterns, non-monotonic evidence, responses và question features. Sáu nhóm phân tích hiển thị thành 12 bảng và 4 hình trong notebook.

## Kết quả và kiểm chứng

| Nguồn | Số câu | Local đúng | Flash đúng | Pro đúng |
|---|---:|---:|---:|---:|
| MATH-VI |18|1|17|18|
| ViGSM8K |18|14|17|17|
| ViMathQA |17|10|17|17|
| VNHSGE |17|10|16|16|
| Tổng scope |70|35|67|68|

Model hiện hành là `qwen2.5:3b`, `openai/gpt-oss-20b` và `openai/gpt-oss-120b`. Nhãn là tầng rẻ nhất đúng theo quyết định hiện hành: 0:35 / 1:34 / 2:1; nhãn 3 và unknown đều 0 trong scope này. Patterns theo thứ tự local/flash/pro: F/F/T:1, F/T/T:34, T/F/F:2, T/T/T:33.

Hai câu local đúng nhưng Pro sai là `vigsm8k-test-889` và `vnhsge-MET_Math_IE_2023_49`, tương ứng 2/70 (2,86%). Source ID giữ nguyên tên gốc; dataset split của cả hai đã xác minh là train. Có 21 response findings trên 17 IDs kế thừa từ join, tách biệt với 0 finding QA mới. Review ngữ nghĩa hiện có do assistant thực hiện, không phải human/blind review; phiên này không review lại toán hoặc đổi gold/nhãn.

| Tầng | Visible output | Reasoning output | Total output | Logged cost USD |
|---|---:|---:|---:|---:|
| Local |9837|0|9837|0 API fee; hardware unknown|
| Flash |4904|31407|36311|0,01571869 modeled|
| Pro |13185|22227|35412|0,03028029 modeled|

Reasoning được cộng đúng một lần; telemetry đủ 210 slots. Billed cost của 140 cloud observations vẫn unknown. Giá ở bảng là ước tính public list trong log, không phải giá hiện tại đã kiểm lại. Latency gồm limiter/counting/retries và thời gian chờ collection, không dùng làm deployment latency hoặc router overhead.

Bằng chứng trước được tái sử dụng theo hash: 25 targeted tests PASS; shared/CLI exact JSON parity dưới network deny; Notebook36 clean Run All có 7 code / 0 errors / 12 HTML tables / 4 PNG, 3,374s và kernel đã shutdown; 4 hình standalone có visual PASS. Đây không phải các lượt chạy mới ngày 07/12.

[QA tiếp tục](../../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/agent-qa-resume-final.json) xác minh 50 hash không lệch, 12 bảng khớp audit và 4 PNG nhúng giống từng byte với ảnh standalone; tái sử dụng 980 đối chiếu số liệu của QA trước. Không có finding mới. SHA256 của artifact QA: `d256e5c9bdccafa925c621eaf162867691f0ed9538ec855b0352abc503a1799f`.

Lệnh `.venv/bin/python -m pytest -q` có **1.118 PASS / 1 FAIL trong 10,35s**. Lỗi duy nhất: report ngày 07/12 được tạo trước README của ngày mới. Đã bổ sung README và chạy lại `tests/test_documentation_layout.py`: **17 PASS / 0,16s**. Giữ nguyên [log fullsuite](../../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/pytest-full.txt) và [recovery](../../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/pytest-documentation-recovery.json); không báo một lượt fullsuite green hoặc chạy lại code/kernel chỉ vì prose.

[Visual QA](../../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/visual-qa.json) đã xem 7 Chrome renders phủ 12 bảng, gồm đủ 48 dòng token summary. Browser MCP không kết nối nên dùng Chrome headless với profile tạm đã cleanup; không mở tab tài khoản. [Hash verification](../../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/protected-verification.json) ghi 2.873 protected files, 91 code/config/test cũ, 3 file EDA mới và 12 analysis outputs không lệch; Notebook36 giữ nguyên trong phiên.

Kiểm cuối: 189 Markdown / 39 notebooks không thiếu local link; `git diff --check` và kiểm whitespace cho file mới đạt. Đã đọc lại 11 file bàn giao/tracking/index; kiểm 15 file theo các prefix credential đã biết không có finding, không coi đây là chứng nhận mọi dạng secret. Bằng chứng đầy đủ tại [verification](../../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/verification.json).

## Giới hạn và tác động

Coverage mới là 70/2.008 train (3,49%), tương ứng 70/2.995 toàn bộ (2,34%). Đây là tập train được chọn cho phát triển, không chứng nhận accuracy toàn bộ hoặc full coverage. Còn 1.938 train / 493 val / 494 test chưa có three-tier reviewed labels trong scope hiện hành. Label 2 chỉ có một mẫu, nhãn 3 chưa quan sát. MATH level 1 có n=0; level 2/3/4/5 có n=8/2/4/4. Không dùng các nhóm nhỏ này để đặt feature threshold hoặc kết luận độ khó từ độ dài.

Chưa có production labels, heldout metrics hoặc router fit. Provider attestation vẫn BLOCKED_EXTERNAL_EVIDENCE: cần native input/framing, quota còn lại/reset/pool và giới hạn sử dụng đồng thời trong organization. Hai HTTP metadata đã chi trước đây phải được đối soát khi admission tương lai. Không reset budget, retry invocation train40 đã đóng hoặc xóa lịch sử auxiliary cap 204/cap203 FAIL1.

## Checkpoint templates và Git

Đã cập nhật dashboard, progress, next-steps và tuần 02: scoped task IN_PROGRESS → DONE; EDA-01-ROUTING tổng thể TODO → PARTIAL. Thêm checkbox riêng cho diagnostic train70 đã đạt, giữ các checkbox full EDA còn mở. Các bước tiếp đặt tại task board. Đã cập nhật plan, chỉ mục report ngày 07/12 và docs index; report ngày 06/12 giữ checkpoint ban đầu và chỉ thêm link bàn giao.

Git HEAD `2aee1fd14076b74faf5cda3ae6be4618407a26ed` trên main, index trống. Bảo toàn thay đổi có sẵn; chưa stage/commit/push/merge. Phiên này chủ yếu đổi tracking/report/index; source, tests và Notebook36 không đổi so đầu phiên. Dữ liệu/evidence local không tự đưa vào Git.
