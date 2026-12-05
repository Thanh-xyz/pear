# LABEL-01-MANUAL-OVERLAY — optional reviewed view đã kiểm

Run `120233-491341-manual-adjudication-overlay`, ngày 2026-12-03, Asia/Ho_Chi_Minh, tạo bằng `src.reporting.new_report_run`. **DONE phạm vi offline6 response/view30**; tuần02 vẫn PARTIAL. Chỉ coordinator, không delegate, **0 model requests / 0 paid API**; không stage/commit/push/merge.

[Plan](../../templates/plans/manual-adjudication.md) · [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Notebook19](../../../notebooks/19_manual_adjudication_overlay.ipynb).

## Đã thực hiện

Đọc workflow/templates/tuần02 và hai bàn giao trước; Git ban đầu sạch trên main `f765e5e3823f7b7d8b80998a8988b0e2fefd220a`. Tiếp tục đúng task ưu tiên, không lặp generation hoặc Git publication. Snapshot285 file bất biến, lưu hai codefiles trước sửa; dataset/model/config/raw log/receipt/gold và ledger6 cũ giữ nguyên.

Thêm `src/manual_adjudication.py`; cập nhật cục bộ `src/labeling.py` và `scripts/make_labels.py` để nhận ledger opt-in. Derived snapshot6 có source file/record provenance, dataset/manifest/question, source/split/gold/type, tier/model/config, actual response file/text/record hashes và automatic snapshot. Quyết định revoked không áp; duplicate/drift/out-of-scope/missing/error/truncated bị từ chối. Source reviewer assertions chỉ là attribution, không xác thực reviewer thật hay human/independent certification.

View mới giữ automatic/logged verdict, manual source/reviewer/disposition/evidence và các hash; default raw rows/summary/findings được đối chiếu bằng nhau với snapshot code trước. Không đổi grader hoặc hợp thức hóa response lỗi bằng manual verdict; nullable telemetry không được điền0. Latest valid supersedes earlier valid theo semantics cũ, later error không xóa kết quả hợp lệ.

## Kết quả dữ liệu thực

| Phạm vi | Raw automatic | Reviewed opt-in |
|---|---:|---:|
| Responses local thực, không generation mới | 6 | 6 |
| Correct / incorrect / unknown trên6 | 2 / 2 / 2 | 3 / 3 / 0 |
| Local gradeable trong30 pinned train IDs | 4 | 6 |
| Local còn thiếu/invalid trong30 | 26 | 24 |
| Flash / Pro gradeable | 0 / 0 | 0 / 0 |
| Routing labels assigned / unknown | 0 / 30 | 0 / 30 |
| Human / independent reviews | 0 / 0 | 0 / 0 |

MATH252: manual incorrect (Friday thay vì Sunday); ViGSM889: manual correct15 trong final quoted instruction, automatic unknown. Bốn ca còn lại review giữ verdict tự động. Đây là mô tả6 case đã self-review, chưa phải ước lượng chất lượng model, nhãn đầy đủ hoặc benchmark ba tầng. Raw findings2IDs vẫn được giữ, không xóa vì đã có manual overlay.

Dataset V2 giữ **2.995 rows**; dataset hash `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Scope30 từ selection seed42 cũ; không suy seed inference. Ledger dẫn xuất SHA-256 `cf22ef6462758ed22afe5d3f4d76e9601116328796ddadac947e336ffec67d66`.

[Ledger mới](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/manual-adjudication-bound-v1.jsonl) · [View30 có attribution](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/reviewed-view.jsonl) · [CLI summary](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/reviewed-readiness-cli.json) · [Comparison6](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/review-comparison.jsonl) · [Raw baseline](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/raw-baseline.json).

## Kiểm chứng đã thực chạy

- Targeted manual/labeling/baseline suite: **117 PASS / 2,31s**. Full suite: **703 PASS / 6,10s**, thêm **51 tests** so với652. Bao phủ identity/file/text/record/source drift, duplicate/revocation, scope, wrong finish/errors, unknown telemetry, latest-valid và CLI overwrite/incomplete/opt-in.
- Lượt targeted đầu: **14 FAIL / 103 PASS** vì synthetic review fixture thiếu source/split/answer_type. Đã bổ sung đúng fixture, không nới validator; giữ failure artifact. Không nhận14 lỗi này là model/dataset findings.
- Raw CLI check-only và reviewed CLI export đều **exit2 INCOMPLETE đúng dự kiến**. Chỉ export view30 vào artifact riêng với `--allow-incomplete`, không sửa/export full labels.
- Notebook19: external clean kernel **6 code cells / 0 errors / 7 HTML tables / 1 PNG / 2.415s**. Temporary IPython startup và runtime probes chặn Python socket connects, kể cả loopback; không phải OS network namespace sandbox. Revocation/duplicate/hash probes đạt.
- PNG đã xem trực tiếp: count0–6, cùng mẫu số6, nhãn/legend không overlap hoặc clipping; embedded PNG khớp hash file đã kiểm. Nội dung bảng được đọc lại trong saved outputs.
- **285/285 hash inputs bất biến khớp**, không missing/drift; gồm source artifacts cũ, version, response/receipt/gold/config/grader/previous notebooks. Link, secret, diff và report/templates read-back ghi trong handoff checks. Không chạy lại suite sau prose.

[Full tests](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/tests-full.json) · [Targeted recovery](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/tests-targeted-first-failure.json) · [Notebook execution](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/visual-qa.json) · [Immutable hashes](../../../data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/immutable-hash-verification.json).

## File chính, giới hạn và bước tiếp

Thay đổi code chỉ `src/labeling.py`, `scripts/make_labels.py`; thêm `src/manual_adjudication.py`, `tests/test_manual_adjudication.py`, Notebook19, plan/report và tracking/checklist. Artifacts ở `data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay` vẫn local/ignored; clone mới cần có dữ liệu và ledger nguồn để replay. Không dùng key/provider API, không thay tier hoặc model tham chiếu.

Ledger là immutable snapshot: nếu raw response file thay bytes hoặc được append, snapshot cũ bị từ chối; cần lập snapshot mới có provenance hợp lệ. Revocation hiện theo snapshot được chỉ định, không có global revocation registry. Reviewer attribution không chứng nhận chất lượng toàn dataset. Full pilot vẫn thiếu24 local và30 mỗi tầng paid; không tự suy label3.

Ưu tiên tiếp **PILOT-01-LOCAL-COVERAGE-PREP**, pin run/caps/selection/receipts cho24 local còn lại, không reset cap6 hoặc mở paid API. Git đợt này chỉ local; chưa commit/push/merge thay đổi mới.
