# Plan chi tiết theo task

Plan dùng chung có vị trí cố định trong thư mục này. Trạng thái/ưu tiên hiện hành ở [next-steps](../next-steps.md), kết quả ở [progress](../progress.md); plan chứa các mốc cũ không thay thế task board.

| Plan | Phạm vi |
|---|---|
| [autopilot](autopilot.md) | DeepSeek điều phối, 3 worker `agy` chạy liên tục đến hết quota, cổng kiểm + review (18/12/2026) |
| [baseline-preparation](baseline-preparation.md) | BASELINE-01-PREP — chuẩn bị baseline offline |
| [data-completion](data-completion.md) | Hoàn tất các task DATA còn mở |
| [data-pipeline](data-pipeline.md) | Pipeline dữ liệu dùng chung |
| [data-qa](data-qa.md) | Kế hoạch QA dữ liệu trước model |
| [eda-structure](eda-structure.md) | EDA-01-STRUCTURE — EDA cấu trúc dữ liệu offline |
| [full-response-budget](full-response-budget.md) | FULL-RESPONSE-BUDGET/PREP — scope/caps train40, chưa live |
| [free-model-integration](free-model-integration.md) | MODEL-01-FREE-INTEGRATION — cấu hình đang dùng |
| [gemini-migration](gemini-migration.md) | MODEL-01-MIGRATE — phương án thay Gemini 2.5 |
| [git-publication](git-publication.md) | GIT-02 — push và merge main đã hoàn tất |
| [grader-audit](grader-audit.md) | LABEL-01-GRADER-PREP — audit bộ chấm offline |
| [groq-pilot](groq-pilot.md) | PILOT-01-GROQ — execution có gate |
| [local-coverage-run](local-coverage-run.md) | PILOT-01-LOCAL-COVERAGE-RUN — DONE execution24 |
| [local-coverage](local-coverage.md) | PILOT-01-LOCAL-COVERAGE-PREP — DONE preparation24 |
| [local-offline-pilot](local-offline-pilot.md) | PILOT-01-LOCAL-OFFLINE — microbatch bằng chứng thật trên local |
| [local30-reviewed](local30-reviewed.md) | LABEL-01-LOCAL24-REVIEW / MULTISOURCE — liên tục theo kế hoạch |
| [manual-adjudication](manual-adjudication.md) | LABEL-01-MANUAL-OVERLAY — DONE offline, scope6/view30 |
| [math-gold-full-pass](math-gold-full-pass.md) | DATA-05 — rà hết 816 gold còn lại |
| [math-gold-review-batch02](math-gold-review-batch02.md) | DATA-05 — batch02 từ872 gold chưa rà |
| [math-gold-review-batch03](math-gold-review-batch03.md) | DATA-05 — batch03 từ844 gold chưa rà |
| [math-gold-review](math-gold-review.md) | DATA-05 — rà gold nguồn MATH theo batch |
| [metrics-labels](metrics-labels.md) | METRIC-01 / LABEL-01-PREP — triển khai offline |
| [model-pilot](model-pilot.md) | MODEL-01 / PILOT-01 — trạng thái và hợp đồng chạy |

- [auxiliary-http-guard.md](auxiliary-http-guard.md): FULL-RESPONSE-AUX-GUARD/PREP DONE offline sau PR#6; task tiếp packet mới.

- [next-response-budget.md](next-response-budget.md): FULL-RESPONSE-BUDGET/NEXT DONE offline: packet-v2 train32 sau union70, chưa live-admitted.

- [train40-grader-followup.md](train40-grader-followup.md): LABEL-01-GRADER-FOLLOWUP,12records/11IDs,5automatic/7review_required; report `125942-833368-train40-grader-followup`.

- [next-response-refresh.md](next-response-refresh.md): NEXT-REFRESH DONE offline,packet-v4/grader-v3/direct+transitivepins,Notebook31;chưaliveadmitted.

- [next32-live-admission.md](next32-live-admission.md): NEXT32 admission đã kiểm; BLOCKED trước dispatch vì quota proof và launcher, Notebook32/QA đạt.

- [next-admission-fix.md](next-admission-fix.md): ADMISSION-FIX PARTIAL — launcher/validator/QA/Notebook33 offline đạt; realquotaproof cònBLOCKED.

- [quota-proof-evidence.md](quota-proof-evidence.md): QUOTA-PROOF PARTIAL; official120Breference/Notebook34/QAđạt, provider/accountproofcònblocked.

| [provider-evidence-probe](provider-evidence-probe.md) | PROVIDER-EVIDENCE — metadata DONE; real admission còn BLOCKED |

| [git-admission-evidence-publication](git-admission-evidence-publication.md) | GIT-05 — user-authorized push/merge admission batch |

| [train70-routing-diagnostic](train70-routing-diagnostic.md) | EDA observed train70, no heldout/productionlabels |

| [train70-qualitative](train70-qualitative.md) | EDA-01-ROUTING/QUALITATIVE — DONE,21ví dụ có quan sát trên70train |

| [offline-continuation](offline-continuation.md) | DATA reconciliation + router simulator/features PREP — DONE scoped |

| [r1-rule-development](r1-rule-development.md) | ROUTER-01/R1-DEVELOPMENT — train70 fixed heuristic policy |
| [r1-tree-development](r1-tree-development.md) | ROUTER-01/R1-TREE-DEVELOPMENT — depth≤4 per-tier trees on train70 |
| [r2-tfidf-development](r2-tfidf-development.md) | ROUTER-02/R2-TFIDF-DEVELOPMENT — DONE scoped train344 (5-fold GroupKFold OOF, QA PASS) |

- [Resumable label collection](resumable-label-collection.md): DONE implementation/live acceptance;27responses mới/79labels, còn full collection.
