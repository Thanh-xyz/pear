# Nhiệm vụ hiện hành

<!-- GIT04-BEGIN -->
**GIT-04 IN_PROGRESS:** người dùng đã yêu cầu push/merge trước, rồi làm `FULL-RESPONSE-AUX-GUARD/PREP`. Đã fetch; base `afc3412`, remote Thanh-xyz/pear, branch `codex/train40-handoff`. GitHub CLI ban đầu là account chỉ đọc; đã chọn credential có sẵn của Thanh-xyz và xác minh quyền push. Readiness PASS; contentcommit `8e1c3d0` đã push, PR [#6](https://github.com/Thanh-xyz/pear/pull/6) OPEN. GitHub báo0CI/statuschecks; không coi làCI PASS. Chưa merge; guard chưa bắt đầu. [Report](../2026-12-06/reports/101509-795851-git-train40-publish-merge.md).
<!-- GIT04-END -->

<!-- STATUS-CHECK-BEGIN -->
**PROGRESS-CHECK DONE — 06/12/2026:** đã đối soát 70 train IDs/9 sources/9 review ledgers, 373 lượt so SHA256 trên 365 file không lệch. Ba mục trạng thái lỗi thời đã được đồng bộ; chưa triển khai task kỹ thuật mới. Ưu tiên1 vẫn **`FULL-RESPONSE-AUX-GUARD/PREP` (TODO offline)**, rồi packet mới và grader follow-up. Còn 1.938 train / 493 val / 494 test; không restart batch40. [Report kiểm tra](../2026-12-06/reports/100516-850331-progress-next-task-check.md) · [Verification](../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json).
<!-- STATUS-CHECK-END -->

<!-- TRAIN40-HANDOFF-BEGIN -->
**FULL-RESPONSE-RUN — train40 collection/review/audit đã hoàn tất; budget phụ FAIL1, task tổng PARTIAL.**120generations/200nativeHTTP đúng cap;auxiliary4/cap3 nên tổng204/cap203. Audit mới40READY,union70trainREADY;nhãn0:35/1:34/2:1. RAMmin8852.8MiB/0memorystop. [Report](../2026-12-05/reports/150838-633639-full-response-train40.md) · [Verification](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json). Không restart invocation đã đóng.
<!-- TRAIN40-HANDOFF-END -->

Cập nhật ngay sau mỗi kết quả mới, gồm PARTIAL/FAIL/BLOCKED. [Progress](progress.md) · [Lộ trình](project.md).

**Mốc trước: FULL-RESPONSE-BUDGET/PREP DONE offline**, run [144727-716013-full-response-budget-prep](../2026-12-05/reports/144727-716013-full-response-budget-prep.md). Pin40trainIDs/39groups,10/source,overlap0 với pilot;795tests/Notebook26/native dry-run vàbudgetprobesPASS. **Đợt PREP không generation/API.** PR [#5](https://github.com/Thanh-xyz/pear/pull/5) đãmerge bằng Thanh-xyz trước task này, main `afc3412`.

## Ưu tiên tiếp theo

**Lệnh hiện hành:** hoàn tất `GIT-04` trước khi triển khai task1. Chỉ đợt publication hiện tại được ủy quyền push/merge; task guard sau merge làm local.

1. **`FULL-RESPONSE-AUX-GUARD/PREP` — TODO offline, ưu tiên1.** Đưa mọi auxiliary HTTP qua dispatch counter trước khi gửi, gồm heartbeat HEAD của CLI; không coi một CLI invocation là một request. Thêm mock HEAD+GET, cap exhaustion và accounting fixture. Giữ actual204HTTP của run cũ, không sửa receipt hoặc nâng cap hồi tố. Không cần gọi model để kiểm guard.
2. **`FULL-RESPONSE-BUDGET/NEXT` — TODO.** Sau guard, đối soát9physical sources và spent receipts; pin packet bounded mới cho1938trainIDs còn lại,493val và494test theo protocol. Chọn whole groups, loại70trainIDs/nhóm đã phủ; khai báo metadata/HEAD, timeout/deadline, token/USD reserve và RAMgate3072MiB trước launch. Remaining quota ngày chưa biết; không dùng budget cũ hoặc đổi namespace để reset. Chưa launch batch mới.
3. **`LABEL-01-GRADER-FOLLOWUP` — TODO offline.** New40 có12grading-gap records; raw29assigned/11unknown nhưng reviewed40READY. Tạo fixture theo ID/hash/đáp án cuối, phân biệt parser unknown với sai toán;44.99 không được nới thành45. Giữ raw/ledger và audit provenance, không sửa gold theo model.
4. **`LABEL-01 → EDA-01-ROUTING → BASELINE-01`.** Mới có reviewed audit70trainIDs;productionlabels,full2.995coverage vàval/testmetrics chưa đạt. Unknown/error không là nhãn3. Chỉ làm routingEDA/baselineheldout sau đủ response/label/protocol,không train nhiều lớp từ70câu development mất cân bằng.
5. **DATA follow-up và router.** `DATA-02-IR`/`DATA-05-FOLLOWUP` giữ riêng các scope/ID/hash còn mở;không lặp queue72/replacementreview đã đóng. R1/R2/R3 tuần03 sau dữ liệu/nhãn phù hợp;val493/test494 không dùng để chỉnh prompt/model/caps.

## Trạng thái task

| Task ID | Tuần | Trạng thái | Bằng chứng / phần còn |
|---|---|---|---|
| GIT-04 |02|IN_PROGRESS|Push/PR/merge batch train40 và tracking trước task guard; [report](../2026-12-06/reports/101509-795851-git-train40-publish-merge.md) |
| PROGRESS-CHECK |02|DONE — 06/12/2026|Đối soát artifact/hash; sửa 3 mục trạng thái lỗi thời; [report](../2026-12-06/reports/100516-850331-progress-next-task-check.md) |
| GIT-03 | Chung | DONE | PR#5merged bằngThanh-xyz,mainafc3412 |
| DOCS-04 | Chung | DONE | Ngoàicùng4file,lịch sửgiữtronghistory |
| PILOT-01-GROQ-V2-RUN |02|DONE — train30|[V2 report](../2026-12-05/reports/110654-731957-groq-v2-qualification27.md),reviewed30READY;khôngrerun |
| FULL-RESPONSE-BUDGET/PREP |02|DONE — offline|40 IDs / 39 nhóm / 10 câu mỗi nguồn,scope/caps/dryrun/probes/Notebook26/795testsPASS |
| FULL-RESPONSE-RUN |02|PARTIAL — train40 data DONE; auxiliary cap FAIL1|120completed/review120;70train auditREADY;actual204/cap203HTTP |
| FULL-RESPONSE-AUX-GUARD/PREP |02|TODO — ưu tiên1|Count mọi HTTP phụ;mock HEAD+GET,không API |
| FULL-RESPONSE-BUDGET/NEXT |02|TODO|Packet mới sau guard/reconciliation;không reset spent |
| LABEL-01-GRADER-FOLLOWUP |02|TODO|12grading-gap records mới,giữ exact-math/provenance |
| LABEL-01 |02|PARTIAL|Reviewed train70auditREADY;productionlabels/heldout chưa xuất |
| EDA-01-ROUTING |02|TODO|Cần nhãnđủcoverage/source/split |
| BASELINE-01 |02|TODO|Cầnresponses/labelsheldout,theoprotocol |
| ROUTER-01 |03+|TODO|R1/R2/R3,baseline vàlabels phù hợp |
| DATA-02-IR / DATA-05-FOLLOWUP |01|PARTIAL — riêng|Hồsơscope/ID/hash vàMATHcases cònmở |

## Quy tắc tiếp tục

[Plan model](plans/free-model-integration.md), [pilot](plans/groq-pilot.md), [grader checklist](checklists/grader-pilot-checklist.md). LocalQwen2.5:3B→Groq20B→Groq120B;OpenRouterfreeopt-inriêng,khôngsilentfallback. Billedfeeunknown/null,publicmodeledcostbáoriêng. Task/checkpointcũở[history](history/next-steps-before-layout-2026-12-05.md);khôngdùngTODOcũ làmhiệntrạng.

PR/merge trước đó đã hoàn tất. PREP/RUN sau merge chỉ local, chưa stage/commit/push. [Report hiện hành](../2026-12-05/reports/150838-633639-full-response-train40.md).
