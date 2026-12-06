# FULL-RESPONSE-RUN/NEXT32 — admission và collection có giới hạn

- Tuần02/coordinator, run `151710-062944-next32-live-admission`; trạng thái BLOCKED_BEFORE_DISPATCH; checkpoint admission đã thực thi.
- Input: packet-v4 SHA b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494;32trainIDs/31groups/8source/seed42, grader strict-output-v3; coverage70train.
- Ownership: coordinator giữ report/tracking/admission/launcher; grader_qa rà code read-only; math_gap_review rà evidence/quota read-only. Không tầng con, không sửa raw/gold/ledger/oldpacket.
- Thứ tự: kiểm metadata/browser Free/project limits/usage và quota input+output; validate pins/receipts; nếu đủ mới tạo exclusive admission/claims/guardjournal, local→flash→pro tuần tự, RAM>=3072MiB; stop theo quota/error/deadline/cap, không reset/resume consumedpacket.
- Caps:96generations/160nativeHTTP+4auxiliaryHTTP=164; output327680; modeled ceiling2,28USD, billedunknown. Chỉ metadata không có câu hỏi cho preflight; journal trước dispatch, một instance; không CLI Ollama.
- Tiêu chí: chỉ collection đã có responses/receipts mới tính completed; thiếu quota proof giữ BLOCKED/PARTIAL, không coi response thiếu là sai/label3. Notebook/admission evidence offline và hash/link/readback trước bàn giao.
- Đã snapshot2.700files; không gọi lại tests/kernel cũ vì prose.

## Admission checkpoint

Admission audit đã ghi32promptcontent vàquota arithmetic,70pinsPASS; Free/limits/pricing/docs cósnapshot. Quota remaining/exacttokens/framingunknown, khôngadmit32. Oldlauncher5finding; đềxuất28/27groups/7sourceconditional chưa thaypacket. Tại checkpoint đầu, Notebook32 chưa thực thi; kết quả cuối ở phần bàn giao dưới. khôngprojectHTTP/generation/claim.

## Bàn giao

Notebook32 clean6code/0errors/7tables/1,403s, visual7tablesPASS; independent auditrebuild100%match. Admission BLOCKED; proposal28conditional/chưapacket. [Report](../../2026-12-06/reports/151710-062944-next32-live-admission.md). Việc tiếp ởtaskboardchung; khôngprojectHTTP/generation/claim, runtimecodekhôngđổi.
