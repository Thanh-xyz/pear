# Báo cáo ADMISSION-FIX — launcher và quota validator offline

- Task: `FULL-RESPONSE-NEXT/ADMISSION-FIX`, tuần02; run `194342-295174-next-admission-fix`, ngày06/12/2026, Asia/Ho_Chi_Minh.
- **Kết quả: PARTIAL — implementation, QA và notebook offline DONE; admission thật vẫn BLOCKED_BEFORE_DISPATCH.**
- [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Plan](../../templates/plans/next-admission-fix.md) · [Notebook33](../../../notebooks/33_next_admission_fix.ipynb).

## Thay đổi đã thực hiện

Tạo launcher dùng packet làm nguồn caps và paths; bind packet SHA, frozen proof và bốn exclusive claims. Một auxiliary client/journal dùng clock gốc xuyên preflight và diagnostics; watchdog lấy mẫu trước local và stopgate kiểm trước mỗi request/tier. Khi timeout hoặc lỗi sau Popen, worker phải terminate→kill→reap trước khi đóng watchdog. Worker chỉ ghi runtime/response artifacts; coordinator giữ tracking. Sau worker exit0 còn phải kiểm receipt/raw/journal; response thiếu, lỗi, usage unknown hoặc vượt proof bound sẽ dừng trước lượt tiếp theo.

Quota validator bind dataset/profile/model/config/scope/message hashes; kiểm full-request input cộng output, RPM/RPD/TPM/TPD, remaining/reset/freshness, pool assignment và concurrent reservations/exclusivity. Unknown/null bị chặn; không dùng TPM header làm TPD, byte count làm native token count, hoặc synthetic proof làm evidence của tài khoản thật. Validator kiểm schema, hash và số học; tính đúng của nội dung provider assertion vẫn cần review riêng. Guard là cơ chế per-process, không phải sandbox hay quota service cho toàn tài khoản.

Hai writer và một reviewer đã làm thật trong runtime, không spawn tầng con. QA đóng **5 finding của launcher cũ và 5 integration gap**: cleanup khi launch-journal lỗi, minute reserve3→4, lease giới hạn bởi reset/exclusivity ngắn nhất, actual usage so với proof bound, worker tái dựng admission summary ở thời điểm kiểm gốc. Không còn finding code mở.

## Kiểm chứng đã chạy

- QA độc lập: **138 targeted tests PASS / 0,97s** (70launcher +68quota); synthetic callback dùng validator thật→worker session PASS, summary bị sửa bị chặn. Audit rebuild khớp100% JSON, không khác key.
- Fullsuite đầu: **1077PASS /1FAIL /7,79s**. Lỗi duy nhất là Notebook33 đã link tới report này trước khi file được tạo. Đã tạo report và chạy lại đúng navigation test: **1PASS /0,13s**. Sau cập nhật tracking/index, documentation suite **17PASS /0,15s**. Code không đổi; không chạy lại fullsuite chỉ vì prose. Trace gốc được giữ, không tuyên bố có một lượt fullsuite green.
- Ba native dry-run exit0, CLI mặc định verify-only PASS. Probe bằng real missing-evidence proof bị chặn **trước client và claims**; runtime/response roots và bốn claims vẫn vắng.
- Notebook33 clean Run All **6code cells /0errors /12HTMLtables /1,651s**, shared CLI parity PASS; kernel đã shutdown. Đã xem4Chrome renders, đủ32ID, không clipping/overlap. MemAvailable trước/sau20100,6/20036,1MiB chỉ là hai quan sát, không continuous monitoring.
- Kiểm hash: **2729protected files**, **82file code/config/test có sẵn** giữ nguyên; **88tested files** và6QA pins không đổi. Local links179Markdown/36notebooks PASS; known-credential-pattern scan303files không finding trong phạm vi đã scan, không đọc.env/auth. Tracked và new-file diff checks PASS.

## Scope và giới hạn

Packet-v4 SHA `b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494` giữ nguyên: **32train IDs /31whole groups /8mỗi nguồn**, seed42; prior ID overlap0,70pin rows/61paths hợp lệ. Prompt content có16177UTF8bytes là số mô tả, exact native input tokens vẫnunknown. Không tạo packet28 hoặc tự fallback/reset namespace.

NEXT32 vẫn thiếu bằng chứng **native input/framing count hoặc bound đã review, current remaining quota/reset, quota pool/concurrent usage/exclusivity, fresh Free plan và local model digest**. Missing-evidence proof giữ unknown/null và không cấp admission. Caps96generation/160native+4aux=164HTTP/output327680/ceiling2,28USD là reservation, không phải measured usage; bill/quota hiệnunknown/null. Giữ train40 **204/cap203HTTP FAIL1**.

**Project HTTP0 /generation0 /new responses0 /claims0** trong đợt này; coverage vẫn70train, còn1938train/493val/494test. Chưa production labels, heldout metrics hoặc router training; không dùng val/test để chỉnh caps. Task tiếp là `FULL-RESPONSE-NEXT/ADMISSION-FIX/QUOTA-PROOF` ở task board chung; không lặp preparation hoặc collection đã đóng.

## Files và Git

File mới: `src/next_run_launcher.py`, `src/quota_admission.py`, `scripts/launch_next_response_packet.py`, `scripts/audit_next_admission.py`, `tests/test_next_run_launcher.py`, `tests/test_quota_admission.py`, Notebook33, plan và report này. Coordinator cập nhật progress/next-steps/dashboard/week02 và indexes ngay sau từng kết quả, kể cả FAIL và QA fixes. Bảo toàn edits có sẵn, raw/gold/ledgers/receipts cũ.

Git `main`, HEAD`d10e350356e14aff1a2ca17f6ead38f44d253814`, indextrống; chỉlocal, không stage/commit/push/merge.

## Bằng chứng

[Audit](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/admission-fix-audit.json) · [Missing evidence proof](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/missing-evidence-proof.json) · [QA độc lập](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/agent-qa-final.json) · [Original fullsuite](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/tests-full.json) · [Navigation recovery](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/navigation-recheck.json) · [Documentation final](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/documentation-final.json) · [Notebook execution](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/visual-qa.json) · [Blocked launch probe](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/blocked-launch-probe.json) · [Verification](../../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/verification.json).
