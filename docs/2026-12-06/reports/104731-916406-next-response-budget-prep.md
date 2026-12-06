# FULL-RESPONSE-BUDGET/NEXT — DONE preparation offline

- Run `104731-916406-next-response-budget-prep`, tuần02, ngày 06/12/2026, Asia/Ho_Chi_Minh.
- Coordinator giữ mọi write. Theo yêu cầu người dùng, hai agent thực hiện review nhẹ song song, chỉ đọc; không agent nào chạy test, kernel, model/API hoặc Git ghi.
- **DONE phạm vi chuẩn bị packet-v2.** Trạng thái `PREPARED_NEXT_NOT_LIVE_ADMITTED`; chưa có response, nhãn production hay live admission mới.
- [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Week02](../../templates/weeks/week02.md) · [Plan](../../templates/plans/next-response-budget.md).

## Scope và bảo toàn dữ liệu

Dataset V2 `150506-226498-data-registry-v2` giữ nguyên **2.995 câu / 2.932 nhóm**, train/val/test **2.008 / 493 / 494**. Dataset SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`, manifest SHA256 `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Reuse 9 physical sources và 9 review ledgers của audit70; không sửa raw/gold/review/split.

Packet-v2 chọn **32 train IDs / 31 whole groups**, mỗi nguồn8, seed42; không trùng ID hoặc nhóm với70IDs đã phủ. Parent kiểm tính nguyên vẹn whole groups bằng dataset pinned trong Notebook29. Metadata reviewer không đọc dataset theo hợp đồng nhẹ, nên không gọi phần này là review nhóm độc lập. Tất cả32mẫu mới `not_reviewed`.

Val493/test494 chỉ được lưu inventory, không dùng chỉnh prompt/model/caps. Coverage thực tế vẫn70train, còn **1.938 train /493 val /494 test**. Con số1.906 là dự kiến sau batch32, không phải coverage đã đạt.

## Đối soát spend và receipts

| View | Generation/output | Native HTTP | Diễn giải |
|---|---:|---:|---|
| 13 retained dataset receipts |270 physical generations|470|Gồm cả V1 superseded; không phải account/day usage |
| 9 effective sources |210 outputs|—|70 train IDs ×3tiers, đã có audit review |
| Original receipt HTTP remaining |—|0|Không refund reservation để chạy lại |
| Prior train40 |120 generations|200 native +4aux =204/cap203|Giữ FAIL1, không nâng cap hồi tố |

Legacy local6receipt còn ghi6pending IDs dù raw đã có đúng6records theo run_id. Giữ receipt và caveat; không coi đó là response thiếu và không regenerate. Receipt chưa đóng, usage chưa rõ, raw file mồ côi hoặc record có run_id lạ/thiếu trong raw đã biết đều chặn packet mới. Input pins và inventory freshness được kiểm trước auxiliary factory; namespace mới không xóa spend cũ.

## Budget đề xuất — chưa phải usage hoặc invoice

| Tier | Generation cap | Native HTTP | Output/call | Output reserve | Modeled USD ceiling | Deadline s |
|---|---:|---:|---:|---:|---:|---:|
| Local Qwen2.5:3B |32|32|1024|32768|0,00|3600|
| Groq GPT-OSS20B |32|64|3072|98304|0,75|3000|
| Groq GPT-OSS120B |32|64|6144|196608|1,53|3000|
| Tổng native |96|160|—|327680|2,28|9600|

Auxiliary partition4HTTP gồm GET catalog, GET tags, HEAD heartbeat và GET ps; **total cap164HTTP**. Factory thực dùng `AuxiliaryHttpClient`, không chỉ ghi tên guard trong JSON. Mỗi native tier là partition độc lập; tổng các cap đã pin không vượt total. Mock gửi4auxrequests rồi chặn request5. Không tự retry/redirect, workers1, cloud1RPM, cooldown65s. Timeout: aux15s/local90s/cloud60s; global admission9785s, preflight120s; RAM gate3072MiB.

Modeled required2,27213312USD / ceiling2,28USD theo profile cũ đã pin; bill/hardware/quota hiện tại **unknown/null**. Chọn32 để Pro output reserve196608 thấp hơn mốc TPD200000 quan sát ngày05/12; điều này không chứng minh đủ quota tổng input+output. Mỗi cloud full-context input reserve4194304 là bound bảo thủ, không phải tokenizer count. Phải kiểm lại metadata/model/Free/quota/pricing basis trước launch; không suy quota từ receipts hoặc1RPM.

## Hai agent nhẹ và các finding đã sửa

**NEXT32-CODE-QA** đọc3files cùng2dependencies. Reviewer tìm một lỗi HIGH: record mồ côi trong raw cũ bị lọc bỏ theo run_id; và một lỗi MEDIUM: duplicate CLI flags có thể khác binding đã pin. Có một pure-dict/AST probe cho binding; không test/kernel/API/ghi file. Parent sửa cả hai: kiểm mọi raw row, yêu cầu unique options và bind entrypoint/tier/data/split/scope/root/environment; giá cloud phải khớp profile đã pin. Thêm9regression cases. Cùng agent rà lại diff nhẹ, kết luận **PASS_STATIC_RECHECK**, không finding mới trong phạm vi sửa.

