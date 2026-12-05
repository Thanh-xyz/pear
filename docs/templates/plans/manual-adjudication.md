# LABEL-01-MANUAL-OVERLAY — DONE offline, scope6/view30

Run `120233-491341-manual-adjudication-overlay`, tuần02; coordinator, không delegate. Tiếp nối 6 response local và manual review cũ; **DONE phạm vi optional overlay**, không phải fullpilot/benchmark/human certification.

| Bước | Bằng chứng | Trạng thái |
|---|---|---|
| 1 | Inspect contracts, pin285 inputs; raw default trước/sau bằng nhau | DONE |
| 2 | Shared join/CLI opt-in,51 new tests; full703PASS/6,10s | DONE |
| 3 | Ledger6 từ source review cũ; CLI view30; Notebook19 clean6code/0errors/7tables/1PNG/visual PASS | DONE |
| 4 | Read-only hashes, secret/link/diff/read-back; report/templates | DONE |

## Hợp đồng đã thực hiện

- Default raw không đổi. `build_labels(..., manual_review_path=..., response_paths=...)` và CLI `--manual-review-ledger` mới bật view review.
- Schema `manual-adjudication-v1`: explicit active/revoked, review ID và target tier/record duy nhất. Pin actual response file SHA-256, text/record hashes, dataset/manifest/question, source/split/gold/type, model/config và automatic grader snapshot.
- Source provenance: relative source ledger path theo thư mục ledger, actual file hash, source record index/hash; reviewer/method/flags/evidence/verdict/disposition phải khớp quyết định gốc. Không chỉ tin chuỗi hash khai báo. Canonical record hash là JSON sort_keys/UTF-8/compact separators/allow_nan=False; file hash vẫn theo bytes thực.
- Revoked không áp; ledger rỗng/thiếu/malformed, duplicate, out-of-scope, drift, response error/truncated/missing bị từ chối. Latest valid và unknown telemetry giữ semantics cũ. Source ledger là snapshot quyết định được tin theo attribution, không phải bằng chứng reviewer thật hoặc registry revocation online.
- New rows giữ automatic/logged verdict, grade source, reviewer/method/flags, disposition/evidence, ledger/source/raw file/record/text hashes. Raw response/receipt/gold không sửa.
- 6 assistant self-reviews: reviewed3correct3incorrect, human/independent0. Raw4→reviewed6 local gradeable; flash/pro0; labels0assigned/30unknown.

## Tái hiện offline

Notebook: [19_manual_adjudication_overlay](../../../notebooks/19_manual_adjudication_overlay.ipynb). Artifacts tại `data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay`; ledger SHA-256 `cf22ef6462758ed22afe5d3f4d76e9601116328796ddadac947e336ffec67d66`. CLI example (chọn output mới, không overwrite):

```bash
.venv/bin/python -m scripts.make_labels \
  --data data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl \
  --contract data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/response-contract.candidate.json \
  --responses-dir data/responses/local-offline-110517-348223-local-offline-microbatch \
  --scope-selection data/processed/audits/2026-12-02/154927-811294-related-work-review/pilot-selection.json \
  --manual-review-ledger data/processed/audits/2026-12-03/120233-491341-manual-adjudication-overlay/manual-adjudication-bound-v1.jsonl \
  --check-only
```

Exit2 `INCOMPLETE` là đúng vì thiếu hai tầng. Chỉ xuất new view khi `--output <new-path> --allow-incomplete` tường minh. Không generation/API/Git write. Ưu tiên tiếp `PILOT-01-LOCAL-COVERAGE-PREP`: pin plan/caps/receipts riêng cho24 IDs, không reset run6.

[Progress](../progress.md) · [Next steps](../next-steps.md) · [Report](../../2026-12-03/reports/120233-491341-manual-adjudication-overlay.md).
