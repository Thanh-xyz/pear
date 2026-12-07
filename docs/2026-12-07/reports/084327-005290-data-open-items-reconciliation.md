# Đối soát DATA còn mở — DONE có phạm vi

Ngày07/12/2026,Asia/Ho_Chi_Minh;run`084327-005290-data-open-items-reconciliation` sinhbằngsrc.reporting.new_report_run.TaskDATA-OPEN-ITEMS/RECONCILE,tuần01. [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Plan](../../templates/plans/offline-continuation.md).

## Thực hiện và kết quả

Đã rà hồ sơ V2 hiện hành và các bàn giao liên quan, không giải lại toán, chấm lại gold hoặc chạy lại build/review đã đóng. Artifact [reconciliation.json](../../../data/processed/audits/2026-12-07/084327-005290-data-open-items-reconciliation/reconciliation.json) SHA256`ae26969ec81b76636031a969110ac86636558e30c20a9913a03c9be4635b9ce5`. Kiểm18evidencepins/4sourcemanifests:2.995selectedrows/2.932groups;split2.008train/493val/494test, nguồnMATH900/ViGSM1000/ViMath900/VNH195;groupcrosssplit0. Đây là đối soát metadata, không chứng nhận chất lượng toàn bộ.

Hai ID `math-intermediate_algebra-1026` và `math-precalculus-627` nằm trong V2excluded.jsonl, vắng dataset và quarantine. Registryactionexclude vàoriginalcontenthashđãđối chiếu; khôngđổi dữliệu. ReleasehandlingđãDONE; sourceambiguityvẫnUNRESOLVED_NO_NEW_EVIDENCE, không mở lại khi chưa có chứng cứ mới. Điều chỉnh view sống đã gọi chung hai ca là quarantine, không viết lại report lịch sử.

8targetedMATH:8requested/0IDsidentified/0reviewed trong phạm vi hồ sơ liên kết đã tìm. BLOCKED_MISSING_IDS, không chọn mẫu thay thế. Humanreview được ghi nhận theo xác nhận người dùng; thiếu hồ sơ scope/ID/hash là phần tài liệu, measuredcoverage giữnull; không yêu cầu review lại toàn bộ.925stagingquarantinekhác59registryquarantineactions, không cộng lẫn mẫu số. Các queueVN/adjudication/replacementđãđóng, trạng tháiNotebookpending trong snapshotcũ đãbịfinalhandoffPASS supersede.

## Kiểm chứng, giới hạn và bàn giao

[QA độc lập](../../../data/processed/audits/2026-12-07/084327-005290-data-open-items-reconciliation/agent-qa-final.json) SHA256`4d908c80f9b58791b4511e9113138339a2f3cc8d67e5e185e7a57aca07b02509`:18pins/4manifests/6recordhashes/2excludecaseskhớp,0finding. Reviewer không giải lại toán, khôngtest/model/API hoặcnewreviewdecisions. Kiểmchung hash/link/diff nằm ở[verification](../../../data/processed/audits/2026-12-07/084327-005863-question-features-preparation/verification.json) khi khép chuỗi này.

ScopedreconciliationDONE; DATAoverallPARTIAL vìinputs/evidencecònthiếu. Coordinatorđãcập nhật progress/next-steps/week01/plan vàtiếp taskofflinekhác. Gitlocalmain`2aee1fd14076b74faf5cda3ae6be4618407a26ed`,khôngstage/commit/push/merge. ThayđổiphạmviDATAchỉartifact/report/tracking;dataset/registrykhôngđổi.
