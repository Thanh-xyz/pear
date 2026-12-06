# FULL-RESPONSE-BUDGET/PREP — hoàn tất chuẩn bị offline

- Task: FULL-RESPONSE-BUDGET/PREP / tuần02, ngày 05/12/2026, Asia/Ho_Chi_Minh.
- Run: `144727-716013-full-response-budget-prep`. Trạng thái: **DONE cho PREP; chưa live-admitted**.
- [Progress](../../templates/progress.md) · [Task tiếp theo](../../templates/next-steps.md) · [Plan chi tiết](../../templates/plans/full-response-budget.md) · [Notebook26](../../../notebooks/26_full_response_budget_preparation.ipynb).

## Thứ tự thực hiện và phạm vi

Đã xác minh PR [#5](https://github.com/Thanh-xyz/pear/pull/5) MERGED bằng tài khoản Thanh-xyz, merge commit `afc341266862baff527ff2b51ccc24751d6981c9`. Local `main` đã fast-forward về merge commit trước khi mở run PREP này. Source commit PR là `3dcc0ef`; local suite trước merge 775 PASS. GitHub không báo status checks; không coi mergeState CLEAN/reviewDecision rỗng là bằng chứng đầy đủ về branch protection.

Đợt này chỉ chuẩn bị offline, không model/API generation, không production labels hoặc router training. Những thay đổi PREP/handoff sau merge còn local, chưa stage/commit/push.

## Input và scope đã pin

Dataset V2 `150506-226498-data-registry-v2`,2.995 rows/2.932 groups;train2008/val493/test494. Dataset SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA256 `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.

Shared validator kiểm sáu physical pilot sources và ledgers theo hash/contract, reviewed train30 READY. Còn1.978 eligible train IDs; chọn **40 IDs thuộc39 nhóm đầy đủ,10 câu mỗi nguồn**, seed42, không trùng ID hoặc nhóm với pilot30. Không dùng gold/verdict để chọn batch. Val/test giữ ngoài packet. Nếu scope40 hoàn tất thì còn1.938 train IDs ngoài scope này; hiện chưa chạy các câu đó. Mọi câu mới vẫn `not_reviewed`.

Logic dùng chung nằm trong `src/response_budget.py`; CLI `scripts/prepare_response_budget.py` không có live option và không overwrite packet có sẵn. Notebook26 gọi lại đúng logic, đối chiếu packet và input hashes. Native runner/config/grader cũ giữ nguyên. [Packet](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/packet.json) · [Input hash baseline](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/before-hashes.json).

## Budget dự kiến — chưa tiêu

| Tier | Generations | Metadata HTTP | Native HTTP | Output/call | Tổng output | Modeled USD ceiling | Deadline s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Local |40|0|40|1024|40960|0.00|3600|
| Groq20B |40|40|80|3072|122880|0.94|3000|
| Groq120B |40|40|80|6144|245760|1.91|3000|
| Tổng |120|80|200|—|409600|2.85|9600|

Preflight được phân bổ thêm tối đa3 metadataGET/0generation, deadline120s; cooldown65s giữa cloud tiers. Tổng native+preflight cap203HTTP,120generation, tổng wall admission budget9785s; đây là trần, không phải dự báo runtime. Workers1/retry0; timeout90s local/60s cloud. Các tầng chạy tuần tự, cloud1RPM. Context131072 là metadata snapshot cũ dùng để reserve input bảo thủ, không phải exact token count. Giá cấu hình dùng modeled public-list basis; **billed fee/hardware cost unknown/null**, không biến Free thành invoice0.

[Execution plan](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/execution-plan.json) · [Lệnh dự kiến, chưa thực thi live](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/planned-commands.sh) · [Cumulative budget](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/cumulative-budget.json).

10 dataset receipts trước đó ghi150 generations/270 nativeHTTP, gồm cloud V1 superseded; khác90 effective outputs của pilotV2. Không dùng số này làm account/day usage hoặc remaining quota. Nếu batch mới hoàn tất, retained dataset counts dự kiến270generations/470nativeHTTP, chưa tính setup/preflights. Hiện packet mới spent0.

## Kiểm chứng thực chạy

- Native dry-run local/flash/pro:3/3 PASS, selected40/pending40 cùng ID order, config fingerprint và scope hash đúng; không tạo response root hoặc claim. [Dry-run verification](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/dry-run-verification.json).
- Synthetic RunLimits probes:3/3 PASS; reserve đủ40 generations/tier rồi attempt tiếp bị chặn `request_limit`; không tiêu live budget. [Budget probes](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/budget-probes.json).
- Targeted48 PASS/0.50s. Full **795 PASS/6.86s**,20 test mới. [Full tests](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/tests-full.json).
- Notebook26 external clean `.venv` kernel:7code/0errors/10HTMLtables/1PNG/2.472s; runtime network-denial probe PASS. Shared builder tái tạo packet khớp. [Execution](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/notebook-execution.json).
- Visual QA:đã xem PNG, axes bắt đầu0, nhãn40/80/80 và0/.94/1.91 đọc được, không overlap/clipping; bảng HTML không bị rút gọn thành ellipsis, embedded PNG bytehash khớp. Không phải screenshot toàn Jupyter. [Visual QA](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/visual-qa.json).
- 306 protected pre-existing files giữ hash/0drift/0mất, gồm raw/interim/versioned datasets/responses/config/source/scripts/tests/notebooks trước PREP. Prior source/review ledgers được shared validator đối chiếu hash. [Protected hashes](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/protected-hash-verification.json). Kiểm links/diff/read-back cuối ở [verification](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/verification.json).

## Lỗi đã quan sát và recovery

1. Targeted lần đầu46PASS/2FAIL: greedy chọn nhóm bỏ lỡ tổ hợp vừa quota; thay bằng bounded subset-sum, giữ seeded whole-group order. Không nới guard. [Trace](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/tests-targeted-initial.json).
2. Full lần đầu794PASS/1FAIL: fixture dùng pathname chưa tồn tại khi thêm hash pins. Notebook lần đầu lỗi cellcuối do Styler cần `jinja2`; giữ notebook/error ban đầu, chuyển sang DataFrame HTML có escape bằng thư viện sẵn có, không cài dependency. [Trace](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/verification-intermediate.json).
3. Full lần sau794PASS/1FAIL: test fixture dùng trùng `manifest.json` cho dataset và response sources; đổi response manifest sang `prior-sources.json`, giữ validator. [Trace](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/tests-full-second.json). Kết quả cuối795PASS như trên; không rerun model hoặc sửa packet để né lỗi.

## Giới hạn và bàn giao

PREP hoàn tất không phải execution. Trước launch phải kiểm lại Free plan, model metadata và shared quota; quan sát1000RPD/8000TPM từ run trước không bảo đảm quota/throughput mới. Pin one-time exclusive claim, input hashes và counters trước native commands. Không fallback/model drift/cap escalation. Native RunLimits chỉ per invocation; **chưa có auto-resume**. Không restart hoặc đổi namespace để nhận lại full caps. Continuation đòi hash-bound receipt reconciliation, trừ toàn bộ attempts/reservations và elapsed admission time từ phân bổ gốc; unknown chưa đối soát thì dừng.

Đã đồng bộ dashboard/progress/next-steps, checklist tuần02, plan index và report index. Milestone tuần02 vẫn PARTIAL; chưa thu batch40/fulldataset, chưa productionlabels/routingEDA/heldoutbaseline hoặc routertraining. `FULL-RESPONSE-RUN` là bước tiếp theo và còn live gates. Git:main ở merge afc3412, PREP và handoff local chưa commit/push; không tạo PR thứ hai.

**Kiểm cuối bàn giao:** navigation/layout17PASS;0brokenlocaltargets;`git diff --check`PASS;260files so4credentialvalues/0finding,khônginsecret. HEADvàorigin/main cùng`afc3412`;PRauthorvàmergedByđềuThanh-xyz. [Final verification](../../../data/processed/audits/2026-12-05/144727-716013-full-response-budget-prep/verification.json).
