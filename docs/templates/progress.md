# Tiến độ project

Cập nhật theo bằng chứng; coordinator cập nhật ngay mỗi kết quả mới, gồm PARTIAL/FAIL/BLOCKED. [Task tiếp theo](next-steps.md) · [Kế hoạch tổng thể](project.md).

## Checkpoint tài liệu hiện hành — DOCS-04

## GIT-03 — PR và merge đang tiến hành

Theo yêu cầu người dùng: tạo PR/merge bằng Thanh-xyz rồi tiếp tục `FULL-RESPONSE-BUDGET/PREP`. Branch hiện bắt đầu từ `main` ngang `origin/main`; workspace có các thay đổi local đang chờ. Đã chọn account Thanh-xyz; full suite lượt1 774/775 do report chưa tồn tại; lượt2 773/775 vì dashboard thiếu link mới và docs index còn literal `{run}`. Hai trace được giữ: [lượt1](../../data/processed/audits/2026-12-05/143913-952435-git-pr-merge/tests-first.json), [lượt2](../../data/processed/audits/2026-12-05/143913-952435-git-pr-merge/tests-second.json). Đã sửa các link; full suite hiện tại 775 PASS/6.61s. Đang chuẩn bị branch/PR dưới Thanh-xyz; chưa push/merge. [Run](../../data/processed/audits/2026-12-05/143913-952435-git-pr-merge/session.json) · [Report](../2026-12-05/reports/143913-952435-git-pr-merge.md).

**DONE**, run `140942-802874-templates-cleanup`: ngoài cùng còn4 file;27 tài liệu gom vào `plans/` (21), `forms/` (5), `checklists/` (1). Ba dashboard cũ được lưu trong [history](history/README.md); links trong reports/notebooks được rebased. Hash audit 2.485 inputs: 2.485 khớp sau move, 0 mất, 92 thay đổi chỉ trong docs/notebooks/instructions/layout test và 0 ngoài nhóm tài liệu. [Report](../2026-12-05/reports/140942-802874-templates-cleanup.md) · [Verification](../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/verification.json) · [Hash comparison](../../data/processed/audits/2026-12-05/140942-802874-templates-cleanup/hash-comparison.json).

Kiểm cuối: 17 documentation layout tests PASS/0.14s;160 Markdown +28 notebooks,0 broken links; `git diff --check` PASS. Hai lượt đầu có lỗi đã lưu trong report/audit; check cuối PASS. Tuần 01/02 được đối soát nhưng không thay nghiệm thu dữ liệu/model. Task kế tiếp `FULL-RESPONSE-BUDGET/PREP` còn TODO, chưa pin batch hoặc gọi API.

## Model và pilot mới nhất đã xác minh

**PILOT-01-GROQ-V2-RUN DONE — chỉ trong phạm vi 30 train IDs**, run `110654-731957-groq-v2-qualification27`. Có 54 generations mới, reuse 6 cloud responses V2 và local30 trước đó; effective 90/90 outputs hợp lệ, không unknown.

| Tier | Đúng | Sai | Unknown | Tổng |
|---|---:|---:|---:|---:|
| Qwen2.5:3B local | 16 | 14 | 0 | 30 |
| Groq GPT-OSS20B (`flash`) | 28 | 2 | 0 | 30 |
| Groq GPT-OSS120B (`pro`) | 28 | 2 | 0 | 30 |

Shared reviewed audit: **30 assigned / 0 unknown**, nhãn **0:16 / 1:14**, chưa có class 2/3 trong pilot. Review là assistant context-aware final-only, không human/independent/blind. Không suy chất lượng toàn dataset hoặc train router từ mẫu này. Cloud có 7 finding records / 4 question IDs; không sửa gold.

Default đã áp dụng output caps **3072/6144**, dispatch **1 RPM**, giữ model/key/tier definitions. Public-list modeled cost V2 cả 30/tier **0.02270937 USD**; billed fee và hardware cost **unknown/null**. Quota 1.000 RPD / 8.000 TPM là quan sát ở run cũ, cần kiểm lại trước launch.

