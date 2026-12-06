# Báo cáo PROVIDER-EVIDENCE — metadata thực và giới hạn quota

Task `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-EVIDENCE`, tuần02; run `205920-193858-provider-evidence-probe`, 06/12/2026, Asia/Ho_Chi_Minh. **Metadata evidence DONE; NEXT32 admission BLOCKED.**

Đã thực chạy đúng một lượt **2 GET / 2×200 / 0,406s** lúc21:34:30 VN: Groq catalog và loopback Ollama tags. **Generation0, output0, questions0, newresponses0, packetclaims0.** Không retry/redirect/resume. Billed/hardware cost unknown; không dùng reservation0 thay bill.

Groq trả GPT-OSS20B và120B active, context131072/maxcompletion65536. Ollama trả digest qwen2.5:3b `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`. Catalog và digest chỉ là metadata quan sát tại thời điểm đó, chưa xác minh inference và không cấp admission.

Cả19 rate/reset/retry fields trong allowlist đều vắng ở `/models` response; invalidfields0, HTTP Date được giữ và request-id chỉ lưu SHA. RemainingTPD/reset/nativeframing vẫnnull. Không diễn giải absence thành0 hoặc kết luận mọi endpoint không có header; catalog GET không bind quota pool của từng model.

Đối chiếu11 primary snapshots/3.430.721bytes, APIreference và17 SDKmethodpaths: chưa thấy documented count-only/full-native-preflight hoặc Freeorganizationquotaquery trong phạm vi rà. Metrics có tài liệu nhưng Enterprise; không gọi endpoint này. Requestheaders làRPD, tokenheaders làTPM; không lấyTPM/resetminute làmTPD/resetday. SDKcommitunknown vìGitHubpublicAPI429; giữtrace, rawbytes/ETag/time. SDK có thể chậm hơnAPIreference; không tuyên bố endpoint chưa công bố không tồn tại.

[Groq rate limits](https://console.groq.com/docs/rate-limits) · [API reference](https://console.groq.com/docs/api-reference) · [Responses](https://console.groq.com/docs/responses-api) · [Enterprise metrics](https://console.groq.com/docs/prometheus-metrics) · [Prompt caching](https://console.groq.com/docs/prompt-caching). Snapshot vàURL/hash trong primary-research.json; bản copy được audit bằng SHA, không phụ thuộc/tmp.

## Kiểm chứng và accounting

QAcontract trướctransport PASS; harden Date timezone/request-id length/QAcontractSHA. **19 scoped mock checks PASS:** journal-before-send, twoGET/noquestion, original120sclock/request15s, cap2, timeout/non200khôngretry, noresume/leak, missingkháczero. Lầnmockđầu FAIL fixtureclose do syntheticResponse thiếu content-consumed; đã sửa fixture, giữtrace. Actual journal có START→DISPATCH1→200→DISPATCH2→200; receipt pin7files.

Evidence2HTTP đãspent trong ledger riêng, **phải reconcile trước futureadmission**, không grant164+extras/reset/refund. Immutablepacket32 không dùng. Giá trị RunLimits output sentinel1 không phải allowance: generationcap0 và outputreserved0. Không có modelgeneration reservation mới; actualbillunknown.

## Giới hạn và task tiếp

**BLOCKED_EXTERNAL_EVIDENCE:** cần provider attest full-native input hoặc reviewed upperbound cho đúng Responses payload trên cả2cloudmodels; currentdailyremaining/reset/poolsemantics và boundedconcurrentorganizationusage. Metadata này phải refresh theo futurecontract khiproofđủ. Không tự gọi guessedcountendpoint, Enterprise route hoặc generation để lấyquota. Không dùng localHFreference đểadmit28 hay khẳng định actual32 vượt200000TPD. Task tiếp `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-ATTESTATION`; không lặpmetadata/tokenizer/offlinetests nếu chưa có bằng chứng mới.

Coverage70reviewedtrain giữ nguyên; còn1938train/493val/494test, chưaproductionlabels/heldoutmetrics. Train40giữ204/cap203HTTP FAIL1. Packet-v4 SHA `b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494`; pins/roots/claims readback trongaudit.

## Files và bàn giao

[Notebook35](../../../notebooks/35_provider_metadata_evidence.ipynb) · [Plan](../../templates/plans/provider-evidence-probe.md) · [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md).

[Actual metadata](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/metadata-result.json) · [Journal](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/metadata-http.jsonl) · [Receipt](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/evidence-receipt.json) · [Audit](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/provider-evidence-audit.json) · [Research](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/primary-research.json).

Coordinator làwriter tracking/probe/notebook/report; modelengineer nghiên cứuprimarydocs, QA độc lậpread-only; khôngtầngcon. Khôngđổi existingruntime/config/tests, bảotoàn edits cósẵn. Git main HEADd10e350, chỉlocal; khôngstage/commit/push/merge. Notebook35 clean Run All5code/0errors/8tables/1,218s, shared CLI parity dưới networkdeny; kernel shutdown. Đã xem4Chrome renders/8tables/19headers/11sources, không clipping/overlap; tabsđãđóng. Independent finalQA PASS,0finding. Final verification PASS; không coi mock là admissionthật.

## Kiểm cuối đã thực chạy

2822 protected files và91 runtime/config/test files giữ hash; reuse full1094PASS/7,47s của đợt trước bằng hash, không fullsuite rerun. Documentation **17PASS/0,16s**,183Markdown/38notebooks không thiếu local link,327files trong credential-pattern scope không finding; git diff --check và7newhandwritten files whitespacecheck PASS. Pytest wrapper cũ exit126 trước test vì shebang trỏ workspace trước; dùng `.venv/bin/python -m pytest` đã chạy thành công, giữtrace.

Packet70pins/roots/4claims đọc lại đúng; reviewedcoverage70 không đổi. GitHEAD`d10e350356e14aff1a2ca17f6ead38f44d253814`, indextrống,existingeditsđượcgiữ; khôngstage/commit/push/merge. Browser sessiontabs0, previewserver đãdừng. Publicweb/browserpreview traffic táchkhỏi2projectmetadataHTTP, không tuyên tổngnetwork2.

[QA cuối](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/agent-qa-final.json) · [Notebook execution](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/visual-qa.json) · [Verification](../../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/verification.json).

Report/tracking/plan/index đãđối chiếu tại finalreadback trongverification. Taskmetadatađãđóng; realadmissionBLOCKED_EXTERNAL_EVIDENCE, không acceptedproof hoặc automaticresume.
