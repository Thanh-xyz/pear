# FULL-RESPONSE-BUDGET/NEXT-REFRESH — DONE offline

Run `133014-213053-next32-grader-v3-refresh` · Tuần 02 · 06/12/2026, Asia/Ho_Chi_Minh.

**Packet-v4 đã được chuẩn bị và kiểm offline theo grader v3; chưa live-admitted.** Scope vẫn là 32 train IDs / 31 whole groups, 8 câu mỗi nguồn, seed42. Coverage thực tế giữ 70 train IDs; chưa có responses hoặc nhãn mới.

[Plan](../../templates/plans/next-response-refresh.md) · [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Notebook31](../../../notebooks/31_next_response_grader_v3_refresh.ipynb).

## Scope và provenance

Dataset V2 `150506-226498-data-registry-v2` có 2.995 dòng / 2.932 nhóm, train/val/test 2.008/493/494. Dataset SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA256 `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.

Shared preparation dùng derived manifest gồm 210 reviews / 9 ledgers của grader follow-up (SHA256 `fdd362bc2c4209bff3b419762a5cae58d2fdb3f01254e943579fcca27a354189`) và kiểm current reviewed70 READY. Cả ba tier giữ nguyên thứ tự selected IDs, question hashes, model và generation fingerprint so với packet-v2. Independent evidence reviewer và Notebook31 đều kiểm trực tiếp dataset: đủ 31 whole groups, không trùng ID/nhóm với prior70, không cắt nhóm hoặc dùng val/test để chỉnh model/prompt/caps.

Tất cả 32 mẫu mới là `not_reviewed`. Còn 1.938 train / 493 val / 494 test; con số 1.906 train sau batch32 chỉ là dự kiến. Không có 96 responses mới, production labels, heldout metrics hoặc semantic review mới.

## Sửa freshness và phiên bản packet

Code reviewer tìm một lỗi MEDIUM: packet chưa pin 9 file quyết định review gốc mà derived ledgers tham chiếu. Nếu file gốc đổi sau PREP, kiểm freshness trước auxiliary factory có thể bỏ sót. Parent thêm `_review_dependency_pins`, xác minh hash của raw/derived/original decision và yêu cầu đủ closure `(role,path,hash)` trong `validate_pins` trước khi tạo client.

Thêm 4 regression cases: bỏ từng nhóm effective raw, derived ledger, original decision pins; và original decision drift phải chặn trước khi tạo client hoặc journal. Code reviewer đã rà lại và kết luận PASS trong phạm vi này.

| Packet | SHA256 | Trạng thái |
|---|---|---|
| Old v2 |bc3db4f4796bbdd9c6d3400901d199d99f78d73f7c25a48780660c96b1d1d591|Giữ nguyên; stale sau grader v3 |
| Refresh v3 |5be165a8b9d6bfd7c874a75cf5194cba8d0ea13cc9e8478c0169c2048891e89a|Giữ nguyên; superseded trước launch vì thiếu provenance pins |
| Final v4 |b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494|PREPARED_NEXT_NOT_LIVE_ADMITTED |

V4 có 70 pin rows / 61 unique paths, gồm 11 runtime files (4 evaluation modules), 9 derived ledgers và 9 original decision files. Hai reviewer kiểm actual hashes; 210 derived records giữ đúng original decision record hashes và các trường quyết định/evidence. Parent kiểm thêm trên packet thật: bỏ original decision pins bị chặn trước journal; v2/v3 bị từ chối, v4 validate PASS. Response root, runtime và cả 4 claims vẫn vắng. Không reset ngân sách đã tiêu.

## Giới hạn đề xuất và receipts

| Tier | Generations | Native HTTP | Output/call | Output reserve | Modeled USD ceiling | Deadline s |
|---|---:|---:|---:|---:|---:|---:|
| Local Qwen2.5:3B |32|32|1024|32768|0.00|3600|
| Groq GPT-OSS20B |32|64|3072|98304|0.75|3000|
| Groq GPT-OSS120B |32|64|6144|196608|1.53|3000|
| Tổng native |96|160|—|327680|2.28|9600|

Auxiliary có 4 slots: GET catalog, GET tags, HEAD heartbeat, GET ps; tổng cap 164 HTTP. Modeled required 2,27213312 USD ≤ ceiling 2,28 USD theo profile lịch sử đã pin. Đây là dự toán, không phải bill. Mỗi cloud có input reserve 4.194.304 theo context bound, chưa phải tokenizer count. Quota/model/Free/pricing basis hiện tại, billed fee và hardware cost vẫn **unknown/null**.

Workers1, retry0, cloud1RPM, cooldown65s; global9785s, preflight120s, RAM gate3072MiB; không automatic resume. Offline preparation không chứng minh đủ quota cho tổng input+output.

13 retained receipts giữ 270 physical generations / 470 native HTTP, khác 210 effective outputs. Original remaining HTTP = 0. Legacy6 pending IDs có đủ raw records, giữ caveat và không regenerate. Train40 vẫn **204/cap203 HTTP — FAIL1**; không nâng cap hoặc xóa ngoại lệ. Receipts này không đại diện account/day usage hay remaining quota; setup/preflight và hoạt động khác nằm ngoài scope đối soát này.

## Phân công và kiểm chứng

Ba subagent làm thật: `grader_qa` review code/packet; `math_gap_review` nhận hợp đồng đọc metadata/scope/provenance, không review toán/gold mới; `grader_fix` nhận role notebook analyst tạo Notebook31. Hai reviewer chỉ đọc. Coordinator giữ code/tests/preparation/report/tracking và chạy kiểm; không có tầng con.

| Kiểm tra thực chạy | Kết quả |
|---|---|
| Targeted packet tests |50 PASS / 1,05s; 4 regression cases mới |
| Full suite |**940 PASS / 0 FAIL / 7,05s**, tăng 4 so với 936 |
| Shared preparation CLI |V4 exit0; current reviewed join, scope/caps/receipts khớp |
| Native dry-run |3 tiers × 32 selected=pending; identity/scope/fingerprint khớp; network/model factory bị chặn |
| Auxiliary factory mock |GET/GET/HEAD/GET dùng đủ 4 slots, journal trước dispatch; request5 bị chặn; 0 actual HTTP/model |
| Code QA |PASS_STATIC_WITH_EVIDENCE sau sửa finding; 70 pin rows khớp hash |
| Evidence QA |PASS_METADATA_SCOPE_PROVENANCE; độc lập kiểm whole groups, exclusions, caps, receipts và 210 review records |
| Notebook31 |**Clean Run All: 7 code / 0 errors / 10 HTML tables / 2,766s**; CLI/shared rebuild/scope/lineage/probe parity PASS |
| Visual QA |Đã xem 3 Chrome headless renders thật của 10 bảng lưu trong notebook; đọc được, không clipping/overlap |
| RAM notebook |MemAvailable trước/sau 16.493,79/16.382,90 MiB; chỉ 2 quan sát, không continuous monitoring; kernel đã shutdown |
| Bảo toàn |2.661 file dữ liệu/notebook cũ giữ hash; code/config/test hashes và link/diff/readback ghi tại verification |

Full suite kết thúc trước khi chạy kernel. Native harness ban đầu vấp assertion vì Python `main` dry-run trả `None` khi thành công; đã normalize về shell exit0 và kiểm đủ 3 tiers. Recovery trace được giữ; không có model/API retry. Không cài dependency hoặc chạy lại model, grader review hay notebook cũ.

## Artifact và bàn giao

- [Packet-v4](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/packet-v4/packet.json) · [Preparation CLI](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/preparation-cli-v4.json) · [Receipts](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/receipt-reconciliation.json)
- [Native dry-runs](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/native-dry-runs.json) · [Factory probe](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/guarded-partition-probe.json) · [Protocol checks](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/refresh-protocol-verification.json)
- [Full suite](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/tests-full.json) · [Code QA](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/agent-code-review.json) · [Evidence QA](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/agent-evidence-review.json)
- [Notebook execution](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/visual-qa.json) · [Verification](../../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/verification.json)

File thay đổi trong đợt: `src/response_budget_next.py`, `tests/test_response_budget_next.py`, Notebook31 và plan/report/tracking/index. Bảo toàn thay đổi có sẵn. Không có model/API/generation hoặc production labels mới. Guard là interface per-process; future launcher phải ràng buộc admission, claims và các gate trước dispatch.

Task tiếp **FULL-RESPONSE-RUN/NEXT32, live-gated**: kiểm metadata/model/Free/quota (input+output)/pricing basis hiện tại, hash/receipt freshness, admission mới, exclusive packet/tier claims, deadline gốc và RAM. Tuần02 vẫn PARTIAL. Git main `d10e350`; chỉ local, không stage/commit/push/merge.

Kiểm cuối: 2.661 protected files và 82 tested code/config/test files giữ nguyên hash; 175 Markdown files / 34 notebooks không có link thiếu; 338 files pattern scan không phát hiện credential pattern (không đọc .env/auth/header). `git diff --check` PASS, HEAD `d10e350`, index trống. Đã đọc lại report, tracking, plan, tuần và index; verification PASS. Không chạy lại tests/kernel chỉ vì prose.
