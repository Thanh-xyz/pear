# Kế hoạch: Provider evidence — bounded metadata probe

- Task `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-EVIDENCE`, tuần02, run `205920-193858-provider-evidence-probe`, 2026-12-06, Asia/Ho_Chi_Minh; trạng thái DONE_METADATA_EVIDENCE / BLOCKED_LIVE_ADMISSION.
- Tiếp [QUOTA-PROOF](../../2026-12-06/reports/200954-469378-quota-proof-evidence.md). Localtokenizer/full1094tests/Notebook34/Console đãđạt, khônglặp.
- Mục tiêu: xác minh thực tế catalog/allowlisted rateheaders vàprimarysupportedchannels; khôngtựsuyTPMthànhTPD hoặcOpenAIcountendpointthànhGroqendpoint.
- Contract metadata mới: **tốiđa2HTTP tổng /generation0 /output0**, deadline120s tínhtrướctransport, perrequest15s, retry0/redirect0; chỉGET `groq_models` tại `https://api.groq.com/openai/v1/models` mộtlần vàtùychọnGETloopback`ollama_tags` mộtlần. Khôngcâu hỏi, khôngPOST, khôngmodelinference hoặctokenizerdownload. Giámodelgenerationreservation0USD, billed/hardwareunknown. Chỉ sử dụngclient/providerkeyđúngroute, khôngin/đọckey hoặc.envtrựctiếp.
- MộtAuxiliaryHttpClient/RunLimits/journal ghiDISPATCH bềnvữngtrướcsend; cap2 khôngreset/retry. Chỉsave rate/reset/date/requestid headerallowlist và2GPTOSScatalogfields, Ollamaname/digest; khôngsaveAuthorization/cookies/headerskhác/errorbody.
- Evidenceinvocation cóledgercap2riêng, **không cộng ngầm vào164HTTPpacket32 hoặcresetspent**. Packet32giữnguyên/chưadùng; bấtkỳlivepackettiếp phải reconcile metadata evidence spent trướcdispatch, kểcảrequestfailed. Khôngcho phépresumeprobe hoặcclaimpacket.
- Coordinatorwriterplan/tracking/probe/report; researchagentprimarydocsread-only; QA reviewcontracttrướcprobe vàevidence sauprobe. Tốiđa3children, khôngtầngcon/Gitwrite.
- Các bước: pin/source review → QAcontract → mockleak/cap/deadlineprobes → singleboundedmetadata invocation → reviewactualheaders/modeldigest → cậpnhậtrealunknowns vàquyếtđịnhBLOCKED hoặcđủbằngchứng. Khônghạgatesđểlaunch.
- Khôngreruntests/kernelcũ. Nếu chỉthêmprobe/evidenceartifact thì dùngmockscopedverification +notebookpresentnewobservations; code/config cũ phải giữnguyênhash. Kếtthúcreport/index/templates, locallinks/diff/hashreadback.

## Kết quả thực chạy và phần bàn giao

- [x] QA contract trước dispatch, hardening và19 scoped mock checks PASS; fixture FAIL đầu giữ trace.
- [x] Single invocation2GET/2×200/0,406s; không inference hoặc questions. Catalog/digest đã pin;19 headerfields vắng.
- [x] Primary docs/SDK review11snapshots, bounded negative findings; metrics Enterprise không gọi.
- [x] QA actual PASS,0finding;2822protected/91code giữhash. Notebook35 clean5code/0errors/8tables/1,218s.
- [ ] NEXT32 admission: còn native framing/count, exact dailyremaining/reset/pool và concurrent org usage; không bypass.

Task sau là `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-ATTESTATION` BLOCKED_EXTERNAL_EVIDENCE. Không lặp metadata/local tokenizer để thay chứng cứ thiếu. Evidence2HTTP phải reconcile trong authorization future packet; không164+extras/resetspent.

[Report](../../2026-12-06/reports/205920-193858-provider-evidence-probe.md) · [Notebook35](../../../notebooks/35_provider_metadata_evidence.ipynb).

- [x] Final visual4panels/8tables, documentation17PASS, hashes2822+91, local links183Markdown/38notebooks vàdiffcheckPASS; tabsđóng/serverdừng, indextrống.
