# Báo cáo 2026-12-02

- [194328-259319-gemini-migration-preparation](reports/194328-259319-gemini-migration-preparation.md) — migration candidate, sửa lỗi counting SDK;487tests PASS;Notebook15/count/dry-run PASS;generation0,chờ profile+USDcap.


## Reports

- [163803-146287-metrics-labels-offline](reports/163803-146287-metrics-labels-offline.md) — metrics/strictlabelcode +469tests;readiness0assigned/30unknown;Notebook14 cleanRunAll/visualPASS;khôngmodelcall/khônglabels thực.

- [160510-610925-model-run-guards](reports/160510-610925-model-run-guards.md) — guards/latency/resume +410tests;local smoke1/3 PASS;Notebook13 cleanRunAll/visualPASS;Gemini/pilot chờmodel + USDcap.

- [154927-811294-related-work-review](reports/154927-811294-related-work-review.md) — RESEARCH-01 DONE; ghi nhận human review; MODEL-01 preflight và PILOT-01 dry-run ba tầng cùng 30 train IDs PASS; chưa inference.

- [140324-133637-data-registry-v2-continuation](reports/140324-133637-data-registry-v2-continuation.md) — đối chiếu 171 proposal với V1 (PARTIAL).
- [140932-812148-data-registry-v2-input-schema-check](reports/140932-812148-data-registry-v2-input-schema-check.md) — FAIL trước ghi dữ liệu;đã xác định đúng input contract.
- [141145-532292-data-registry-v2-normalization-retry](reports/141145-532292-data-registry-v2-normalization-retry.md) — tái chuẩn hóa raw/translation và kiểm hash.
- [141520-198596-data-registry-v2-baseline-status-audit](reports/141520-198596-data-registry-v2-baseline-status-audit.md) — 212 status differences trước dedup, nguyên nhân còn kiểm.
- [141722-344166-data-registry-v2-prepare-check](reports/141722-344166-data-registry-v2-prepare-check.md) — full prepare: 7 quarantine delta, 15 ID đổi mỗi chiều, 438 split changes, leakage 0.
- [142322-855556-data-registry-v2-proposal-preview](reports/142322-855556-data-registry-v2-proposal-preview.md) — compose 171 decisions, trace supersession, tìm 101 replacement candidates; V2 chưa export.
- [143024-529297-data-registry-v2-replacement-review-01](reports/143024-529297-data-registry-v2-replacement-review-01.md) — review 20 candidate đầu: 18 review, 1 fix question, 1 quarantine.
- [143352-291290-data-registry-v2-reviewed-preview-01](reports/143352-291290-data-registry-v2-reviewed-preview-01.md) — áp batch20, selection lại; 83 candidate mới cần xử lý, V2 chưa export.
- [143752-896065-data-registry-v2-replacement-review-02](reports/143752-896065-data-registry-v2-replacement-review-02.md) — review batch20 tiếp theo: 19 review, 1 quarantine.
- [143910-068941-data-registry-v2-reviewed-preview-02](reports/143910-068941-data-registry-v2-reviewed-preview-02.md) — selection lại sau batch40; 64 candidate hiện còn xử lý.
- [144923-812447-data-registry-v2-replacement-review-03](reports/144923-812447-data-registry-v2-replacement-review-03.md) — kiểm 20 ứng viên, thêm19 quyết định và tái sử dụng1 trace chính xác.
- [145325-977675-data-registry-v2-reviewed-preview-03](reports/145325-977675-data-registry-v2-reviewed-preview-03.md) — preview sau batch59;45 candidate chưa review, V2 chưa export.
- [145729-371645-data-registry-v2-reviewed-preview-03-reconciled](reports/145729-371645-data-registry-v2-reviewed-preview-03-reconciled.md) — exact trace check loại1 review cũ;44 pending còn lại.
- [150113-777870-data-registry-v2-review-evidence-correction](reports/150113-777870-data-registry-v2-review-evidence-correction.md) — sửa evidence review ghép nhầm, registry hiệu lực1.392;44 pending.
- [150250-057118-data-registry-v2-replacement-review-44](reports/150250-057118-data-registry-v2-replacement-review-44.md) — review44 pending,preview lại,còn3 selected IDs cần review.
- [150506-226498-data-registry-v2](reports/150506-226498-data-registry-v2.md) — localV22995 rows/nativePASS;Notebook12/final QA pending.
- [150654-742814-data-registry-v2-notebook-qa](reports/150654-742814-data-registry-v2-notebook-qa.md) — Notebook12/QA localV2;trạng thái trong report.
- [151129-489084-data-registry-v2-notebook-qa-recovery](reports/151129-489084-data-registry-v2-notebook-qa-recovery.md) — phục hồi Notebook12 qua IPython kernel trong process sạch,kiểm thực chạy.
- [151441-900989-data-registry-v2-handoff](reports/151441-900989-data-registry-v2-handoff.md) — **DONE local V2**2.995rows;Notebook12/native/tests/visual/hash/link;DATA tổngthể PARTIAL.
