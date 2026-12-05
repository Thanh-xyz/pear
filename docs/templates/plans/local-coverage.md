# PILOT-01-LOCAL-COVERAGE-PREP — DONE preparation24

Run `134104-690724-local-coverage-preparation`, tuần02; coordinator, không delegate. **DONE preparation only**; không generation/API trả phí/Git write. Bảo toàn14 thay đổi chưa commit từ manual overlay. Run24 chưa bắt đầu.

| Bước | Kết quả đã kiểm | Trạng thái |
|---|---|---|
| 1 | Pin inputs;30−6=24/overlap0/union30; receipt cũ6/6; digest khớp2metadataGET | DONE |
| 2 | Native `--scope-selection`,28 new tests; dry-run ordered24/namespace chưa tạo | DONE |
| 3 | One-time launcher/loopback guard/budget probes; Notebook20 clean6code/0errors/9tables/1PNG | DONE |
| 4 | Full731PASS/5,61s;319 immutable hashes/visual/link/diff/read-back/report/templates | DONE |

## Scope đã pin

24 IDs là hiệu theo thứ tự của parent30 seed42 và6 raw responses đã hoàn tất; mỗi nguồn math_vi/vigsm8k/vimathqa/vnhsge có6, split train24. Không chọn theo model verdict và không tạo dataset version khác. Packet questions-only mặc định `not_reviewed`; chưa có response hoặc review mới.

- Dataset `data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl`, SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`.
- Manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.
- Scope `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/scope-selection24.json`; SHA `a5a8bfefe2c71515af6d9cc0c22f5b7dd81ec84014a4f014056082122b3d4c01`. Pin ID/question hash, dataset/manifest, split/tier/model/config; native loader fail closed, không trộn limit/sources/summary-only.
- Local `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, generation fingerprint `f9d360d3852b46c841bebea039a48d792e2c1fc3a4fc77d46bb15bef03fffcda`. Không đổi model/prompt/cap1024 hoặc default selector; select_pilot/fingerprint/resume helpers giữ AST.
- Root riêng `data/responses/local-coverage-134104-690724-local-coverage-preparation` **chưa tạo**; không copy/append/reset raw6 hoặc receipt cũ. Claim `execution-started.json` **chưa tạo**.

## Caps cho task RUN tiếp theo

| Giới hạn | Giá trị |
|---|---:|
| Generation attempts, gồm retry | 24 |
| Admission deadline, giây | 1920 |
| Output tokens dành trước, tổng | 24576 |
| Output cap mỗi call | 1024 |
| Request timeout, giây | 90 |
| Retry | 0 |
| Workers | 1 |
| API fee cap, USD | 0 |

Đây là limits, không phải measured usage hoặc cam kết đủ24. Điện/phần cứng chưa đo. Deadline chặn admission, không bảo đảm hủy server-side generation sau timeout. Guard là Python socket connects/HTTP của worker, không phải OS network sandbox.

## Packet thực thi đã verify

Artifact directory `data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation` chứa `execution-plan.json`, `coverage_plan.py`, `launch_local24.py`, `worker-guard/sitecustomize.py` và hash manifests. Launcher kiểm actual files/profile/selection/30−6/fingerprint/digest, namespace trống và marker trước khi dispatch. Marker tạo với exclusive `open(x)`; không tự restart/refund cap. Khi partial/error phải reconcile nguồn/log/receipt trước task tiếp; không xóa marker để thử lại.

Lệnh **đã chạy**, chỉ verification:

```bash
.venv/bin/python data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/launch_local24.py --verify-only
```

Task **PILOT-01-LOCAL-COVERAGE-RUN TODO**, lệnh được chuẩn bị nhưng **chưa chạy**:

```bash
.venv/bin/python data/processed/audits/2026-12-03/134104-690724-local-coverage-preparation/launch_local24.py
```

Bỏ overrides/proxies chỉ trong child process, pin default local model profile; worker chỉ cho loopback11434. Verify-only child chặn mọi Python socket connect. Launcher live rechecks metadata trước claim; lỗi digest/inputs hoặc namespace đã tồn tại phải dừng. Không có paid call/pull/install.

## Sau task RUN

Giữ separate raw24 và raw6 cùng run IDs/receipts; không concat vào raw6 hoặc sửa ledger6 cũ. Chỉ sau khi có logs mới mới chuẩn bị review/aggregate source manifest/ledger mới có provenance; missing/error/unknown không thành label3. Full three-tier pilot vẫn BLOCKED, nhãn0assigned/30unknown hiện không đổi.

[Notebook20](../../../notebooks/20_local_coverage_preparation.ipynb) · [Report](../../2026-12-03/reports/134104-690724-local-coverage-preparation.md) · [Next steps](../next-steps.md).

## Thực thi được người dùng yêu cầu

Run `141236-106686-local-coverage-execution` đã được mở sau checkpoint preparation; trạng thái live ở [run plan](local-coverage-run.md) và [report](../../2026-12-03/reports/141236-106686-local-coverage-execution.md). Các mô tả chưa generation ở trên thuộc checkpoint prep, không phải trạng thái run live. Không đổi packet/caps.
