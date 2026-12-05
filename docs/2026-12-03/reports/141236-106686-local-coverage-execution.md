# PILOT-01-LOCAL-COVERAGE-RUN —24 response thật đã thực thi

Run `141236-106686-local-coverage-execution`, ngày 2026-12-03, Asia/Ho_Chi_Minh; tạo bằng `src.reporting.new_report_run`. Người dùng yêu cầu **thực thi run**. **DONE execution/log/receipt scope24**, không phải manual review hoặc full3-tier benchmark. Coordinator, không delegate; chỉ local `qwen2.5:3b`, **0 paid API**. Git mới vẫn local, không stage/commit/push/merge.

[Run plan](../../templates/plans/local-coverage-run.md) · [Prep/caps](../../templates/plans/local-coverage.md) · [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Notebook21](../../../notebooks/21_local_coverage_execution.ipynb).

## Authorization, input và cách thực thi

Đọc workflow/templates/tuần02 và bàn giao prep; Git đầu kỳ có19 file local chưa commit. Giữ head `f765e5e3823f7b7d8b80998a8988b0e2fefd220a` và mọi source/test/config thay đổi trước. Marker/result/namespace chưa tồn tại, đã pin352 immutable inputs và ghi taskIN_PROGRESS trước launch.

Dùng đúng packet `134104-690724-local-coverage-preparation`, gọi `launch_local24.py` **một lần không `--verify-only`**, không lập run mới để refund cap hoặc xóa marker. Launcher kiểm actual input hashes/profile/30−6/selection/fingerprint và local digest trước exclusive claim; child HTTP/socket connects chỉ cho loopback11434, retry0. Monitor ghi checkpoint sau mỗi saved response và cập nhật templates ngay; không rerun đãhoàn tất.

Dataset V2 `150506-226498-data-registry-v2`,2.995rows; SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`, manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Scope24 là hiệu theo thứ tự parent30/seed42 với6rawcomplete cũ;train24,6mỗi nguồn. Không chọn theo kết quảmodel hoặc đổi val/test. Seed42 chỉ selection, không hứa deterministic inference.

Model `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, generation fingerprint `f9d360d3852b46c841bebea039a48d792e2c1fc3a4fc77d46bb15bef03fffcda`. Launcher passed fresh metadata check trước claim; postflight GET tags khớp digest. Metadata local run này gồm prelaunch1/postflight1, tách khỏi generation24; không gọi catalog/metadata paid hoặc pull/installmodel.

## Kết quả native đã đối soát

| Hạng mục | Cap/định nghĩa | Kết quả thực |
|---|---|---:|
| Requests/attempts |24 tối đa|24|
| Saved response rows/unique IDs |24 scope|24/24|
| Retry/errors |retry0|0/0|
| Finish reasons |không nhận truncated là answer hợp lệ|24STOP,0truncated|
| Native status/pending |receipt cuối|COMPLETED/0|
| Admission elapsed |≤1920s|359,562s|
| Driver monitor elapsed |kể cả preflight/checkpoints|361,864s|
| Reserved outputtokens |≤24576|24576|
| Actual input/outputtokens |usage từ24responses|3759/3587|
| Actual outputcap percall |≤1024|không call vượtcap|
| Local API fee known/reserved |≤0USD|0/0USD|
| Hardware/energy cost |chưa đo|unknown|

Clientlatency sum359,532s,p50=13,896s,p95=34,2407s. Đây là24 câu trên máy local, không so sánh model hoặc suy rộng hiệu năng. Native requests24 khớp24 extra.attempts=1,unknownusageattempts0,stop_reasonnull. Reservedtokens không đồng nhất actualoutput và không refund để chạy thêm. Guarddeadline chỉ admission/transport timeout, không bảo đảm cancel server-side work; worker guard là Python socket connects, không phải OS network sandbox.

[Reconciliation](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/execution-reconciliation.json) · [Native receipt](../../../data/responses/local-coverage-134104-690724-local-coverage-preparation/150506-226498-data-registry-v2-4fc89fd8af68/local.e631a527fff6470db209d48c9a177748.run.json) · [Response24](../../../data/responses/local-coverage-134104-690724-local-coverage-preparation/150506-226498-data-registry-v2-4fc89fd8af68/local.jsonl) · [Postflight](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/postflight-model-metadata.json) · [Response table](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/response-table24.jsonl).

