# PILOT-01-LOCAL-COVERAGE-RUN — DONE execution24

Run `141236-106686-local-coverage-execution`, tuần02; coordinator, không delegate. Người dùng yêu cầu **thực thi run**; gọi đúng một lần launcher của packet `134104-690724-local-coverage-preparation`, không đổi caps/profile/selection hoặc reset marker. **DONE generation/log/receipt scope24**, chưa manual review mới hoặc full benchmark.

| Bước | Kết quả | Trạng thái |
|---|---|---|
| 1 | Authorization/state và352 immutable inputs được pin | DONE |
| 2 | Native launcher một lần;24saved/24attempts/retry0/error0/allSTOP | DONE |
| 3 | NativeCOMPLETED/pending0/caps/identity/hash/source30/readiness PASS | DONE |
| 4 | Notebook21 clean6code/0errors/11tables/1PNG/visual/hash/link/read-back | DONE |

## Limits và usage đã đo

| Hạng mục | Cap | Kết quả thực |
|---|---:|---:|
| Generation attempts |24|24|
| Retry |0|0|
| Admission seconds |1920|359.562|
| Reserved output tokens |24576|24576|
| Actual output tokens |≤24576 tổng/≤1024 mỗi call|3587 tổng, không call nào vượt1024|
| Request timeout seconds |90|không timeout|
| API fee USD |0|0 theo native receipt và24logs|

Input3759tokens; output3587; latency sum359,532s/p50=13,896s/p95=34,2407s; nativeelapsed359,562s, monitor361,864s. Đây là số đo run cụ thể; inference seed không được pin, điện/phần cứngunknown. Admission deadline không đảm bảo cancel provider work sau timeout.

## Nguồn/receipt không đổi

- V2/data/model/generation fingerprint như [prep plan](local-coverage.md); local qwen2.5:3b/digest trước được launcher kiểm, postflight digest khớp. Không pull/install/paid API.
- Output24 `data/responses/local-coverage-134104-690724-local-coverage-preparation/150506-226498-data-registry-v2-4fc89fd8af68/local.jsonl`, SHA `a039f46d5713664e0f7ad273f059f385cdae85466e2d92bb5d4697c07bef01ff`; namespace riêng, ID order đúng selected24;source6+24 disjoint/union30.
- Native receipt `data/responses/local-coverage-134104-690724-local-coverage-preparation/150506-226498-data-registry-v2-4fc89fd8af68/local.e631a527fff6470db209d48c9a177748.run.json`, run ID `e631a527fff6470db209d48c9a177748`;initialpending24/currentpending0/responses_written24.
- One-time marker và result giữ tại `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation`; không xóa/reset hoặc gọi lại launcher. Tất cả24 response mới giữ `not_reviewed`.

## Readiness và bước tiếp

Raw aggregate30 được join in-memory với source manifest, **không concat raw files hoặc áp ledger6 cũ**. Raw gradeable24/30,6ungraded;Flash/Pro0/30,assigned0/unknown30. Automatic trên24mới:12correct/8incorrect/4ungraded; chưa manual/human/independent hoặc chất lượngmodel toàn bộ.

Ưu tiên tiếp `LABEL-01-LOCAL24-REVIEW`, sau đó `LABEL-01-MULTISOURCE-OVERLAY` nếu quyết định review đủràngbuộc. Không rerun để sửa parse/gold hoặc coi missing/ungraded là sai/label3.

[Notebook21](../../../notebooks/21_local_coverage_execution.ipynb) · [Report](../../2026-12-03/reports/141236-106686-local-coverage-execution.md) · [Next steps](../next-steps.md). Git chỉlocal; không stage/commit/push/merge.
