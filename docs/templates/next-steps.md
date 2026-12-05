# Nhiệm vụ hiện hành

Cập nhật ngay mỗi kết quả mới, gồm PARTIAL/FAIL/BLOCKED; chỉ coordinator ghi tracking chung. [Tiến độ](progress.md) · [Lộ trình](project.md).

**DOCS-04 DONE — ngoài cùng còn4 file; 17 layout tests PASS, 160 Markdown +28 notebooks/0 broken links, `git diff --check` và hash audit PASS. Các lượt đầu FAIL đã lưu trong [report](../2026-12-05/reports/140942-802874-templates-cleanup.md) và audit traces; đã khắc phục.** [Bàn giao 140942-802874-templates-cleanup](../2026-12-05/reports/140942-802874-templates-cleanup.md). Pilot V2 là checkpoint model mới nhất; các checkpoint trước xem [history](history/README.md).


**GIT-03 IN_PROGRESS** — account Thanh-xyz đã chọn; hai lượt full test đầu fail điều hướng (774/775 report vắng;773/775 dashboard/index stale), traces được giữ; đã sửa và suite hiện tại 775 PASS/6.61s; đang chuẩn bị PR. Sau merge tiếp tục `FULL-RESPONSE-BUDGET/PREP`. [Report](../2026-12-05/reports/143913-952435-git-pr-merge.md).

## Ưu tiên tiếp theo

1. **`FULL-RESPONSE-BUDGET/PREP` — TODO, việc nên làm ngay.** Chuẩn bị offline một batch mở rộng từ **1.978 train IDs chưa phủ**, loại đúng 30 pilot IDs theo ID/question hash. Chốt số lượng và phân bố nguồn/nhóm, dataset/version/hash, model contract V2, source manifest/reuse, seed và namespace. Ghi trần cumulative requests (metadata/generation/retry), input/output tokens, modeled USD reserve, wall deadline và stop/resume conditions theo từng tier; dry-run xác minh scope và caps. Hoàn tất khi có packet + lệnh chạy có giới hạn, chưa generation. Quota/free status quan sát 05/12 cần kiểm lại ngay trước launch; không dùng làm cam kết dài hạn.
2. **`FULL-RESPONSE-RUN` — TODO, phụ thuộc PREP.** Thu và review theo batch/caps đã chốt, checkpoint sau mỗi kết quả; dùng contract default 3072/6144 và 1 RPM, điều phối hai cloud tier theo shared quota. Giữ 30 pilot IDs đã đạt và raw/source/ledger bất biến; không tự mở full 2.995 hoặc reset budget để chạy tiếp. Chốt plan riêng cho val/test, giữ đóng băng để đánh giá.
3. **`LABEL-01 → EDA-01-ROUTING → BASELINE-01` — PARTIAL / chưa chạy thực.** Khi đủ response hợp lệ và review trong scope được chốt: join theo ID/hash, export nhãn có provenance, báo unknown/label/source/split riêng; EDA phân bố nhãn rồi baseline B0–B3/two oracles trên heldout theo protocol. Pilot30 chỉ có nhãn0/1 nên chưa đủ cho router nhiều lớp; missing/error không là nhãn3. Không dùng train30 để báo heldout accuracy.
4. **`DATA-02-IR` / `DATA-05-FOLLOWUP` — theo dõi riêng.** Bổ sung scope/ID/hash hồ sơ review và 8 targeted MATH IDs khi có; 1026/627/quarantine/caveat chỉ mở lại với evidence mới. Không lặp queue72/replacement review đã đóng hoặc sửa gold từ model verdict.
5. **Router tuần03** sau khi có dữ liệu/nhãn phù hợp: bắt đầu R1/R2/R3 và khung simulation đã chuẩn bị. Các task API/model mới cần bám quota/caps của plan, không silent fallback sang profile khác.

## Trạng thái task

| Task ID | Tuần | Phạm vi | Trạng thái | Tiếp tục khi |
|---|---|---|---|---|
| GIT-03 | Chung | PR và merge bằng Thanh-xyz | IN_PROGRESS | Tạo PR, kiểm CI và merge trước khi mở FULL-RESPONSE-BUDGET/PREP |
| DOCS-04 | Chung | Gọn templates, kiểm link/hash/report | DONE | 4 file ngoài cùng;27 tài liệu gom;17 tests PASS;0 link hỏng;0 drift ngoài docs |
| PILOT-01-GROQ-V2-RUN | 02 | Qualification train30 | DONE — scope30 | [Report V2](../2026-12-05/reports/110654-731957-groq-v2-qualification27.md); không chạy lại IDs đã đạt |
| FULL-RESPONSE-BUDGET/PREP | 02 | Packet batch train mở rộng có giới hạn | TODO — ưu tiên kế tiếp | Pin IDs/hash, contract/reuse, cumulative quota/token/USD/deadline và dry-run |
| FULL-RESPONSE-RUN | 02 | Thu/review responses ngoài pilot | TODO — phụ thuộc PREP | Chỉ mở khi packet/caps/quota được kiểm và execution scope được chốt |
| LABEL-01 | 02 | Production labels đủ điều kiện | PARTIAL | Đủ response/review trong scope; hiện pilot30 labels 0:16/1:14, không có 2/3 |
| EDA-01-ROUTING | 02 | EDA nhãn thực | TODO | Có labels đủ coverage; báo riêng source/split/unknown |
| BASELINE-01 | 02 | B0–B3/oracles thực | TODO | Có responses/labels heldout theo protocol đóng băng |
| ROUTER-01 | 03+ | R1/R2/R3 và simulation | TODO | Baseline/label readiness đã kiểm; tuần03 prep có thể làm offline độc lập |
| DATA-02-IR / DATA-05-FOLLOWUP | 01 | Hồ sơ review và MATH/quarantine cases | PARTIAL — theo dõi riêng | Có scope/ID/hash hoặc evidence mới; không yêu cầu review lại toàn bộ |

Task ID/status cũ giữ trong [snapshot task board](history/next-steps-before-layout-2026-12-05.md); trạng thái hiện tại chỉ nằm ở bảng này.

## Quy tắc tiếp tục

Default local Qwen2.5:3B → Groq GPT-OSS20B → Groq GPT-OSS120B; [plan integration](plans/free-model-integration.md), [pilot](plans/groq-pilot.md), [grader checklist](checklists/grader-pilot-checklist.md). OpenRouter free opt-in cho thí nghiệm riêng; GPT provider 403 giữ theo evidence, không đổi key hoặc lách policy. Billed fee chưa xác minh giữ unknown/null, public-list modeled cost báo riêng.

Chỉ local, không stage/commit/push/merge. Không rerun model, notebook hoặc full suite chỉ vì đổi prose/đường dẫn. [Task/checkpoint cũ đầy đủ](history/next-steps-before-layout-2026-12-05.md); trạng thái cũ như “chưa review24”, “pilot chưa chạy” không còn là việc cần làm.
