# Báo cáo NEXT32 — kiểm admission hiện tại

- Task: `FULL-RESPONSE-RUN/NEXT32`, tuần02; run `151710-062944-next32-live-admission`, 06/12/2026, Asia/Ho_Chi_Minh.
- **Kết quả: BLOCKED_BEFORE_DISPATCH.** Đã kiểm admission; chưa collection. Không project API, generation, response hoặc claim mới. Browser đọc control-plane/docs được ghi riêng.
- [Tiến độ](../../templates/progress.md) · [Task chung](../../templates/next-steps.md) · [Plan](../../templates/plans/next32-live-admission.md).

## Bằng chứng hiện tại

Đọc Groq console đã đăng nhập: **Free $0 / Current Plan**; Default Project không custom limits, kế thừa organization. Cả `openai/gpt-oss-20b` và `openai/gpt-oss-120b`: **30 RPM / 1.000 RPD / 8.000 TPM / 200.000 TPD**. Đây là giới hạn, chưa phải quota còn lại. Organization usage hiển thị projected spend tháng12 **0,07 USD**, ghi rõ chưa bị tính phí trước upgrade; dữ liệu có thể chậm15phút và dùng UTC. Chart/activity không chứng minh số token còn lại hôm nay; bill mới chưa đo giữnull.

[Groq rate-limit docs](https://console.groq.com/docs/rate-limits) xác nhận quota ở organization, có combined TPM, cached tokens không tính; header `remaining-tokens` là **TPM**, `remaining-requests` làRPD. Không diễn giải header token thành remainingTPD. [Supported models](https://console.groq.com/docs/models) vẫn liệt kê hai model, context131072/maxcompletion65536; giá public Flash0,17/0,36 và Pro0,33/0,71USD mỗi triệu input/output khớp profile đã pin. Đây là public docs; authenticated catalog, local model digest và live RAM chưa probe vì admission thiếu điều kiện. Tab đọc dữ liệu đã đóng.

Snapshots browser/docs cùng SHA256 nằm trong [admission audit](../../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/admission-audit.json). Không đọc key, nâng cấp plan hoặc gửi dữ liệu câu hỏi ra provider.

## Vì sao chưa chạy32

Packet-v4 SHA `b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494` giữ **32 train IDs /31 whole groups /8 mỗi nguồn /seed42**. 70pin rows, receipt inventory và provenance khớp; runtime/response roots và bốn claims chưa tồn tại. Dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`.

| Khoản | Flash20B | Pro120B |
|---|---:|---:|
| Output reserve32call |98.304|196.608|
| Input headroom nếu cả200.000TPD chưa dùng |101.696|3.392|
| Input headroom/call dưới8.000TPM ở output cap |4.928|1.856|
| Context input reservation dùng dự toán |4.194.304|4.194.304|

Prompt thực `solver_prompt` + `SYSTEM_SOLVER` có **12.399 Unicode chars /16.177 UTF8 bytes** cho32call. Không có tokenizerGPT-OSS phù hợp trong môi trường/cache đã kiểm; exactnative tokens/server framing và remaining/reset vẫnunknown. Contentbytes+Prooutput=212.785 là phép tính conditional; **upper bound vượt quota không chứng minh actual sẽ vượt**, nhưng chưa cung cấp bound hợp lệ để chứng minh đủ. Không mặc định lấy actualoutput thấp từ run trước để cấp admission.

Reviewer code trả **5 finding khi tái dùng launcher train40**: schema/caps/claims cũ hardcode40/120gen/200native/2,85USD; worker có thể tồn tại sau waittimeout; cần sharedauxiliary và clockgốc trước dispatch; watchdog/stopgate trước local/request; worker chỉ ghi artifact, coordinator giữ tracking. Chưa sửa launcher trong đợt admission này, không dùng testPASS cũ thay nghiệm thu.

Ba subagent đã làm thật: QA rà launcher rồi kiểm audit độc lập; evidence reviewer kiểm caps/quota; model engineer kiểm prompt rồi chuyển role notebook analyst tạo Notebook32. Coordinator giữ audit/report/tracking và clean execution. Không tầngcon.

## Kết quả kiểm chứng

- [Audit tái tạo](../../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/audit_admission.py): assertions pins/scope/wholegroups/sourcebalance/prompt arithmetic và roots/claims PASS, không constructclient/network. Reviewer import `build_audit()` khớp toàn bộ JSON đã lưu; [final QA](../../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/agent-final-evidence-review.json) PASS_EVIDENCE_SCOPE,0finding mới.
- [Notebook32](../../../notebooks/32_next32_live_admission.ipynb): **clean Run All6code/0errors/7HTMLtables/1,403s**; execution deny requests/socketcreateconnection, khôngmodelclient. MemAvailable trước/sau16.373,01/16.332,79MiB là hai quan sát, không continuousmonitoring. Kernel đãshutdown. [Execution](../../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/visual-qa.json): đã xem3Chrome renders, đọc đủ32IDs/khôngclipping.
- Proposal riêng **28 IDs /27 whole groups /7 mỗi nguồn**: bỏ4singleton cóID trong audit, content13.523 +Prooutput172.032=185.555; còn14.445 trước framing/priorusage. Đây là **conditional proposal, chưa packet/admission**, không sửa scope32 hoặc tự fallback.
- Runtime code/config/test không đổi ở đợt này; fullsuite940PASS/7,05s thuộc NEXT-REFRESH trước và chỉ tái sử dụng sau hashcheck, không chạy lại vì trình bày. Kiểm bảo toàn/link/diff/readback cuối ở [verification](../../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/verification.json).

Coverage giữ70trainREADY; còn1.938train/493val/494test. Không productionlabels, heldoutmetrics hoặc routingtraining mới; future responses mặc địnhnot_reviewed. Giữ nguyên budgettrain40 **204/cap203HTTP FAIL1** và các receipts cũ.

## Checkpoint và Git

Coordinator cập nhật progress/next-steps/dashboard/week02 ngay sau browser evidence, mỗi kết quả subagent, notebook và visual; trạng thái NEXT32 từTODO→IN_PROGRESS→BLOCKED_BEFORE_DISPATCH, tuần02 vẫnPARTIAL. Việc tiếp theo nằm trong task board chung, không tạo backlog theo ngày.

Files mới: Notebook32, plan admission, report này và artifacts. Files cập nhật: tracking/dashboard/tuần/index. Bảo toàn edits có sẵn; không sửa raw/gold/oldpacket/ledger hoặc runtime code. Gitmain `d10e350`, chỉlocal; khôngstage/commit/push/merge.

Kiểm cuối:2.700 protected files và82 tested runtime/config/test files giữhash;177Markdown/35notebooks linkPASS,327file knowncredentialpattern scan khôngfinding,diffcheckPASS. Lượtlinkcheckđầu chạy trước khitạo chính verification.json nên ghi1missing;tracegiữriêng vàrecheck sauđãđạt. Khôngpytest/kernel/modelretry. HEADd10e350/indextrống;đãđọc lại report/tracking/plan/tuần/index.
