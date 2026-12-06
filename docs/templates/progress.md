# Tiến độ project

<!-- GIT04-BEGIN -->
**GIT-04 IN_PROGRESS:** người dùng đã yêu cầu push/merge trước, rồi làm `FULL-RESPONSE-AUX-GUARD/PREP`. Đã fetch; base `afc3412`, remote Thanh-xyz/pear, branch `codex/train40-handoff`. GitHub CLI ban đầu là account chỉ đọc; đã chọn credential có sẵn của Thanh-xyz và xác minh quyền push. Readiness PASS; contentcommit `8e1c3d0` đã push, PR [#6](https://github.com/Thanh-xyz/pear/pull/6) OPEN. GitHub báo0CI/statuschecks; không coi làCI PASS. Chưa merge; guard chưa bắt đầu. [Report](../2026-12-06/reports/101509-795851-git-train40-publish-merge.md).
<!-- GIT04-END -->

<!-- STATUS-CHECK-BEGIN -->
## PROGRESS-CHECK — đối soát ngày 06/12/2026

**DONE phạm vi kiểm tra trạng thái; tuần02 vẫn PARTIAL.** Đối chiếu dataset V2, 9 physical response sources, 9 review ledgers và 3 train40 receipts: 70/2.008 train IDs có đủ ba tầng (**3,49% train; 2,34% toàn dataset**), audit 70 assigned / 0 unknown, nhãn 0:35 / 1:34 / 2:1. Còn 2.925 IDs = 1.938 train + 493 val + 494 test. Đây là audit development do assistant rà final-only ở đợt trước, không phải production labels hoặc heldout metrics.

Kiểm SHA256 read-only **373 lượt so sánh / 365 file duy nhất, 0 drift / 0 missing**; gồm 346 protected inputs của train40. Sửa 3 mục trạng thái lỗi thời trong progress/week02: batch40 đã thu/rà, remaining sau union70 và task kế tiếp. Không gọi model, review mới, chạy lại pytest/notebook hay thay raw/gold. Test 795 PASS thuộc đợt PREP trước, không phải lượt chạy hôm nay. `FULL-RESPONSE-AUX-GUARD/PREP` vẫn TODO ưu tiên1; budget cũ giữ **204/cap203 HTTP, FAIL1**.

[Report kiểm tra](../2026-12-06/reports/100516-850331-progress-next-task-check.md) · [Verification](../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json).
<!-- STATUS-CHECK-END -->

<!-- TRAIN40-HANDOFF-BEGIN -->
## FULL-RESPONSE-RUN — train40 đã thu/rà; sai lệch budget phụ

Run `150838-633639-full-response-train40`, tuần02. **Collection, review và audit DONE trong scope40; budget tổng PARTIAL vì auxiliary HTTP vượt cap1.** Không đánh dấu full2.995 hoặc production labels đã xong.

| Tầng | Completed | Review đúng | Review sai | Unknown |
|---|---:|---:|---:|---:|
| Local Qwen2.5:3B |40|19|21|0|
| Groq GPT-OSS20B |40|39|1|0|
| Groq GPT-OSS120B |40|40|0|0|

120/120 generations,200/200 nativeHTTP, error0/retry0/pending0. Auxiliary thực tế4/cap3: preflight2 + `ollama ps`2 (HEAD heartbeat và GET `/api/ps`); tổng **204/cap203**. Checkpoint trước đã đếm CLI invocation thành1HTTP; journal đính chính, không reset chi tiêu hoặc che bằng testPASS. [Sai lệch và bằng chứng](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/auxiliary-cap-deviation.json).

New40 gồm39nhóm,10IDs/nguồn,seed42,không trùng ID/nhóm với pilot30. Raw29assigned/11unknown → reviewed40assigned/0unknown,nhãn0:19/1:20/2:1. Union9physical sources: **70trainIDs READY70/0**,nhãn0:35/1:34/2:1;local/flash/pro đúng35/67/68 trên70. Non-monotonic localđúng/Prosai2/70.34finding records/25IDs mới;12grading-gap records. Không sửa raw/gold;assistant context-aware final-only,không human/independent/blind.

RAM available thấp nhất từ khi bật watchdog **8852.8MiB (~8.65GiB)**,ngưỡng3072MiB,2479samples/0stop;workers1/tuần tự. Notebook27 cleanRunAll7code/0error/8tables/2PNG/4.054s,peak kernel208.7MiB,visual/CLI parity/networkguardPASS.346protectedfiles/0drift/0missing;70code/config/testfiles không đổi,nên tái dùng795testsPASS từPREP,không chạy lại fullsuite. Actualoutput40636/409600reserved;public-list modeledUSD0.02328961/reserved2.8401664(ceiling2.85),billed/hardwareunknown.

**Tiếp theo:** `FULL-RESPONSE-AUX-GUARD/PREP` rồi packet mới cho phần còn lại1938train/493val/494test. Không restart packet đã dùng hết120lượt hoặc tự mở thêm generation. Chưa productionlabels/heldoutbaseline/routertraining.

[Report](../2026-12-05/reports/150838-633639-full-response-train40.md) · [Notebook27](../../notebooks/27_full_response_train40.ipynb) · [Reconciliation](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/collection-reconciliation.json) · [Readiness](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/readiness-execution.json) · [Verification](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json).
<!-- TRAIN40-HANDOFF-END -->

Cập nhật ngay sau mỗi kết quả mới, gồm PARTIAL/FAIL/BLOCKED. [Task tiếp](next-steps.md) · [Lộ trình](project.md).

## FULL-RESPONSE-BUDGET/PREP — DONE phạm vi offline

Run `144727-716013-full-response-budget-prep` sau khi PR #5 merge. Pin **40 train IDs /39 complete groups,10 mỗi nguồn** từ1978eligible ngoài pilot30; ID overlap0/group overlap0,seed42. Val493/test494 giữ ngoài scope. Tất cả40 mới `not_reviewed`; đây là scope dự kiến, **chưa có40responses mới**.

| Tier | Generation cap | Native HTTP cap | Tổng output cap | Modeled USD reserve | Deadline s |
|---|---:|---:|---:|---:|---:|
| Local |40|40|40960|0.00|3600|
| Flash20B |40|80|122880|0.94|3000|
| Pro120B |40|80|245760|1.91|3000|

Tổng120generation/200nativeHTTP +tốiđa3preflightGET,409600output tokens; modeled reserve2.85USD, billed/hardware unknown/null. Cloud tuần tự1RPM,65s nghỉ giữa tiers; giá/contextbound dùng bằng chứng cũ đãpin, phải kiểm lại quota/Free/model metadata trước launch. Input tokens chính xác chưa biết; context131072 chỉ là reservation bound.

**Kiểm chứng:**795tests PASS/6.86s;targeted48PASS;native dry-run3/3 và syntheticbudgetprobes3/3PASS. Notebook26 clean .venv RunAll7code/0errors/10tables/1PNG/2.472s,networkguard/visualQA PASS.306pre-existing protected files giữhash,0drift/0mất; source/raw/ledger/config cũ không đổi. **Generation/API0**, response root vàclaimvắng;khônglabels/training. Các lỗi selector/fixture/Styler ban đầu cótrace vàđãrecovery,khôngnớiguard.

[Report](../2026-12-05/reports/144727-716013-full-response-budget-prep.md) · [Notebook26](../../notebooks/26_full_response_budget_preparation.ipynb) · [Plan](plans/full-response-budget.md) · [Packet](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/packet.json) · [Execution plan](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/execution-plan.json) · [Cumulative budget](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/cumulative-budget.json) · [Verification](../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/verification.json).

**Chưa live-admitted.** Native RunLimits chỉ per invocation; chưa có auto-resume. Không chạy lại full caps hoặc đổi namespace để reset. Continuation cần receipt/hash reconciliation, trừ mọi spentattempt/reservation vàelapseddeadline trước packet mới. PREP bắtđầuspent0;10 datasetreceipts cũ150gen/270HTTP làhồsơ khácscope/accountquota,không đồngnghĩapilot90 hoặcremainingquota.

## GIT-03 — PR và merge DONE

PR [#5](https://github.com/Thanh-xyz/pear/pull/5) đã merge bằng Thanh-xyz; merge `afc341266862baff527ff2b51ccc24751d6981c9`, local main đãđồngbộ trướcPREP. Local suite775PASS trướcmerge;GitHub khôngbáoCIchecks,khôngsuybranchpolicytừđó. [Report](../2026-12-05/reports/143913-952435-git-pr-merge.md). PREP/handoff saumerge chỉlocal,chưacommit/push.

## DOCS-04 — DONE

Templates ngoài cùng4files,27tài liệuđãgom;historygiữviewcũ. [Report](../2026-12-05/reports/140942-802874-templates-cleanup.md).

## Model và pilot mới nhất đã xác minh

**PILOT-01-GROQ-V2-RUN DONE — chỉ trong phạm vi 30 train IDs**, run `110654-731957-groq-v2-qualification27`. Có 54 generations mới, reuse 6 cloud responses V2 và local30 trước đó; effective 90/90 outputs hợp lệ, không unknown.

| Tier | Đúng | Sai | Unknown | Tổng |
|---|---:|---:|---:|---:|
| Qwen2.5:3B local | 16 | 14 | 0 | 30 |
| Groq GPT-OSS20B (`flash`) | 28 | 2 | 0 | 30 |
| Groq GPT-OSS120B (`pro`) | 28 | 2 | 0 | 30 |

Shared reviewed audit: **30 assigned / 0 unknown**, nhãn **0:16 / 1:14**, chưa có class 2/3 trong pilot. Review là assistant context-aware final-only, không human/independent/blind. Không suy chất lượng toàn dataset hoặc train router từ mẫu này. Cloud có 7 finding records / 4 question IDs; không sửa gold.

Default đã áp dụng output caps **3072/6144**, dispatch **1 RPM**, giữ model/key/tier definitions. Public-list modeled cost V2 cả 30/tier **0.02270937 USD**; billed fee và hardware cost **unknown/null**. Quota 1.000 RPD / 8.000 TPM là quan sát ở run cũ, cần kiểm lại trước launch.

[Report V2](../2026-12-05/reports/110654-731957-groq-v2-qualification27.md) · [Notebook25](../../notebooks/25_groq_v2_qualification.ipynb) · [Manifest sáu physical sources](../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/pilot-v2-response-sources.json) · [Verification V2](../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/verification.json).

Đợt V2 đã chạy **775 tests PASS**, Notebook25 clean Run All 7 code / 0 lỗi, visual QA PASS. Đây là bằng chứng đợt trước; đợt DOCS-04 chỉ kiểm tài liệu và tính nguyên vẹn, không chạy lại inference/benchmark.

## Dữ liệu hiện hành

- Release `150506-226498-data-registry-v2`: **2.995 câu / 2.932 nhóm**, train/val/test **2.008 / 493 / 494**; MATH 900, ViGSM8K 1.000, ViMathQA 900, VNHSGE 195 (target=null).
- Dataset SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA256 `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.
- 171 dispositions đã compose: 89 fix / 49 quarantine / 33 review; 106 replacement decisions mới đã áp, 101 selected IDs mới có hash-bound review/correction, replacement pending 0. Các scope này có thể giao nhau, không cộng thành coverage.
- Human review theo xác nhận người dùng; chưa có artifact scope/ID/hash/disposition để thống kê coverage. Không yêu cầu review lại toàn bộ vì thiếu hồ sơ. Coverage VN 2.096/2.096 là scope V1 đã đóng, không tự kế thừa cho V2.
- DATA-02/03 và DATA-COMPLETION còn PARTIAL: danh sách 8 targeted MATH IDs chưa có; `math-intermediate_algebra-1026`, `math-precalculus-627` và quarantine/caveat chỉ mở lại khi có evidence mới.

[Release summary](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/release-summary.json) · [Native verify](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/native-verification.json) · [Notebook12](../../notebooks/12_data_registry_v2_release.ipynb).

## Trạng thái tám tuần

| Tuần | Trạng thái | Phần còn thiếu |
|---|---|---|
| [01](weeks/week01.md) | PARTIAL — DATA V2/setup/pilot30 đạt | Hồ sơ review và DATA follow-up còn mở |
| [02](weeks/week02.md) | PARTIAL — pilot30 + batch40 collection/review/audit DONE; union70 train READY | Auxiliary guard còn TODO sau cap FAIL1; chưa full responses/production labels/routing EDA/heldout baseline |
| [03](weeks/week03.md) | TODO — metrics/simulation prep đã có | Router cổ điển và đánh giá trên dữ liệu thật |
| [04](weeks/week04.md) | TODO | Router nâng cao |
| [05](weeks/week05.md) | TODO | Prompt chaining, cache |
| [06](weeks/week06.md) | TODO | Proxy, demo, benchmark |
| [07](weeks/week07.md) | TODO | Phân tích lỗi, ablation, báo cáo |
| [08](weeks/week08.md) | TODO | Buffer, hoàn thiện |

EDA cấu trúc và code metrics/labels/baseline đã kiểm offline; chưa phải routing EDA hoặc model benchmark thật. Còn **2.925 IDs** ngoài union70: **1.938 train + 493 val + 494 test** chưa có coverage ba tầng theo contract V2. Val/test đóng băng, không dùng để chỉnh prompt/model/caps.

## Lịch sử và giới hạn

[Toàn bộ progress trước khi dọn](history/progress-before-layout-2026-12-05.md) · [Task board cũ](history/next-steps-before-layout-2026-12-05.md) · [Dashboard cũ](history/readme-before-layout-2026-12-05.md). Giữ raw/ledger/dataset cũ; missing/error là unknown, không phải model sai hoặc nhãn 3. Chỉ local; chưa commit/push/merge cho đợt này.
