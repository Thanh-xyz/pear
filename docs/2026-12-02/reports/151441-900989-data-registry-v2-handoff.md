# Bàn giao DATA-REGISTRY-V2 — local release

- Ngày 2026-12-02,Asia/Ho_Chi_Minh;run 151441-900989-data-registry-v2-handoff
- Task DATA-REGISTRY-V2/week01: **DONE phạm vi kỹ thuật local**.
- DATA-02/03/DATA-COMPLETION vàtuần1: **PARTIAL**;tuần2 chưa inference/labels.

## Kết quả đã thực chạy

Đọc workflow/tracking hiện hành vàbảo toàn dirtyworkspace. Đối chiếu171proposals với raw-normalized+translated hashes;5priorreview được supersede;priorfix explanation4128 được giữ cùngreviewtrace riêng. Đã lưu đính chính evidence ghépnhầm825 thay vì sửa lịch sử âm thầm.

Rà106replacementdecisions mới(95review/5fix/6quarantine),tái chọn sau mỗi correction. Toàn101selectedIDmới đều cóhash-bound applied review/correction;0pendingreplacement. Registry cập nhật1168→1439uniqueIDs,backup1168giữ byte ở buildaudit. Actions registry{'exclude': 12, 'fix': 149, 'fix_and_revalidate': 2, 'quarantine': 59, 'review': 1217}.

Tái build từ24.753rawstaging và902accepted translations;fullregroup/dedup/gold-conflict trước groupedsplit. Xuất **150506-226498-data-registry-v2** riêng;V1không đổi.

| Nguồn | Train | Val | Test | Tổng |
|---|---:|---:|---:|---:|
| MATH |604|148|148|900|
| ViGSM8K |670|165|165|1000|
| ViMathQA |603|148|149|900|
| VNHSGE |131|32|32|195|
| Tổng |2008|493|494|2995|

VNHSGE target=null,lấy195câu đủđiều kiện;không nới quarantine để ép196. MATH225mỗi level2–5. Group leakage0.

VsV1:101IDvào/102ra;2894IDchung;27gold,13question,33explanation,4choices,46content-hash,12group-ID,497split,73review-status changes. Các cột cóthể trùngID. 10.091findingrecords/8.392flaggedrows là findingINFO/QA,không phải sốgold sai.

Dataset SHA: 4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128
Manifest SHA: f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359

## Kiểm chứng

- Nativeverify PASS:10files,24.753stagingrows,row/group/correctionhash/subset/accounting/leakage.
- Notebook12:5/5codecells,0errors,10,110giây,1embeddedPNG;clean Python process với in-processIPython kernel. Externalkernelstartup bịtreo đãngắt,không nhậnlượtđóPASS.
- Fullpytest thựcchạy:379 passed in 2.92s. Không lặptest sauchỉsửa prose.
- VisualQA:đãxemPNG;nguồn/sốliệu/nhãn đọcđược,barzero,nooverlap/clipping.
-160protectedpriorfiles và35source/testhashes kiểmread-only;V1immutable. Handoff link/hash/diff/read-back chi tiết trongartifact.

## Giới hạn vàbước tiếp

Đây làlocal technical release,không chứng nhận toán học toànnguồn. Reviewcoordinator context-aware,human0/independent0;V1coverage không tự kếthừa qua hashkhác. Quarantine/caveat vẫn minh bạch.8targetedMATH chưa cóIDlist;MATH1026/627 chưa cóevidence mới. Smoke/pilot/relatedwork cònTODO. KhôngmodelAPI/Ollama/inference/pilot/routinglabels;usage/costnull. Khôngstage/commit/push/merge.

## File thay đổi trongđợt

- configs/data_corrections.jsonl:effective1439entries,backup/traces đầyđủ.
- notebooks/12_data_registry_v2_release.ipynb:verifierpandas/native +bảng/biểuđồ/output.
- README.md,docs/README.md,docs/templates/README.md,progress.md,next-steps.md,data-completion.md,weeks/week01.md,week02.md:tracking/link hiện hành.
- docs/2026-12-02/README.md vàreports mới;data/artifacts local ignoredbyGit.
- Source/testcode códirtytrướcphiên đượcgiữ nguyên;không sửa code mới trongđợt này.

## Bằng chứng

- [Build/native verification](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/native-verification.json)
- [Release summary](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/release-summary.json)
- [ID delta](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/selected-id-delta.jsonl)
- [Common field deltas](../../../data/processed/audits/2026-12-02/150506-226498-data-registry-v2/common-field-deltas.json)
- [Notebook execution](../../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/notebook-execution.json)
- [Full tests](../../../data/processed/audits/2026-12-02/151129-489084-data-registry-v2-notebook-qa-recovery/tests-full.json)
- [Notebook12](../../../notebooks/12_data_registry_v2_release.ipynb)
- [VisualQA](../../../data/processed/audits/2026-12-02/151441-900989-data-registry-v2-handoff/visual-qa.json)
- [Handoff checks](../../../data/processed/audits/2026-12-02/151441-900989-data-registry-v2-handoff/handoff-checks.json)
- [Next work](../../templates/next-steps.md)