**NEXT32-EVIDENCE-QA** đọc5JSON nhỏ, tính tổng bằng stdlib, kết luận **PASS metadata**. Giới hạn: không đọc raw/dataset, không kiểm nhóm bài độc lập, code/fullsuite/notebook. Parent kiểm các phần còn lại. Metadata review v1 được giữ riêng; v2 có cùng core scope/caps/receipt totals và được parent đối chiếu lại. Agent ban đầu không có alias `python`; chưa có script chạy ở lần đó, sau đó dùng đúng `.venv` và hoàn tất.

Packet v1 giữ nguyên SHA256 `c84e923f08730ca0ecdaf1143c7a48a4b1a93d2832b92328151bdbf740499475`, superseded vì code pins đổi và không được launch. Packet-v2 được pin/dry-run/probe lại sau sửa; không model rerun, không xóa bằng chứng ban đầu.

## Kiểm chứng thực chạy và tài nguyên

| Kiểm tra | Kết quả |
|---|---|
| Targeted v1 |88 passed /0,85s, trước review |
| Targeted sau sửa |97 passed /0,98s, thêm9regression cases |
| Full suite sau sửa |**872 passed /0 failed /6,65s**, 41tests mới so với831 |
| Native dry-run v2 |3tiers PASS; mỗi32selected=pending IDs, identity/scope/fingerprint khớp; get_client/socket bị chặn |
| Guard factory probe v2 |GET/GET/HEAD/GET tiêu4slots, request5 bị chặn; model/network0 |
| Notebook29 |Clean Run All `.venv/bin/python`:6code cells /0errors /6HTML tables /3,561s; CLI core parity và whole-group checks PASS |
| Visual QA |Đã xem ảnh Chrome headless từ output HTML lưu thật;6bảng đọc được, không clipping/overlap |
| Protected inputs |848file dataset/response/audit cũ khớp SHA256;0drift/0missing |
| Code sau full suite |77file source/config/tests khớp hash; không lặp tests chỉ vì đổi prose/output |

Hai agent chỉ đọc. Parent chạy full suite xong mới mở một notebook kernel, rồi render sau khi kernel đóng. Targeted peak RSS126,4MiB; fullsuite205,7MiB; notebook process-tree345,0MiB. **MemAvailable thấp nhất19000,2MiB (~18,6GiB)**, ngưỡng3072MiB, không stop; không có tác vụ kiểm nặng đồng thời. Đây là quan sát đợt kiểm, không phải bảo đảm tránh OOM cho mọi workload.

[Packet-v2](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/packet-v2/packet.json) · [Receipt audit](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/receipt-reconciliation.json) · [Targeted v2](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/tests-targeted-v2.json) · [Full suite](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/tests-full.json) · [Native v2](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/native-dry-runs-v2.json) · [Probe v2](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/guarded-partition-probe-v2.json) · [Notebook](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/notebook-execution.json) · [Memory](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/notebook-memory.json) · [Code recheck](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/agent-code-review-v2.json) · [Metadata review](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/agent-evidence-review-v1.json) · [Visual QA](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/visual-qa.json) · [Final verification](../../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/verification.json).

## Bàn giao và giới hạn

Thêm `src/response_budget_next.py`, `scripts/prepare_next_response_packet.py`, tests tương ứng, Notebook29, plan/report; cập nhật tracking/index. Giữ nguyên model/config/prompts/dataset và thay đổi guard có sẵn. Response root/runtime claims của packet-v2 đều vắng; không generation/API/production labels mới.

Chuẩn bị packet không cấp quota hoặc live admission và không là dịch vụ quota cross-process. Future launcher phải bind admission mới, exclusive claims, deadlines và RAM; không dùng CLI ngoài guard. Task tiếp là **LABEL-01-GRADER-FOLLOWUP offline**. Execution train32 là TODO LIVE-GATED riêng; tuần02 vẫn PARTIAL. Parent phân biệt rõ group checks của mình với giới hạn của independent metadata review.

Git main`d10e350`, bảo toàn thay đổi trước phiên; không stage/commit/push/merge trong đợt này. Link/hash/diff/secret/read-back cuối ghi ở verification.

Kiểm cuối: 848 protected files và 77 file code/config/test giữ hash; 171 Markdown files và 32 notebook có local navigation hợp lệ, 0 link thiếu. Secret scan 295 file tracked/untracked hợp lệ không phát hiện key thật hoặc credential pattern; `.env` ignored. `git diff --check` và kiểm trailing whitespace ở các file mới/sửa đạt; index trống, HEAD giữ `d10e350`. Không chạy lại tests/kernel chỉ vì prose/output.
