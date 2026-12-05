# Groq V2 — pilot30 đủ valid coverage, cấu hình đã cập nhật

Run `110654-731957-groq-v2-qualification27`, 2026-12-05, Asia/Ho_Chi_Minh. **PILOT-01-GROQ-V2-RUN DONE trong phạm vi train30**; full dataset2.995 và benchmark val/test chưa chạy. [Plan](../../templates/plans/groq-pilot.md) · [Progress](../../templates/progress.md) · [Tasks](../../templates/next-steps.md) · [Notebook25](../../../notebooks/25_groq_v2_qualification.ipynb).

## Thực thi và giới hạn

Đã đọc workflow/templates/tuần02/report cuối, bảo toàn workspace dirty. Reuse đúng3 completed V2/tier từ calibration; chạy remaining27/tier ở namespace đã pin, không lặp local/V1 hoặc3 V2 cũ. Khớp model/prompt/output fingerprint, ID/question/dataset hash; source3 và27 giữ riêng.

Authenticated Groq Billing được kiểm lại: Free/$0/Current Plan. Browser MCP2 không kết nối; route Agent360 đọc được Billing và đã đóng tab, không sửa tài khoản. Metadata preflight1GET200:20B/120B active,context131072. Native headers tiếp tục trả limit-requests1000/limit-tokens8000; remaining là snapshot, không là số dư tiền hoặc bảo đảm quota tương lai. Hóa đơn thực tế unknown/null.

Hai tầng chạy tuần tự1RPM, nghỉ65s giữa tầng. Mỗi tier27generation+27metadata=54HTTP slots, retry0,workers1,timeout60s,deadline1800s. Flash cap3072/tổng82944/reserve0.66USD; Pro6144/tổng165888/reserve1.35USD. Tổng54generation/108nativeHTTP+1metadata preflight; không mở rộng hoặc reset budget. Runtime observer chỉ lưu status/path và whitelist rate-limit headers, không lưu credential/payload. Native receipts hoàn tất,pending0,error0; latency gồm chờ limiter, không đại diện tốc độ phục vụ thực tế.

## Kết quả trên cùng30 câu train

Review assistant context-aware theo final answer so với derivations đã pin; không human/independent/blind và không chứng nhận mọi lập luận.

| Tier | Đúng | Sai | Unknown | Completed |
|---|---:|---:|---:|---:|
|Local Qwen2.5:3B, reuse|16|14|0|30|
|Groq GPT-OSS20B V2|28|2|0|30|
|Groq GPT-OSS120B V2|28|2|0|30|

V2 không còn response bị cắt trong scope này. Hai lỗi đáng chú ý: cảhai cloud trả5 thay15 ở `vigsm8k-test-889` (cần tính4×10−5×5), và calibration VNH2023_49 đều chọn sai thayB/minMB=sqrt13. Không suy Pro luôn đúng; không dùng30 câu train để kết luận tương đương model hoặc chất lượng toàn dataset. Cảhai câu này local final đúng; không sửa gold để khớp cloud.

Cloud V2 có 7 finding records/4 unique question IDs: {'incorrect_final': 4, 'automatic_grading_gap': 3}. Đây là lỗi final hoặc grading gaps trên response, không phải kết luận gold sai. Chủ nhật/Sunday ở hai tier và theta-membership Pro calibration được semantic review tường minh; raw pred/correct không đổi. Gold changes0.

## Shared join và quyết định cấu hình

Sáu physical sources:local6+24,flash3+27,pro3+27; SHA/ID sets/record numbering/ledger riêng, không concat hoặc last-write-wins. Shared CLI check-only khớp pandas. Raw audit24assigned/6unknown → reviewed30assigned/0unknown, labels{'0': 16, '1': 14}. Chỉ audit train30, không xuất production labels2995 hoặc train router. Không có class2/3 trong pilot không có nghĩa là các lớp đó không tồn tại trong dữ liệu lớn.

Qua gate valid30/tier, đã áp dụng default output caps3072/6144 và dispatch1RPM trong `configs/models.yaml`; giữ model IDs,keys,endpoints,tier definitions,local/reference/translator và price basis. Fingerprint default khớp contractV2. Đã snapshot config trước/sau và chạy lại regression suite vì config đổi: **775 passed in 7.93s**. Giá public-list chỉ dùng reserve/modeled usage, không tự đặt billFree=0.

Modeled cost V2 cả30/tier (gồm calibration3):0.02270937USD; billed fee unknown/null. Chi phí/time/hardware chưa đo không thành0. Details trong [summary](../../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/pilot-v2-summary.json), [manifest](../../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/pilot-v2-response-sources.json), [promotion](../../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/promotion-decision.json), [findings](../../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/cloud-v2-findings-summary.json).

## Kiểm chứng và giới hạn bàn giao

Notebook25 clean external .venv kernel:7code/0errors/7HTMLtables/1PNG/2.546s; seed42/source+dataset hashes, runtime network probe PASS. HTML screenshot đã xem, visualPASS. Không API trong notebook/CLI readiness; các lượt gọi model của đợt thực thi dùng native runner có cap.

Hash/link/secret/diff và read-back cuối được lưu trong `verification.json` của run này. V1/calibration/local raw/ledgers/dataset giữ nguyên. Chỉ local, không stage/commit/push/merge. Fullrun2.995/heldout baseline và training là nhiệm vụ tiếp theo trong templates, chưa DONE từ pilot hoặc tests.

## Kiểm cuối đã thực hiện

Read-only baseline2165files có2 thayđổi cóchủđích: `configs/models.yaml` và `session.json` lifecycle của chính run. Trong2164protectedinputs,2163giữhash/chỉdefaultconfigđổi;session admissionfields khớp bản gốc. Dataset/source/raw/ledger/Notebook23–24 nguyênhash;new27files/receipts/calibration3 được pin.1387locallinks/0broken;398files quét5credentialvalues/0leak;`.env`ignored/0600;`git diff --check`PASS.

Baseline harness ban đầu tính cả run-owned session nên assertion FAIL; đã đối chiếu riêng lifecycle, không bỏ qua input drift. Link check tìm4linkNotebook25 mới thiếu tên thưmục, đã sửa và kiểm lại4target; snapshots FAIL giữ để audit. QA đầu thấy pandas rút gọn cột dictquota, đã tách thành cột số và RunAll/render lại notebook; không rerun nativeCLI/model/tests vì sửa trình bày. Chi tiết `verification-initial-scope-failure.json`, `verification-initial-broken-links.json`, `notebook-qa-recovery.json`; kết quả cuối ở `verification.json`.
