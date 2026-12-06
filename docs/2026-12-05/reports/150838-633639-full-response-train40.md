# FULL-RESPONSE-RUN — thu và review batch train40

Run `150838-633639-full-response-train40` · Tuần02 · Ngày05/12/2026 · Asia/Ho_Chi_Minh.

**Đã hoàn tất collection, review và audit trong phạm vi40 câu mới. Ngân sách phụ có sai lệch1HTTP: tổng204/cap203.** Đây chưa phải hoàn tất toàn bộ2.995 câu.

[Tiến độ](../../templates/progress.md) · [Task tiếp theo](../../templates/next-steps.md) · [Plan](../../templates/plans/full-response-budget.md) · [Notebook27](../../../notebooks/27_full_response_train40.ipynb).

## Phạm vi và đầu vào

- DatasetV2 `150506-226498-data-registry-v2`:2.995 dòng/2.932 nhóm; train2008, val493, test494.
- DatasetSHA: `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`.
- ManifestSHA: `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.
- Dùng đúng packetPREP144727:40trainIDs/39wholegroups,10 câu mỗi nguồn,seed42. Không trùng ID hoặc nhóm với pilot30; val/test nằm ngoài phạm vi.
- Giữ contractV2: local `qwen2.5:3b`, Groq `openai/gpt-oss-20b` và `openai/gpt-oss-120b`; output caps1024/3072/6144. Cloud chạy tuần tự1RPM, một worker, nghỉ65s giữa hai tầng, retry0. Không đổi model, fallback hoặc sửa gold.

## Kết quả thực chạy

| Tầng | Completed | Review đúng | Review sai | Unknown | Input tokens | Visible + reasoning tokens | Modeled USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Local Qwen2.5:3B |40|19|21|0|6583|5780|0.00000000|
| Groq GPT-OSS20B |40|39|1|0|9116|17189|0.00773776|
| Groq GPT-OSS120B |40|40|0|0|9116|17667|0.01555185|

Có120/120 generation attempts và200/200nativeHTTP; tất cảHTTP200, error0, retry0, pending0. Ba native receipts đều `COMPLETED`; local đềuSTOP, cloud đềucompleted. Các response đã hoàn tất không bị chạy lại.

[Reconciliation](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/collection-reconciliation.json) · [Launcher result](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/launcher-result.json).

## Sai lệch HTTP phụ

Hai HTTP preflight đã được ghi trực tiếp. Lệnh chẩn đoán `ollama ps` lúc **15:20:11** còn gửi **HEAD `/` và GET `/api/ps`**, đềuHTTP200. Một CLI invocation tạo hai HTTP; checkpoint trước đã đếm thiếu heartbeatHEAD. Đối soát này chỉ đọc journal cục bộ, không gọi thêm API.

| Khoản | Actual | Cap | Kết luận |
|---|---:|---:|---|
| Generation attempts |120|120|PASS|
| Native HTTP |200|200|PASS|
| Auxiliary HTTP: preflight2 + CLI2 |4|3|**FAIL: vượt1**|
| Tổng HTTP |204|203|**FAIL: vượt1**|

Không có generation phụ. Cap ban đầu và actual spend được giữ nguyên; không nâng cap hồi tố, xóa receipt hoặc reset namespace. Native transport có guard nhưng CLI chẩn đoán nằm ngoài guard đó. Trước batch mới phải đếm mọi auxiliary dispatch trước khi gửi, kể cả heartbeatHEAD.

[Deviation](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/auxiliary-cap-deviation.json) · [Journal evidence](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/auxiliary-http-filtered-journal.json). Các kiểm tra QA đạt không xóa ngoại lệ ngân sách này.

## Token, cost và quota

Tổng input24.815tokens; visible+reasoning **40.636tokens**, reasoning chỉ cộng một lần. Reserved409.600outputtokens; modeled reserve2.8401664USD nằm trong ceiling2.85USD. Usage theo public-list basis là **0.02328961USD**. Đây không phải invoice; billedfee và localhardwarecost vẫn **unknown/null**. Số0 của local trong bảng chỉ là modeled API basis, không phải chi phí phần cứng bằng0.

Groq Free/$0/CurrentPlan, hai model active/context131072 và Ollama digest đã kiểm trước launch. Org limits mỗi model:30RPM/1000RPD/8000TPM/200000TPD; project không override, quota còn lại trong ngày unknown. Pro worst reserved output245760 vượtTPD200000 đã được ghi trước launch. Đợt này đủ40 nhờ actualusage thấp hơn reservation; không suy ra remainingquota.

Mọi attempt đều tiêu reservation. Không hoàn lại admission budget theo actualusage; allocation120generations của packet đã dùng hết và không được restart.

[Metadata](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/preflight.json) · [Quota](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/quota-browser-evidence.json).

## Bộ nhớ và yêu cầu tránh OOM

Chạy một worker, tuần tự; không chạy notebook hoặc test nặng trong collection. Watchdog đọc `/proc/meminfo` mỗi2s, dừng khi MemAvailable dưới3072MiB; cloud còn có memorygate trước HTTP, không tự restart.

Trong2479 mẫu đã ghi, MemAvailable thấp nhất **8852.8MiB (~8.65GiB)**; không có stoprequest do bộ nhớ, ba nativeworkers đều thoát0. Monitoring bắt đầu sau khi localworker đã chạy nên không khẳng định phần chưa có mẫu.

Notebook chỉ chạy sau khi nativeworkers đóng. Lần RunAll cuối: peak kernel208.7MiB; MemAvailable trước/sau14587.0/14499.9MiB; kernel đã shutdown và reap. Đây là quan sát của đợt chạy, không phải bảo đảm cho mọi workload khác.

[Memory policy](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/memory-policy.json) · [Guard probe](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/memory-guard-verification.json) · [Biểu đồ RAM](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/train40-memory.png).

## Review và findings

Đã pin40 lời giải trong pha chỉ đọc câu hỏi, trước khi hiển thị gold/modeltext của pha hiện tại; sau đó đối chiếu40gold được hỗ trợ, không sửa gold. Review là **assistant session, context-aware, final-answer only**, không phải human, independent hoặc blindreview; `math-intermediate_algebra-612` có thể đã xuất hiện đáp án trong ngữ cảnh trước. Review không chứng nhận mọi bước lập luận.

- Local raw:16 đúng/14 sai/10unknown → reviewed19/21/0.
- Flash raw:38/0/2 → reviewed39/1/0.
- Pro raw và reviewed:40/0/0.
- Có **34finding records/25uniqueIDs**:22incorrect-finalrecords và12grading-gaprecords. Số findings khác số mẫu độc nhất.
- Flash ở `math-precalculus-116` trả44.99 thay vì45; Pro trả đúng45. Flash ở VNH2019_19 chỉ trảB: rawparserunknown nhưng manualcorrect.

Raw/gold giữ nguyên. Snapshot review bind rawfile/record/textSHA và sourceledger; sharedvalidators đạt. [Gold comparison](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/gold-comparison-summary.json) · [Local review](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/local-closed-review-summary.json) · [Flash review](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/flash-closed-review-summary.json) · [Pro review](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/pro-closed-review-summary.json).

## Audit readiness

| Scope/view | Assigned | Unknown | Nhãn |
|---|---:|---:|---|
| New40raw |29|11|0:15,1:14|
| New40reviewed |40|0|0:19,1:20,2:1|
| Union70raw |53|17|0:29,1:24|
| Union70reviewed |70|0|0:35,1:34,2:1|

Giữ9physical sources:6pilot cũ và3train40 mới, nguyên recordnumber/path/rawSHA/ledgerSHA; không concatenate raw. Hai batch không trùng ID/nhóm. Cả70 câu thuộc splittrain của datasetV2, dù rawID có thể chứa chữtest.

Mỗi tầng đủ70responses; reviewedcorrect local35, Flash67, Pro68. Có2/70 trường hợp local đúng nhưng Pro sai, chỉ là quan sát audittrain. Bốn nativeCLIcheck-only có exit2/0/2/0 như dự kiến; sharednotebookjoin khớp CLI.

Không viết production `labels.jsonl`, không coi missing/error là nhãn3. Full2.995, heldoutbaseline và routertraining chưa chạy. Mẫu development cân bằng theo nguồn không chứng minh accuracy hoặc phân bố nhãn toàn bộ.

[CLI readiness](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/readiness-execution.json) · [Manifest40](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/train40-response-sources.json) · [Manifest70](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/train70-response-sources.json) · [Scope70](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/scope-train70.json).

## Kiểm chứng và recovery

- Notebook27 RunAll từ kernel.venv sạch:7code/0errors/8HTMLtables/2embeddedPNG,4.054s; networkguard, CLIparity và visualQA đạt. Hai điều chỉnh đọc biểu đồ được kiểm lại offline; bản trước sửa giữ trong artifact. Không modelrerun. PNGembedded khớp file.
-346protectedfiles giữ hash,0drift/0missing;70code/config/testfiles không đổi. **Tái dùng795testsPASS/6.86s từ PREP**, không tuyên bố vừa chạy lại fullpytest.9launcher mockchecks, memoryguardprobe và4nativeCLIchecks là kiểm trực tiếp cho execution.
-Helper thiếuSympy được thay bằng stdlibFraction/arithmetic, không cài dependency. Reviewcheckpoint gặp KeyError do schema local khác, đã recovery trước write và resume process trongfinally; có trace, không generation/retry phụ.
-Secret scan chỉ so sánh keybytes cục bộ, không in value; `.env` ignored0600. Kết quả link/diff/secret/read-back cuối và số file thực kiểm ở verification. Budget phụ vẫnFAIL1, tách khỏi các QAchecks đạt.

[Notebook execution](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/visual-qa.json) · [Immutable proof](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification-inputs.json) · [Launcher probes](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/launcher-verification.json) · [Verification cuối](../../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json).

## Bàn giao và Git

Đã cập nhật progress, next-steps, dashboard, week02 và plan; thư mục ngày chỉ có README/reports. Notebook27, response/review/manifests là kết quả mới. Source/config/tests/oldraw/oldledger không đổi trong execution; các thay đổi PREP có sẵn được bảo toàn.

Ưu tiên tiếp theo là **FULL-RESPONSE-AUX-GUARD/PREP**, rồi packetremaining mới. Còn1938train/493val/494test chưa có fullresponse. Chi tiết công việc chỉ ở [next-steps](../../templates/next-steps.md); không tự launch thêm batch.

PR#5 và merge `afc3412` bằng Thanh-xyz đã hoàn tất trước PREP. Đợt này **chỉ local trên main; không stage/commit/push/merge**.
