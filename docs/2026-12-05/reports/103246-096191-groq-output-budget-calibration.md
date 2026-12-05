# Output-budget calibration — DONE scope3 × 2

Run `103246-096191-groq-output-budget-calibration`, ngày 05/12/2026, Asia/Ho_Chi_Minh. Calibration hoàn tất; **chưa nghiệm thu pilot30 với V2**. [Plan](../../templates/plans/groq-pilot.md) · [Progress](../../templates/progress.md) · [Tasks](../../templates/next-steps.md) · [Notebook24](../../../notebooks/24_groq_pilot_and_output_budget.ipynb)

## Admission và hợp đồng riêng

Chọn đúng3 ID incomplete ở cả hai tiers V1: VNH2023_49, functional1239, precalculus593. Chờ native continuation đóng rồi≥65s cooldown trước HTTP. Không lặp đáp án completed của V1 trong calibration. Profile audit output3072/6144,1RPM; fingerprints mới, không sửa production config hoặc merge vào V1.

Mỗi tier3metadata+3generation=6HTTP slots, retry0, timeout60s; Flash tổng9216output/deadline240s/reserve0.09USD, Pro18432/deadline300s/reserve0.16USD. Native3/tier COMPLETED/pending0/error0; Flash123.070s, Pro124.665s. Không nâng cap thêm hoặc chạy ngoài6 generation.

## Kết quả self-review theo final

| ID rút gọn | Flash final/verdict | Pro final/verdict | Đáp án đã pin |
|---|---|---|---|
|VNH2023_49|C / sai|A / sai|B, min MB=sqrt13|
|functional1239|364 / đúng|364 / đúng|364|
|precalculus593|interval / đúng|theta∈interval / đúng, parser gap|open(pi/12,5pi/12)|

6/6 complete, mỗi tầng2 đúng/1 sai/0unknown. Review assistant context-aware, không human/independent/blind; chỉ final, không chứng nhận đầy đủ các lập luận. Một Pro automatic ungraded do wrapper/theta membership được nhận đúng trong ledger tường minh, không sửa raw/parser/gold.

VNH2023_49: area15 cho x²+y²=9; nonobtuse buộc0≤z≤10 vàz²−10z+9≥0, nên z∈[0,1]∪[9,10]. Horizontal gap2/nearest height9 cho MB²13, thuộc(3,4)→B. Flash bỏ điều kiện nonobtuse tạiM và đặt2 vào khoảng mở(2,3); Pro đảo dấu ràng buộc tạiA do dùng vector OA thay AO. Tăng token giúp trả lời trọn vẹn, không bảo đảm đúng. Gold3/3 khớp derivation đãpin từ03/12, gold change0.

Ledger `flash/pro-reviews3.jsonl`, `flash/pro-manual3.jsonl`, visible observations6 và frozen hashes ở [artifact](../../../data/processed/audits/2026-12-05/103246-096191-groq-output-budget-calibration); [summary](../../../data/processed/audits/2026-12-05/103246-096191-groq-output-budget-calibration/calibration-summary.json). V1 giữ nguyên7 unknown rows, không dùng kết quả V2 để báo V1 READY.

## Usage và quyết định

Flash input735/visible813/reasoning5939, modeled0.00255567USD; Pro input735/visible976/reasoning3829, modeled0.00365410USD. Calibration modeled total0.00620977USD; cộng V1 là0.02899448USD/66 generation/132HTTP slots/retry0. Đây là public-list estimate, **billed fee unknown/null**, không phải số dư hoặc bill mới. Chỉ gói Groq Free đã được kiểm trước launch; free quota hữu hạn, không cam kết khỏi đợi.

Giữ Groq20B/120B làm candidate; output3072/6144 có evidence3case, chưa chứng minh đủ30/tier. Không lựa chọn prompt/model bằng val/test thật hoặc bắt đầu training. Không đổi key GPT đã được user xác nhận; provider403 vẫn không dùng được từ script, không tìm cách vượt policy. OpenRouter opt-in riêng, không tự fallback trong benchmark.

## Chuẩn bị tiếp27 — DONE offline, execution chưa chạy

[Qualification packet](../../../data/processed/audits/2026-12-05/103246-096191-groq-output-budget-calibration/qualification-preparation/admission-plan.json) pin3existing+27remaining/tier, overlap0/union30; cùng generation fingerprint V2. Scope30/27, contractV2, command/cap/reserve lưu riêng; response root mới chưa tạo, API0 trong preparation. Mỗi tier27 generation/54HTTP/retry0/deadline1800s; tổng output82944/165888; modeled reserve0.66/1.35USD. **Chạy các tiers tuần tự ở1RPM** và kiểm metadata/quota trước launch: worst-case combined output9216/phút vượt8000TPM quan sát. Không bắt đầu cả2tiers song song chỉ dựa trênRPM.

Harness dry-run đầu FAIL do parse cả banner+JSON, sau khi Flash CLI đã exit0; stdout lần đó chưa được lưu. Đã ghi failure artifact, không lặp Flash CLI; đọc lại exact27 bằng shared native loader. Pro CLI exit0, full stdout/JSON được lưu đúng. Preparation được đối chiếu scope/hash/fingerprint và source root không tồn tại; không có generation/response bị mất hoặc fake PASS. `initial-harness-failure.json` và `*-dry-run-execution.json` giữ giới hạn bằng chứng.

Shared strict join cũng đã validate6V2reviewrecords trong2ledgers trên diagnostic3IDs với local nguồn cũ cùngfingerprint:3assigned/0unknown,labels0:1/1:2. Chỉ làdiagnostic3,khôngfull30qualification;khôngdùngcloudV1. Evidence`calibration-ledger-validation.json`.

## Kiểm chứng và Git

Notebook24 clean7code/0error/7tables/1PNG, network probe/visual PASS; shared CLI V1 exit2 đúng. Reuse775testsPASS vì production code không đổi sau test; không chạy lại chỉ vì artifacts/docs. Kiểm cuối hash/link/secret/diff được lưu trong `verification.json` của local-review. Chỉ local, không stage/commit/push/merge. Phần tiếp theo ở [task board](../../templates/next-steps.md); không coi preparation hoặc calibration là full30/2995 DONE.

## Kiểm cuối bàn giao

Đã đối chiếu read-only1.909 baseline files:1.907 nguyên hash,2 thay đổi code có chủ đích (`src/labeling.py`, `scripts/make_labels.py`); không có missing/unexpected drift. Các file mới không thuộc sốbaseline này. Dataset/gold/raw/ledger/config cũ nguyên hash; nguồncloud mới đãpin.1.351 liên kếtlocal/0broken;442files quét5credentialvalues/0leak;`.env`ignored/0600;`git diff --check`vàwhitespacefilemớiPASS. Không insecret. Reuse775tests vì code không đổi sau test;chỉlocal,khôngstage/commit/push/merge. Chi tiết trong [verification](../../../data/processed/audits/2026-12-05/101031-246292-local-review-multisource-completion/verification.json).
