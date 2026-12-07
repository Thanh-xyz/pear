# EDA-01-ROUTING/QUALITATIVE

Tuần02; run `082648-380944-train70-qualitative-examples`. DONE trong phạm vi21ví dụ, chỉ local. [Task board](../next-steps.md) · [Report](../../2026-12-07/reports/082648-380944-train70-qualitative-examples.md).

## Mục tiêu và phạm vi

Thực hiện phần xem ví dụ theo nhãn của EDA trên70train đã có. Chọn seed42, tối đa10IDs cho từng nhãn0/1/2/3 bằng thứ tự SHA256(seed,label,ID) ổn định, không dùngval/test hoặc cân bằng lại nguồn sau khi thấy mẫu. Dự kiến10/10/1/0=21câu; đây là mẫu ví dụ, không phải grouped split mới. Nhãn3n0 phải ghi chưa quan sát. Mọi case ban đầu `not_reviewed`.

Input [audit](../../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/analysis/audit.json) SHA256 `374670525687ce9f5694607e6ea0694baf7f5d27f1179c607945dd985cd1f938`, datasetV2 và các pin nguồn/runtime có trong audit. Đọc câu hỏi để ghi nhận nội dung/đặc trưng quan sát cùngID/hash/excerpt. Không kiểm lại đáp án/gold/tính đúng response, không đổi nhãn hoặc coi semantic review cũ là mới. Observation ledger riêng có reviewer assistant_session, human_review=false, scope question_text_features_only; chỉ ghi assistant_observed sau khi đọc thực21câu. Ghi số selected/observed riêng. Giữ cost/usageunknown; không API, model training hoặc inference.

## Ownership và thứ tự

Coordinator viết `src/routing_qualitative.py`, `scripts/audit_routing_qualitative.py`, tests, selection packet và observation ledger, report/tracking. Theo luồng team, giao notebook_analyst writer duy nhất `notebooks/37_train70_qualitative_examples.ipynb` và artifact notebook riêng; QA reviewer read-only độc lập kiểm selection/hash/annotation spans/provenance/counts. Không agent tầng con; không ai sửa tracking ngoài coordinator.

API cố định: `prepare_qualitative_packet(audit_path, expected_audit_sha256, seed=42, per_label=10)` trả JSON packet; `build_qualitative_audit(packet, observations=None)` trả `(audit, dict[str,pandas.DataFrame])`. CLI có `--audit`, `--audit-sha256`, `--observations` (optional), `--output-dir` exclusive. Notebook load pinnedpacket/ledger, dùngAPI chung và kiểm CLI parity, không sao chép selectionlogic. Outputs nằm `data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples`.

## Nghiệm thu

Tests cần kiểm seed/order independence, unique IDs, train-only/hash drift, label0/1/2 và absentlabel3, selectednotreviewed, ledgerwronghash/duplicate/excerpt và không suy label3 từmissing. Thực đọc21câu, lưu observations có excerpt literal; bảng phân bố nguồn/nhãn/tags và21casecards, seed/hash hiển thị. RunAll kernel sạch, savedoutputs, shared/CLI parity, visualQA, independentQA, protectedhash/link/diff/readback. Scopedtask chỉDONE khi đủ; EDA tổng thể/coverage/heldoutbaseline vẫnPARTIAL/chưacó. Việc tiếp theo chỉtaskboard.

## Câu hỏi Kaggle của người dùng

Qwen2.5:3B hiện là tầng suy luận local, không có task fine-tuneQwen trongplan hiện hành. R4router/PhoBERT tuần04 dự kiếnKaggleGPU; chưađến mốc đó, khôngtạo notebooktraining hoặc trọngsố trongđợtnày.


## Nghiệm thu

21selected/21observed, default selectionnot_reviewed giữ riêng ledger observations; 1.139tests PASS, Notebook37 clean7code/0errors/5bảng/21cards, QA0finding/visual11renders/hash2.905protected đạt. Driver và verification helper có lỗi đường dẫn/import trước bước xử lý, đã sửa và giữ trace; không ảnh hưởng source/test. [Report](../../2026-12-07/reports/082648-380944-train70-qualitative-examples.md). EDA tổng thể vẫnPARTIAL, khôngtraining/model/API.