[Report V2](../2026-12-05/reports/110654-731957-groq-v2-qualification27.md) · [Notebook25](../../notebooks/25_groq_v2_qualification.ipynb) · [Manifest sáu physical sources](../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/pilot-v2-response-sources.json) · [Verification V2](../../data/processed/audits/2026-12-05/110654-731957-groq-v2-qualification27/verification.json).

Đợt V2 đã chạy **775 tests PASS**, Notebook25 clean Run All 7 code / 0 lỗi, visual QA PASS. Đây là bằng chứng đợt trước; đợt DOCS-04 chỉ kiểm tài liệu và tính nguyên vẹn, không chạy lại inference/benchmark.

## Dữ liệu hiện hành

- Release `150506-226498-data-registry-v2`: **2.995 câu / 2.932 nhóm**, train/val/test **2.008 / 493 / 494**; MATH 900, ViGSM8K 1.000, ViMathQA 900, VNHSGE 195 (target=null).
- Dataset SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA256 `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.
- 171 dispositions đã compose: 89 fix / 49 quarantine / 33 review; 106 replacement decisions mới đã áp, 101 selected IDs mới có hash-bound review/correction, replacement pending 0. Các scope này có thể giao nhau, không cộng thành coverage.
- Human review theo xác nhận người dùng; chưa có artifact scope/ID/hash/disposition để thống kê coverage. Không yêu cầu review lại toàn bộ vì thiếu hồ sơ. Coverage VN 2.096/2.096 là scope V1 đã đóng, không tự kế thừa cho V2.
- DATA-02/03 và DATA-COMPLETION còn PARTIAL: danh sách 8 targeted MATH IDs chưa có; `math-intermediate_algebra-1026`, `math-precalculus-627` và quarantine/caveat chỉ mở lại khi có evidence mới.

[Release summary](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/release-summary.json) · [Native verify](../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/native-verification.json) · [Notebook12](../../notebooks/12_data_registry_v2_release.ipynb).

## Trạng thái tám tuần

| Tuần | Trạng thái | Phần còn thiếu |
|---|---|---|
| [01](weeks/week01.md) | PARTIAL — DATA V2/setup/pilot30 đạt | Hồ sơ review và DATA follow-up còn mở |
| [02](weeks/week02.md) | PARTIAL — pilot V2 train30 DONE | Batch mở rộng, full responses/labels, routing EDA, baseline val/test |
| [03](weeks/week03.md) | TODO — metrics/simulation prep đã có | Router cổ điển và đánh giá trên dữ liệu thật |
| [04](weeks/week04.md) | TODO | Router nâng cao |
| [05](weeks/week05.md) | TODO | Prompt chaining, cache |
| [06](weeks/week06.md) | TODO | Proxy, demo, benchmark |
| [07](weeks/week07.md) | TODO | Phân tích lỗi, ablation, báo cáo |
| [08](weeks/week08.md) | TODO | Buffer, hoàn thiện |

EDA cấu trúc và code metrics/labels/baseline đã kiểm offline; chưa phải routing EDA hoặc model benchmark thật. Còn **2.965 IDs** ngoài pilot: **1.978 train + 493 val + 494 test** chưa có coverage ba tầng theo contract V2. Val/test đóng băng, không dùng để chỉnh prompt/model/caps.

## Lịch sử và giới hạn

[Toàn bộ progress trước khi dọn](history/progress-before-layout-2026-12-05.md) · [Task board cũ](history/next-steps-before-layout-2026-12-05.md) · [Dashboard cũ](history/readme-before-layout-2026-12-05.md). Giữ raw/ledger/dataset cũ; missing/error là unknown, không phải model sai hoặc nhãn 3. Chỉ local; chưa commit/push/merge cho đợt này.
