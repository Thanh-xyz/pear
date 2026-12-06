# FULL-RESPONSE-BUDGET/NEXT-REFRESH — grader v3

- Task/tuần/coordinator: FULL-RESPONSE-BUDGET/NEXT-REFRESH /02/coordinator; run `133014-213053-next32-grader-v3-refresh`, 06/12/2026 Asia/Ho_Chi_Minh.
- Trạng thái: DONE preparation offline; chưa live-admitted. [Task board](../next-steps.md) · [Progress](../progress.md).
- Tiếp nối [grader follow-up](../../2026-12-06/reports/125942-833368-train40-grader-followup.md). Old packet-v2 giữ nguyên, superseded; dùng derived manifest210records/9ledgers SHA fdd362bc2c4209bff3b419762a5cae58d2fdb3f01254e943579fcca27a354189.
- Dataset V2 SHA4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128; coverage70train, chưa thêmresponses/labels.

## Ownership và nghiệm thu

Parent giữ code/CLI/prep/report/tracking và thực thi kiểm. `grader_qa` đọc code/pins/budget; `grader_fix` tạo Notebook31 sau khi packet ổn định; không tầng con. Agent read-only metadata bổ sung nếu cần. Không model/API/key/Git ghi, không sửa raw/gold/oldledgers/oldpackets/notebooks.

1. Pin dữ liệu/notebook trước sửa, kiểm manifest9ledgers bằng shared validator, đối soát13receipts/spend/legacycaveats.
2. Chuẩn bị packet-v3 bằng shared CLI hiện hành, pin grader version/4evaldependencies và derivedsources. So với v2:32trainIDs/31wholegroups/8mỗi nguồn/seed42/overlap0; budget96generations/native160+aux4=164HTTP; khôngliveadmission.
3. Native dry-run3tiers và auxiliaryfactorymockprobes, kiểm hashes/freshness/stalev2, response/runtimeclaimabsent. Không metadata thật.
4. Review độc lập code/evidence, tests phù hợp nếu code đổi; reuse936PASS nếu code không đổi, không rerun chỉ vì prose.
5. Notebook31 cleanRunAll, outputparity/pandas/seed/hash/visualQA, protectedhash/link/diff/readback, report + templates.

## Checkpoint

Đã snapshot2.661data/notebookfiles; codeQA bắt đầu. Chưa tạo packet mới hoặc chạy kiểm mới.

## Kết quả bàn giao

Packet-v4 SHA b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494,70pins/61paths/9originaldecisionfiles;32train/31wholegroups/scopegenconfiggiữ.940testsPASS/7,05s (+4newregressions),50targetedPASS;native3tiers/probe4slotschặn5PASS. Notebook31 clean7code/0errors/10tables/2,766s vàvisualPASS.2.661protectedfiles/0drift;code/evidence reviewersPASS. NativeharnessnormalizeNone→exit0 córecoverytrace;v3superseded immutable saufindingclosure,khôngHTTP/modelphụ. Nexttask livegated ởnextsteps.
