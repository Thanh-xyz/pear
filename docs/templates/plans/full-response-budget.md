# FULL-RESPONSE-BUDGET/PREP — batch mở rộng train40

Task tuần02, coordinator; ngày 05/12/2026, Asia/Ho_Chi_Minh. Trạng thái hiện hành ở [progress](../progress.md), [next-steps](../next-steps.md). [Report](../../2026-12-05/reports/144727-716013-full-response-budget-prep.md). PR #5 đã merge trước khi bắt đầu PREP; thay đổi PREP chỉ local.

## Scope và bằng chứng

- Dataset V2 `150506-226498-data-registry-v2`:2.995 rows/train2008,val493,test494, SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`;manifest `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.
- Revalidate sáu physical pilot sources và review ledgers: reviewed train30 READY. Exclude toàn nhóm pilot;1.978 eligible train IDs. Pin40 IDs/39groups,10/source; source-balanced development batch, không phải mẫu đại diện để suy accuracy toàn dataset. Seed42. Tất cả mới `not_reviewed`.
- Module dùng chung `src/response_budget.py`, CLI `scripts/prepare_response_budget.py`, Notebook26. DP chọn tổ hợp whole groups vừa quota, không greedy bỏ sót tổ hợp. Không tách group hoặc dùng gold/model verdict để chọn batch.
- Contract V2/model/output fingerprint và config SHA giữ nguyên; local1024/flash3072/pro6144; cloud1RPM/workers1, tuần tự;65s giữa cloud tiers. Val/test không dùng để chỉnh prompt/model/cap.

## Admission budget tại PREP — snapshot trước execution

| Tier | Generation | Metadata HTTP | Tổng native HTTP | Output/call | Tổng output | Modeled reserve USD | Deadline s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Local |40|0|40|1024|40960|0.00|3600|
| Flash20B |40|40|80|3072|122880|0.94|3000|
| Pro120B |40|40|80|6144|245760|1.91|3000|
| Tổng |120|80|200|—|409600|2.85|9600|

Có thêm preflight tối đa3GET/0generation/deadline120s; cooldown65s giữa hai cloud tiers. Tổng cap203HTTP,120generation,wall admission9785s (không phải dự báo runtime). Timeout90slocal/60scloud;retry0. Context131072/model là snapshot metadata cũ dùng tính reserve fullcontext, không phải exact input tokens. Giá trong profile là modeled public-list basis đã pin, không invoice; billed fee/hardware unknown/null. Metadata drift phải tính lại, không tự nâng caps.

## Điều kiện trước khi chạy

[Execution plan](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/execution-plan.json), [packet](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/packet.json) và [lệnh dự kiến](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/planned-commands.sh) đã pin. Chỉ dry-run được thực thi ở PREP. Trước launch phải kiểm lại Free plan/model metadata/quota dùng chung; snapshot1000RPD/8000TPM từ run trước không bảo đảm remaining hiện tại. Không suy1RPM bảo đảm hết lỗiTPM vì inputusage chưa biết.

Phải có exclusive one-time claim, xác minh input hashes và đồng hồ/counters gốc trước native command. Dừng khi quota/permission/model drift/cap/deadline hoặc usage chưa đối soát; giữ unknown, không fallback hoặc nâng output cap. Các câu lệnh native vốn bị chặn bởi HTTP/token/USD/deadline caps nhưng không phải dịch vụ quota crossprocess.

## Cumulative và resume

[Cumulative budget](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/cumulative-budget.json) bắt đầu spent0. Mọi metadata/generation attempt, gồm failed/unknown, tiêu reservation; không hoàn lại theo actual usage. Runner hiện per invocation; **không có auto-resume**. Không restart/đổi tên namespace để nhận lại full caps. Continuation chỉ được chuẩn bị sau hash-bound reconciliation receipts, tính original allocation trừ mọi spent reservation và elapsed admission time; chưa rõ attempt thì fail closed.

10 dataset receipts cũ có150generations/270nativeHTTP, gồm cả V1 superseded; khác effective90outputs của pilot V2. Đây không phải account/day usage, không cộng thay remaining quota trực tiếp. Khi batch40 hoàn tất theo kế hoạch, retained dataset receipts dự kiến270generations/470nativeHTTP (chưa tính preflights/setup). Đây là dự kiến tại PREP; actual train40 đã đối soát ở mục execution bên dưới. Còn1938trainIDs sau union70, không phải đã chạy.

## Hoàn tất PREP

Cần packet/scope/contract/input pins, native dry-run3tiers, synthetic cap probes, notebook clean RunAll/visualQA, tests và hash/link/diff/read-back. LIVE gate vẫnchưa đạt là điều kiện của FULL-RESPONSE-RUN; PREP không thu responses, tạo nhãn hay train router.

## Execution train40 đã đối soát — 05/12/2026

Run `150838-633639-full-response-train40`:40IDs/39groups,10mỗi nguồn,seed42. Local40/Flash40/Pro40 completed,error0/retry0/pending0. Assistant final-only review đúng19/39/40;new40auditREADY40/0,union70READY70/0,nhãn0:35/1:34/2:1. Không human/independent review,productionlabels hoặc heldoutbaseline.

Native budgetPASS:120generations/200HTTP,outputactual40636/reserved409600,modeled public-list USD0.02328961/reserved2.8401664/ceiling2.85. Billed/hardwareunknown/null. **Auxiliary budgetFAIL1:** preflight2HTTP +OllamaCLI HEAD/GET2HTTP=4auxiliary/cap3,total204/cap203. Cap banđầu giữ nguyên;không nâng hồi tố hoặc resetcounter. Checkpoint đếmCLIinvocation1 trướcđó được đính chính bằng journal15:20:11.

RAMmin8852.8MiB,threshold3072MiB,0memorystop;workers1/tuần tự. Notebook27 clean7code/0error/8tables/2PNG/visualPASS;346protectedhasheskhớp,code/config/tests không đổi nên reuse795testsPREP. Trước mọi batch tiếp theo phải có `FULL-RESPONSE-AUX-GUARD/PREP`:đếm từngHTTPtrướckhigửi,kểcảheartbeatHEAD,kiểm bằngmock vàpacketremainingmới. Không dùng lại fullcaps packet đã hết120generations.

[Report](../../2026-12-05/reports/150838-633639-full-response-train40.md) · [Reconciliation](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/collection-reconciliation.json) · [Auxiliary deviation](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/auxiliary-cap-deviation.json) · [Verification](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json).
