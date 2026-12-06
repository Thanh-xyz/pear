# Báo cáo QUOTA-PROOF — tokenizer chính thức và account observations

- Task `FULL-RESPONSE-NEXT/ADMISSION-FIX/QUOTA-PROOF`, tuần02; run `200954-469378-quota-proof-evidence`, ngày06/12/2026, Asia/Ho_Chi_Minh.
- **PARTIAL: local-reference evidence DONE; real provider admission BLOCKED.** Không project model HTTP, generation, response hoặc claims mới; coverage70train giữ nguyên.
- [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Plan](../../templates/plans/quota-proof-evidence.md) · [Notebook34](../../../notebooks/34_quota_proof_evidence.ipynb).

## Kết quả đã thực hiện

Tải4file tokenizer/template/config/LICENSE từ official OpenAI GPT-OSS120B revision `b5c939de8f754692c1647ca79fbf85e8c1e70f8a`, tổng27.900.469bytes dưới cap50MiB, khôngweights/auth. Snapshot giữ provenance/URL/revision/license/SHA. Tooling tokenizers0.22.2/Jinja2 3.1.6/MarkupSafe3.0.3 được xác minh bằng PyPI metadata/wheelSHA, cài riêng trong/tmp; không đổi.venv hoặc requirements. Không chạy remote model code.

| Scope120B | Local-template input | Pinned output reserve | Tổng reference | Headroom nếu200000TPD hoàn toàn chưa dùng |
|---|---:|---:|---:|---:|
| Packet32/31groups |6855|196608|203463|−3463|
| Proposal28/27groups |5844|172032|177876|22124|

Đây là **LOCAL_REFERENCE_COUNTS_NOT_PROVIDER_ATTESTED**. Official template tự thêm system/date/reasoning mặc định và map supplied system content sang developer instructions; chưa có bằng chứng GroqResponses render giống vậy. Không kết luận actualGroq32 vượt quota; positive headroom28 không cấp admission. Chỉ120B, không suy tokenizer20B giống120B.32orderedIDs/messagehashes vàwholegroups khớp packet; proposal28 vẫn chưa materialize thành packet. Row mới giữnot_reviewed.

## Account và public docs đã kiểm

Đọc GroqConsole: Free$0/CurrentPlan, project không customlimits và kế thừa org; mỗiGPT-OSS30RPM/1000RPD/8000TPM/200000TPD. HoverTPM thật cho cả2model chỉ hiểnthị8000, không cóbreakdowninput/output. Charts ngày06/12UTC hiểnthị0requests/input/output, nhưngUI cảnh báo dữliệu cóthể trễ15phút; không diễn giải thành exact currentremaining hoặc reset. Monthly projected0,07USD không phải bill mới hoặc quota còn lại. Không nângplan/tạokey; session tabsđãđóng.

Official Groq docs được đối chiếu: quota ởorganization; documented remaining-tokenheader làTPM, khôngTPD. Docs reviewed khôngattest localHFtemplate hay mộtfull-native-count endpoint cho request này. URL và notes ởpublic-source-notes.json. Browsercontrol-plane reads/publicdownloads tách riêng khỏi project model transports; không tuyên tổngnetwork0.

## Kiểm chứng

- **Fullsuite1094PASS/7,47s** sau khi thêmmodule/CLI/tests. IndependentQA riêngnew16PASS/0,37s,0findingcode;4asset/3wheelpins,32messagehashes vàsốhọc đạt.
- RealCLI/shared counter exactJSONparity dướinetworkdeny; provider input count vàremaining giữnull, acceptedproofwrittenfalse.
- Notebook34 cleanRunAll **6codecells/0errors/10tables/1PNG/2,708s**, sharedrebuildkhớp, kernelshutdown. Đãxem4panels/32IDs. Lần đầulegend đèbarpacket32: đãchuyển xuốngngoàiplot, cleanRunAll vàre-inspect panelđổi; giữbeforefixtrace. Khôngreruntests vì chỉ đổichartnotebook.
- MemAvailable cuối trước/sau19908,1/19742,3MiB chỉ là2quan sát, khôngcontinuousmonitoring. Preservation/link/diff/readback cuối trongverification.

## Giới hạn và task tiếp

Còn Groqframing/fullnativeinputcount hoặc reviewed upperbound cho2cloudmodels; exactcurrentremaining/reset/pool vàboundedconcurrentorgusage; freshmodelmetadata/digest đểadmission saukhiproofđủ. Không tự tạoacceptedproof từlocalreference hoặc lấyUI0trễlàmquota0used. Không ép currentpacket32 hoặc tựfallback28. Task tiếp **FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-EVIDENCE** giữBLOCKED_EXTERNAL_EVIDENCE; không lặp localtokenizer/PREP/tests đã đóng.

Packet-v4 SHA`b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494` và raw/gold/receipts/ledgers cũ giữ nguyên. ProjectHTTP0/generation0/newresponse0/claims0; coverage70train, còn1938train/493val/494test. Chưaproductionlabels/heldoutmetrics; train40budget vẫn204/cap203HTTP FAIL1.

## Files, coordination và Git

File mới `src/quota_token_evidence.py`, `scripts/audit_quota_tokens.py`, `tests/test_quota_token_evidence.py`, Notebook34, plan/report và artifacts. Mộtmodelengineer làm localcounter, mộtQA reviewer độc lập; không tầngcon, coordinator giữ tracking/browser/report. Đã cập nhật templates sau mỗi kếtquả, kểcả visualNEEDS_FIX. Bảo toàn edits cósẵn; GitmainHEADd10e350, localonly, khôngstage/commit/push/merge.

[Audit](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/quota-evidence-audit.json) · [Local counts](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/tokenizer/local-reference-counts.json) · [QA](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/agent-qa-token-final.json) · [Tests](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/tests-full.json) · [Notebook execution](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/visual-qa.json) · [Verification](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/verification.json).

## Kiểm cuối và readback

2772file dữliệu/notebook/artifacts cósẵn giữhash;88runtime/config/tests cũ khôngđổi;91testedfiles đãpin. Documentation17PASS/0,16s, localnavigation181Markdown/37notebooks khôngmissing; knowncredentialpatternscan309files khôngfinding trongscope đãnêu, khôngđọc.env/auth. Tracked/newfilediffcheckPASS. Packet70pins hợp lệ, roots/4claims vắng; khôngacceptedproviderattestation. HEADd10e350356e14aff1a2ca17f6ead38f44d253814, indextrống. Full1094PASS thuộcđợtcodemới; khôngrerun vìprose.

Report/tracking/plan/index đãđọc lại; finalreadback ghi trong [verification](../../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/verification.json).
