# EDA-01-ROUTING/TRAIN70-DIAGNOSTIC

Run`220547-652230-train70-routing-diagnostic`,tuần02, 2026-12-06, Asia/Ho_Chi_Minh. DONE phạm vi train70 ngày07/12/2026 sauPR#7merge. Dùng70train/69groups/210responses đãreview,source18/18/17/17,labels35/34/1;seed42. Chỉphân tích quan sátdevscope, khôngpopulation/heldoutmetric.

Inputs đượcpin trongscope-contract.json:datasetV2,runcontract,scope70,currentderivedmanifest,priorreviewsummary,9raw+9reviewledgers. Sharedjoin apply_manual=True, khôngđổi label/gold/review/protocol,khôngproductionlabelsexport,khôngmodel/key/API/tokenizer. Costmodeledkhácbilledunknown;latencyinclude limiter/counting/retries,khôngdeploymentlatency.

Writer module/CLI/tests: modelengineer `src/routing_eda.py`, `scripts/audit_routing_eda.py`,`tests/test_routing_eda.py`. Coordinator: Notebook36/plots/report/tracking/verification. QA đọc kếtquả,khôngghi tracking. Mộtwriter/file,khôngtầngcon.

Thựchiện6tables/4figures: coverage/provenance,source×tieroutcomes+telemetry,source×label,length+MATHlevel×label,visible/reasoning/total tokens,nonmonotonic existingevidence. Meaningfulsynthetictests thiếuusage/unknown/denominators/reasoningonce/trainonly. RealCLI/sharedparity,cleanNotebookRunAll+savedoutputs/visual,hash/link/diffchecks. Week02broadEDA vẫnPARTIAL.

[Report](../../2026-12-06/reports/220547-652230-train70-routing-diagnostic.md).


## Nghiệm thu tiếp tục 07/12/2026

Diagnostic scoped DONE: audit+11CSV/Notebook36 outputs/QA/hash/visual đạt; fullsuite1118PASS/1docFAIL đã sửa bằng README ngày mới, documentation17PASS, giữ trace. Không lặp kernel/model hoặc đổi input. EDA tổng thể vẫn PARTIAL; [report nghiệm thu](../../2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md) và [task board](../next-steps.md) là trạng thái hiện hành.
