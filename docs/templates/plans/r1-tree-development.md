# ROUTER-01/R1-TREE-DEVELOPMENT — train70 diagnostic fit

- Task/tuần: `ROUTER-01/R1-TREE-DEVELOPMENT`, tuần03; trạng thái `DONE_SCOPED_TRAIN70`.
- Mục liền sau R1 fixed rules trong `weeks/week03.md`: Decision Tree depth ≤4 trên 22 fixed question-text features.
- Run `115514-601704-r1-tree-development`, 07/12/2026 Asia/Ho_Chi_Minh.
- Chỉ local train-development. Không gọi provider/model API, không tạo labels mới, không đổi gold/dataset, không đọc val/test hoặc tune trên val.
- Inputs đã pin: dataset V2 SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; diagnostic audit SHA256 `374670525687ce9f5694607e6ea0694baf7f5d27f1179c607945dd985cd1f938`; feature audit SHA256 `0d24fd9b8b1fd82af90ad57cefefc24e12fb33fb52103c8ddcbc80370e33ef38`; feature CSV SHA256 `e517e2c4d45b1b199c96e4c21d8d5a56e11af9982aa23e6b402e1d2987f2cb7b`; correctness observations SHA256 `a7e0215b82bb26277b7420a9596a7b07d448d461f779dc8f729777efdf96fb5e`.
- Readiness artifact: `data/processed/audits/2026-12-07/115514-601704-r1-tree-development/label-feature-readiness.json`.

## Contract decisions

**Training rows and labels.** Reuse 70 train IDs / 69 groups and 22 fixed text-only numeric/boolean feature columns. `source`, `split`, `group_id`, ID, question hash/text, answer, gold and existing cheapest-tier label are never model predictors. Use the existing reviewed diagnostic per-tier `correct` observations as three independent binary targets: `correct_local`, `correct_flash`, `correct_pro`. These are development targets only: the EDA audit records `canonical_label_export=false`, `human_review=false`, `independent_review=false`; no semantic review is added here.

**Why three estimators.** The simulator contract asks for independent `P(tier correct)` scores. Existing responses have non-monotonic cases, so one multiclass “cheapest correct tier” model would impose false monotonicity and hide per-tier failures. Fit one `DecisionTreeClassifier(max_depth=4, random_state=42, class_weight=None)` per tier; use each tree’s positive-class leaf fraction as that tier’s score. Scores are not calibrated probabilities.

**Evaluation.** Freeze the estimator and parameters before metrics. Report per-tier target support, in-sample fit as a memorization check, plus 5-fold `GroupKFold` out-of-fold diagnostics with no hyperparameter selection. Keep missing target rows unknown; do not convert missing/error to incorrect. Track group integrity. Class support is small and imbalanced; particularly Pro has two incorrect rows, and the derived cheapest-correct counts are 35/34/1/0. No validation/heldout or population/generalization claims.

## Ownership

- Specialist worker owns only `src/routers/tree.py`, `tests/test_tree_router.py`.
- Coordinator owns feature/label preparation and audit CLI/shared orchestration (`src/r1_tree_development.py`, `scripts/audit_r1_tree.py`), requirement update, this plan/tracking/report/index, execution and final verification.
- Notebook analyst owns only `notebooks/41_r1_tree_development.ipynb` after shared API freeze; coordinator executes clean Run All and visual review.
- QA reviewer is read-only over contract, source, actual fit outputs and saved notebook; no source or tracking edits.

## Acceptance

1. Reconcile feature IDs/question hashes and response targets; 70 rows/69 groups, 210 tier observations, no target missing, exact feature whitelist.
2. Synthetic tests cover estimator setup, one-class folds, probability shape/range and independent per-tier output; no source/ID/gold leakage.
3. Fit once at fixed depth ≤4, no val/test; save model artifacts only in ignored run folder. Record in-sample and GroupKFold metrics separately.
4. Shared audit/CLI parity under network deny; full test suite after freeze.
5. Notebook41 clean kernel Run All, saved outputs, seed/hashes, tables/chart and visual check; independent QA, protected hashes, link/diff/readback.
6. Update report, index, progress/next-steps/week03. Result stays exploratory; the train70 source labels are not production/canonical labels.

## Continuation checkpoint

Run `134616-563024-r1-tree-development-closeout`: coordinator tiếp quản code audit/CLI/tests và Notebook41 đã được soạn nhưng chưa thực thi; một qa_reviewer độc lập chỉ đọc theo acceptance. Report mới không ghi đè report readiness cũ.

## Nghiệm thu continuation

- Fixed fit và5foldOOF giữnguyên depth4/seed42/τ0,5;63/70 in-sample,50/70 OOF; không tune theo kếtquả.
- 23targeted và1.287fullsuitePASS;2validationfindings + notebook integration/presentation blockers đã đóng.
- Notebook41 finalclean7code/0errors/9tables/1chart;independentactual/savedoutputQA vàrootvisualPASS;3.210protectedpaths chỉ4expectedchanges.
- Report continuation: [closeout](../../2026-12-07/reports/134616-563024-r1-tree-development-closeout.md).