## Raw sources, grader và labels

Raw6 cũ và raw24 mới giữ riêng,overlap0/union30; không append/copy thay thế raw6, không sửa receipt6 hoặc manual ledger6. Response24 SHA `a039f46d5713664e0f7ad273f059f385cdae85466e2d92bb5d4697c07bef01ff`; native run ID `e631a527fff6470db209d48c9a177748`. Source manifest pin physicalfileSHA/recordindex/recordSHA/textSHA/runID/questionhash cho cả30rows.

| View/phạm vi | Kết quả |
|---|---|
|24response mới|12automaticcorrect/8automaticincorrect/4ungraded; **24not_reviewed**,0manualdispositions|
|Raw aggregate in-memory30|24gradeable/6ungraded, không manual overlay|
|Local raw generation coverage|30/30,2physical sources|
|Flash/Pro valid responses|0/30 mỗi tầng|
|Routing labels|0assigned/30unknown,không tựgánlabel3|
|Manual review cũ|6assistantself-reviews/optionalview riêng vẫn giữhash; không human/independent|

Automaticverdicts là diagnostics của sharedgrader, chưa nghiệmthu answer/gold hoặcaccuracy model. Error/missing/ungraded không làmodelincorrect. Không sửagrader/gold hoặc genlại4gaps. Ledger6 hash-bound không được gắn ngầm vào concatfile; aggregate chỉ là raw join với nguồnđãpin, derived viewkhông phải full labels release.

[Source manifest30](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/response-sources.jsonl) · [Raw readiness30](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/raw-readiness30.json) · [Raw readiness24](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/raw-readiness24.json) · [Raw view30](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/raw-view30.jsonl) · [Summary](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/analysis-summary.json).

## Kiểm chứng/handoff

- Actual receipt/caps/scope/order/identity/runID/attempts/usage/pending và marker/result: PASS, không lặp generation.
- Native one-time marker/result/console được giữ trong packetdir; monitor/checkpoints/sourceproof trong `data/processed/audits/2026-12-03/141236-106686-local-coverage-execution`.
- **352/352 immutable files** khớp; raw6/receipt6/ledger6/dataset/gold/modelconfig/source/test/previous notebooks không đổi.
- Tái dùng **731testsPASS/5,61s** của prep sau hashcheck source/test không đổi; không chạy lại fullsuite chỉ vì artifacts/prose. Đây là test evidence trước inference, actual run xác minh riêng bằng receipt/reconciliation.
- Notebook21 externalclean kernel **6code/0errors/11HTMLtables/1PNG/2.217s**, replaysharedanalysis/join, networkstartup/runtimeprobe denyallPythonconnects, notebookgeneration0/HTTP0. Không phải OS sandbox.
- PNG đã xem trực tiếp: baseline0,unitsseconds/requestindex rõ, không clipping/overlap; embeddedPNGhash khớpfile. Saved outputs/tables đã đọc lại.
- Secret/link/diff và report/templatesread-back ghi trong handoffchecks; source dữ liệu/audit local vẫn ignore, clone mới không tự có chúng.

[Notebook execution](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/visual-qa.json) · [Immutable hashes](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/immutable-hash-verification.json) · [Test reuse](../../../data/processed/audits/2026-12-03/141236-106686-local-coverage-execution/test-evidence-reuse.json).

## File chính và bước tiếp

Đợt này thêm Notebook21, run plan/report và execution/analysis artifacts; cập nhật tracking chung. Không đổi production/test code,không nhậnhumanreview mới. Các thay đổi code/scopeselection/manualoverlay của đợt trước được bảo toàn, chưa commit/push/merge.

Ưu tiên tiếp **LABEL-01-LOCAL24-REVIEW**: giải/crosscheck packet trước khi mở modeltext trong pha review, sau đó đối chiếu sourcegold/output vàpinID/file/text/recordhash/evidence; chỉ assistantself-review, không claimblind/human/independent. Sau đó mới `LABEL-01-MULTISOURCE-OVERLAY` với physicalsources và quyết địnhreview có attribution. Full3-tierpaidgate/benchmark/labels vẫnBLOCKED theo quyết định offline; không gọi paidAPI hoặc launch lại run24.
