# Kế hoạch: sửa admission và launcher packet kế tiếp

- Task ID: `FULL-RESPONSE-NEXT/ADMISSION-FIX`, tuần02; coordinator giữ tracking/tích hợp, hai model_engineer ghi module riêng, qa_reviewer chỉ đọc; không tầng con.
- Ngày: 2026-12-06, Asia/Ho_Chi_Minh; run `194342-295174-next-admission-fix`; trạng thái DONE_OFFLINE theo phạm vi implementation/QA đã hoàn tất; live proof theo PROVIDER-ATTESTATION riêng.
- Tiếp nối [NEXT32 admission](../../2026-12-06/reports/151710-062944-next32-live-admission.md): BLOCKED trước dispatch, 5 launcher findings, quota remaining/input/framing chưa chứng minh.
- Input packet-v4 SHA `b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494`:32trainIDs/31groups/8mỗi nguồn. Giữ packet32 và receipts/raw/gold cũ, không tự reset budget hoặc tạo28 khi chưa đủ proof.
- Phạm vi: sửa launcher bind packet/caps/4claims, clocks và sharedauxiliaryjournal, cleanup timeout, watchdog/stopgates, artifact-only workers; validator quota fail-closed, tests mock, notebook audit và report. Không project metadata/generation/API/liveclaim.

| Thứ tự | Công việc | Tiêu chí | Trạng thái |
|---|---|---|---|
|1|Đọc handoff, pin đầu vào và mở task|Có snapshot/hash và ownership|DONE|
|2|Quota validator và launcher packet-driven|5legacy+5QA gapsđóng; thiếurealproof vẫnBLOCKED|DONE offline|
|3|Independent QA, targeted/fulltests tuần tự|138targetedPASS;full1077PASS+1linkFAIL,navrecheck1PASS|DONE offline|
|4|Notebook clean Run All, kiểm output/visual|6code/0errors/12tables/1,651s;visual4rendersPASS|DONE|
|5|Report/index/templates/link/hash/diff/readback|Report/index/templates đồngbộ; finalchecks ghi verification|DONE — kết quả cuối trongverification|

## Điều kiện live

Code/test PASS không phải live admission. Chỉ xét dispatch ở task tiếp khi quota input+output/remaining/reset/concurrentusage, authenticated metadata/model/Free và liveRAM/deadline được chứng minh; thiếu thì BLOCKED. Val/test không dùng để chỉnh packet hoặc caps. Giá/bill chưa đo giữunknown/null. Giữ train40 204/cap203HTTP FAIL1.

## Bằng chứng

Run context và snapshots ở `data/processed/audits/2026-12-06/194342-295174-next-admission-fix/`; report sẽ tạo bằng `src.reporting.new_report_run`. Mỗi kết quả mới cập nhật progress/next-steps/week02 ngay.

## Bàn giao thực tế

[Report](../../2026-12-06/reports/194342-295174-next-admission-fix.md) · [Notebook33](../../../notebooks/33_next_admission_fix.ipynb). KhôngprojectAPI/generation/claim, coverage70. Realquotaproof cònBLOCKED; tasktiếp ởnext-steps chung. KiểmfullsuitebanđầuFAIL1vìlinkreporttrướctạo, navrecheckPASS; trace giữriêng.
