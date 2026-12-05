# PILOT-01-LOCAL-COVERAGE-PREP — packet24 đã verify, chưa generation

Run `134104-690724-local-coverage-preparation`, ngày 2026-12-03, Asia/Ho_Chi_Minh, tạo bằng `src.reporting.new_report_run`. **DONE preparation-only** cho24 train IDs còn lại; tuần02 vẫn PARTIAL, task RUN còn TODO. Không delegate, **0 generation / 0 paid API**; chỉ2 metadata GET loopback. Không stage/commit/push/merge.

[Plan/caps/commands](../../templates/plans/local-coverage.md) · [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Notebook20](../../../notebooks/20_local_coverage_preparation.ipynb).

## Tiếp nối và việc đã thực hiện

Đọc workflow/templates/tuần02 và bàn giao manual overlay. Git đầu kỳ có14 file local chưa commit; bảo toàn, không reset/clean. Pin319 inputs bất biến, snapshot runner trước sửa; chỉ cho phép sửa cục bộ runner và các tracking files đang dùng chung.

Runner cũ không nhận trực tiếp remaining24; `--limit24` sẽ resample thay vì hiệu30−6. Thêm optional `--scope-selection` với identity/manifest/question hashes, ordered IDs, split/tier/model/config binding. Cấm trộn limit/sources/summary-only. Dry-run không dựng client hoặc tạo output; live kiểm model/config trước generation, receipt ghi scope selection hash. Default selection, generation fingerprint và bound_done_ids giữ AST; không thay generation algorithm hoặc tự đổi model.

Tạo execution packet mới có native command thật, limits, input hash manifest, preflight và one-time launcher. Verify-only chạy native dry-run dưới child guard deny-all; live worker (chưa chạy) chỉ cho loopback11434. Marker exclusive không tự restart khi partial hoặc timeout. Artifact scripts và dữ liệu local không được force-add vào Git.

## Reconciliation đã xác minh

| Hạng mục | Số liệu |
|---|---:|
| Parent pinned train IDs, seed42 | 30 |
| Raw responses local cũ đã hoàn tất generation | 6 |
| Remaining IDs | 24 |
| Overlap completed/remaining | 0 |
| Union | 30 |
| Remaining mỗi nguồn MATH/ViGSM8K/ViMathQA/VNHSGE | 6 / 6 / 6 / 6 |
| Remaining split train / val / test | 24 / 0 / 0 |
| Old receipt requests consumed / max | 6 / 6 |
| Old receipt native pending initial snapshot / derived pending old microbatch | 6 / 0 |
| New generation / new response rows | 0 / 0 |

Không dùng grader-valid4 để suy remaining26: cả6 raw responses đã generation complete, kể cả2 ungraded. Giữ receipt cũ và reconciliation riêng, không sửa pending snapshot hoặc reset cap6. Packet questions-only24 giữ ID/Unicode/toán, không gold, mặc định `not_reviewed`; chưa review hoặc chứng nhận chất lượng24 câu này.

[Reconciliation](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/scope-reconciliation.json) · [Scope24](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/scope-selection24.json) · [Questions packet](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/questions-first-packet24.jsonl) · [Execution plan](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/execution-plan.json).

## Model/caps và trạng thái thực thi

Local `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b` khớp microbatch cũ trong2 read-only `GET /api/tags` (initial và launcher verify-only). Không model pull/install/load/generate hoặc catalog ngoài. Metadata là snapshot; launcher sẽ recheck ngay trước live claim. Generation fingerprint `f9d360d3852b46c841bebea039a48d792e2c1fc3a4fc77d46bb15bef03fffcda` giữ nguyên, default local profile bị pin.

Caps task RUN: **24 attempts /1920s admission /24576 reserved output tokens /1024 per call /90s timeout /retry0 /workers1 /APIfee cap0USD**. Không coi0USD APIfee là chi phí điện/phần cứng, phần này unknown. Deadline không bảo đảm cancel provider work; timeout có thể còn server-side work. Không hứa hoàn tất24 hoặc deterministic model output.

Root `data/responses/local-coverage-134104-690724-local-coverage-preparation` và `execution-started.json` **đều chưa tồn tại tại bàn giao**. Lệnh launcher chỉ chạy `--verify-only`; bản không flag là task tiếp theo, chưa chạy. Native command có đúng24 selected=pending theo cùng thứ tự, scope hash được phản hồi; source profile/model/config/caps và actual file hashes được kiểm trước claim.

## Kiểm chứng đã thực chạy

- Targeted scope/receipt/run limits: **62 PASS /0,91s**. Full suite: **731 PASS /5,61s**, thêm **28 tests** so với703. Bao phủ bad/missing/non-finite pins, ID/type/duplicate/split/tier/question/model/config, no-client dry-run, ambiguous flags, receipt hash/order, limit stop và ungraded resume không regenerate.
- Budget probe:24 **synthetic reservations**,24576 reserved tokens; request25 bị chặn, **actual model requests0**. One-time marker probe dùng temp file, không tạo live marker. Worker probes chặn external/wrong port trước connect; loopback11434 policy allow không mở kết nối trong probe.
- Launcher `--verify-only`: exit0 `VERIFIED_NOT_EXECUTED`; native selected=pending24, local metadata PASS, namespace/marker chưa tạo. Notebook lặp native dry-run read-only trong worker deny-all, không gọi metadata/generation.
- Notebook20 external clean kernel: **6 code cells /0 errors /9 HTML tables /1 PNG /2.621s**, temporary startup/runtime Python socket guard và child deny-all. Không phải OS network sandbox.
- Visual PNG đã xem trực tiếp: baseline0, cùng accent,4 source values6, nhãn planned/not generated rõ, không clipping/overlap; embedded PNG khớp file đã kiểm.
- **319/319 immutable files** giữ hash, không missing/drift; gồm14 thay đổi trước (trừ tracking được phép), dataset/gold/raw6/receipt/ledger/Notebook19/source overlay. Shared readiness hiện vẫn raw local4/reviewed6/30, labels0assigned/30unknown.
- Kiểm secret/link/diff/report/templates read-back trong handoff checks. Không chạy lại tests sau prose.

[Tests](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/tests-full.json) · [Verification](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/launcher-verification.json) · [Guard probes](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/worker-guard-probes.json) · [Budget probe](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/budget-probe.json) · [AST invariants](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/selection-generation-invariance.json) · [Notebook execution](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/visual-qa.json) · [Immutable hashes](../../../data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/immutable-hash-verification.json).

## File chính, giới hạn và bước tiếp

Sửa `scripts/run_models.py`; thêm `tests/test_scope_selection.py`, `notebooks/20_local_coverage_preparation.ipynb`, plan/report và tracking. Các thay đổi manual overlay trước giữ nguyên. Execution packet và inputs ở `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation` là local/ignored; clone mới không tự có dữ liệu để replay. Head vẫn `f765e5e3823f7b7d8b80998a8988b0e2fefd220a`; chưa stage/commit/push/merge công việc mới.

Ưu tiên tiếp **PILOT-01-LOCAL-COVERAGE-RUN**, dùng launcher đã pin một lần theo local-coverage plan. Nếu partial/error: giữ marker/log/receipt, không xóa/reset/retry tự động. Sau khi có logs mới mới review và lập view hợp nhất có source provenance; không append vào raw6 hoặc tái dùng ledger bị drift. Paid smoke/full3-tier gate vẫn BLOCKED; không tự gán label3 cho thiếu/lỗi.
