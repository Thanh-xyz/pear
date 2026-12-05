# Groq pilot30 — collection DONE, qualification PARTIAL

Run `102130-985988-groq-pilot-continuation26`, ngày 05/12/2026, Asia/Ho_Chi_Minh. **PILOT-01-GROQ thu đủ30/tier; chưa đủ valid coverage để nghiệm thu**. [Plan](../../templates/plans/groq-pilot.md) · [Progress](../../templates/progress.md) · [Tasks](../../templates/next-steps.md) · [Notebook24](../../../notebooks/24_groq_pilot_and_output_budget.ipynb)

## Phạm vi và thực thi

Sau gate micro4×2PASS, đã kiểm lại authenticated Groq Billing Free/$0 và chạy remaining26 ID/tier, disjoint/union30 với micro. Cùng model/prompt/output fingerprint V1, source namespace mới; không append source4, không gọi lại local/GPT/OpenRouter. Hồ sơ Billing đã lưu đã lọc secrets; actual billed cost vẫn unknown/null.

Mỗi tier26 metadata+26 generation=52 HTTP slots, retry0, workers1, timeout45s, deadline1200s. Flash cap1024/tổng26624/reserve0.60USD; Pro cap2048/tổng53248/reserve1.20USD. Production config giữ nguyên; audit dispatch2RPM/tier, Pro tăng từ micro1RPM nên latency phải tách pha. Native26/tier đều COMPLETED/pending0/error0; Flash751.650s, Pro751.429s. COMPLETED ở receipt chỉ nói execution, không phải mọi response có đáp án hoàn chỉnh.

## Pilot V1 tổng4+26 trên cùng30 train IDs

| Tier | Raw rows | Completed | Incomplete→unknown | Review đúng | Review sai |
|---|---:|---:|---:|---:|---:|
| Flash20B |30|23|7|22|1|
| Pro120B |30|27|3|27|0|

Review theo visible final đối chiếu pinned derivations/source gold, assistant context-aware, không human/independent/blind. Không lấy 22/23 hoặc27/27 làm accuracy của toàn30 hoặc dataset: những câu khó bị cắt tạo selection bias. Không xem response incomplete là sai, kể cả parser raw log có candidate/correct=true.

Sai completed duy nhất ở Flash là `vigsm8k-test-889`:5 orchid×5 petals=25,4 daisy×10=40, chênh15; model trả5. Pro trả15 đúng. `math-number_theory-252` ở cả hai tier trả Chủ nhật, đúng với Tuesday+40ngày nhưng gold là Sunday nên automatic ungraded; manual ledger nhận semantic final và giữ raw nguyên.

7 ID chưa đủ triple: VNH2023_49, functional1239, geometry/precalculus76, theta593, VNH2022_39, ViGSMtrain2265, VNH2023_48. Ba ID trong nhóm failure selection chung là VNH2023_49/function1239/theta593 đều incomplete ở cả hai tiers. Full IDs và evidence trong `*-assessments26.jsonl`/notebook; không thay gold để khớp model.

## Shared join / provenance

Sáu physical sources local6+24, flash4+26, pro4+26; mỗi source có SHA256, actual ID list, native record numbering và ledger riêng. Không concat raw hoặc lấy last-write-wins. Hash-bound ledgers áp dụng tường minh; raw view vẫn là default.

| Audit view trên30 train IDs | Assigned | Unknown | Label0 | Label1 | Label2/3 |
|---|---:|---:|---:|---:|---:|
| Raw |20|10|12|8|0/0|
| Assistant reviewed |23|7|14|9|0/0|

Local reviewed16 đúng/14 sai;80/90 pilot outputs có accepted final verdict,10 incomplete vẫn unknown. Đây chỉ readiness audit; không viết `labels.jsonl` production, không train router/đánh giá val/test hoặc chạy2.995. Không suy Pro không cần thiết từ0 label2 trên subset biased.

## Usage và kiểm chứng

| Tier | Input | Visible output | Reasoning | Modeled USD |
|---|---:|---:|---:|---:|
| Flash V1 |6453|2075|13939|0.00686205|
| Pro V1 |6453|5863|13564|0.01592266|

Total output=visible+reasoning, không cộng reasoning hai lần. V1 modeled total0.02278471USD theo public list; bill thật unknown/null dù gói Free đã xác minh. Tách modeled cost khỏi account-effective/billed fee. Native receipt `correct/ungraded` là automatic stats, có thể gồm candidate của incomplete; dùng bảng strict-reviewed ở trên cho readiness.

- Native CLI check-only raw/reviewed đều exit2=INCOMPLETE đúng dự kiến, summary khớp shared pandas join. Không generation trong CLI/notebook.
- Notebook24 external clean .venv kernel:7 code/0 error/7 HTML tables/1 embedded PNG/2.426s; runtime network guard probe PASS, source/ledger/dataset hashes kiểm. Chrome HTML screenshot1700×4100 đã xem, không clipping; `visual-qa.json` PASS.
- Tái dùng full775 tests PASS/6.33s của code cùng đợt local-review; không thay production code sau test. Notebook23 và24 lưu output đã kiểm. Không rerun model/tests chỉ để đổi prose.
- Artifacts: [pilot-summary](../../../data/processed/audits/2026-12-05/102130-985988-groq-pilot-continuation26/pilot-summary.json), [source manifest](../../../data/processed/audits/2026-12-05/102130-985988-groq-pilot-continuation26/pilot-response-sources.json), [raw readiness](../../../data/processed/audits/2026-12-05/102130-985988-groq-pilot-continuation26/raw-pilot-readiness.json), [reviewed readiness](../../../data/processed/audits/2026-12-05/102130-985988-groq-pilot-continuation26/reviewed-pilot-readiness.json), [notebook execution](../../../data/processed/audits/2026-12-05/102130-985988-groq-pilot-continuation26/notebook-execution.json).

## Kết luận phạm vi

Groq20B/120B chạy được nhưng V1 output caps1024/2048 chưa đạt valid coverage. Đã làm [calibrationV2](103246-096191-groq-output-budget-calibration.md) riêng3×2; không merge fingerprint khác để lấp7 unknown. Chưa promote production hoặc full2995. Dataset/gold/raw local/source4/ledger cũ giữ hash; Git dirty đã có từ trước, không stage/commit/push/merge. Kiểm cuối hash/link/secret/diff ở `verification.json` của local-review.

## Kiểm cuối bàn giao

Đã đối chiếu read-only1.909 baseline files:1.907 nguyên hash,2 thay đổi code có chủ đích (`src/labeling.py`, `scripts/make_labels.py`); không có missing/unexpected drift. Các file mới không thuộc sốbaseline này. Dataset/gold/raw/ledger/config cũ nguyên hash; nguồncloud mới đãpin.1.351 liên kếtlocal/0broken;442files quét5credentialvalues/0leak;`.env`ignored/0600;`git diff --check`vàwhitespacefilemớiPASS. Không insecret. Reuse775tests vì code không đổi sau test;chỉlocal,khôngstage/commit/push/merge. Chi tiết trong [verification](../../../data/processed/audits/2026-12-05/101031-246292-local-review-multisource-completion/verification.json).
