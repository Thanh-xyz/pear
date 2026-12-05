# Groq microbatch4 × 2 — gate PASS

Run `101512-130207-groq-pilot-microbatch`, ngày 05/12/2026, Asia/Ho_Chi_Minh. **DONE trong phạm vi microbatch**, không phải nghiệm thu toàn pilot. [Plan](../../templates/plans/groq-pilot.md) · [Progress](../../templates/progress.md) · [Tasks](../../templates/next-steps.md) · [Notebook24](../../../notebooks/24_groq_pilot_and_output_budget.ipynb)

## Đã thực chạy

Bốn ID đầu của cùng train30/seed42, một câu mỗi nguồn × `openai/gpt-oss-20b`/`openai/gpt-oss-120b`, Groq Free. Không chạy lại local; GPT key giữ nguyên, vendor403 không được dùng. Mỗi tier4 metadata+4 generation=8 HTTP slots, retry0, timeout45s; Flash cap1024/tổng4096/deadline240s/reserve0.10USD, Pro2048/tổng8192/deadline360s/reserve0.20USD. Reserve và modeled usage theo public list, không phải hóa đơn tài khoản Free.

## Kết quả và gate

- 8/8 completed,0 error, native receipts COMPLETED/pending0. Đối chiếu visible final theo ID/hash:8 đúng,0 sai,0 unknown. Assistant context-aware self-review, không human/independent/blind; không chứng nhận mọi lập luận.
- Native thời gian Flash91.060s (2RPM), Pro181.296s (1RPM). Modeled cost0.00065530/0.00166509USD; bill thực tế unknown/null. Không suy deployment latency từ lượt có limiter.
- Raw2 files được pin SHA trước continuation; review ledgers riêng4/tier. Multisource audit với local30 có4 complete triples, label0=2/label1=2/unknown26; không viết labels production.
- Monitor ban đầu chỉ ghi7 checkpoint trước khi process đóng; đã đọc actual8 records và native receipts để đối soát, không gọi lại model. Xem `gate.json`, `reviews8-bound.jsonl`, `flash-reviews4.jsonl`, `pro-reviews4.jsonl`, `micro-response-sources.json` trong [artifact](../../../data/processed/audits/2026-12-05/101512-130207-groq-pilot-microbatch).

Gate PASS cho phép continuation26 trong physical sources mới. Source4 không được append để giữ ledger/hash. Continuation giữ generation fingerprint; thay Pro dispatch RPM được báo theo pha trong [report26](102130-985988-groq-pilot-continuation26.md). Git chỉ local, không stage/commit/push/merge. Kiểm hash/link/secret/diff cuối ở `verification.json` của run local-review.

## Kiểm cuối bàn giao

Đã đối chiếu read-only1.909 baseline files:1.907 nguyên hash,2 thay đổi code có chủ đích (`src/labeling.py`, `scripts/make_labels.py`); không có missing/unexpected drift. Các file mới không thuộc sốbaseline này. Dataset/gold/raw/ledger/config cũ nguyên hash; nguồncloud mới đãpin.1.351 liên kếtlocal/0broken;442files quét5credentialvalues/0leak;`.env`ignored/0600;`git diff --check`vàwhitespacefilemớiPASS. Không insecret. Reuse775tests vì code không đổi sau test;chỉlocal,khôngstage/commit/push/merge. Chi tiết trong [verification](../../../data/processed/audits/2026-12-05/101031-246292-local-review-multisource-completion/verification.json).
