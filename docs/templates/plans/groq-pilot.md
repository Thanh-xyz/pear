# PILOT-01-GROQ — execution có gate

Run `101512-130207-groq-pilot-microbatch`, user xác nhận tiếp task05/12/2026. GroqFree được kiểm ở integration trước, key/endpoint/model giữ nguyên; không dùng GPT403 hoặc OpenRouterauto fallback.

- Scope đầu:4/30trainIDs đã pin/seed42, một câu mỗi nguồn ×Groq20B/120B. Giữ model/config hash hiện hành.
- Mỗi tier cap8HTTPslots=4metadata+4generation,retry0;flash output1024/tổng4096/costreserve0.10USD/deadline240s;pro output2048/tổng8192/costreserve0.20USD/deadline360s. Đây là modeled public-list reserve,không phải billFree. Timeout45s;maxworkers1;profileRPM2/1giữnguyên.
- Một markerclaim; native runner logs/receipt được đọc lại saukếtthúc. Không restart/rename/reset đểlấythêmcaps.
- Gate: đọc finish/usage/actualfinalanswer/grader/rawquestion hash và review4 mỗi tier. Có incomplete/noextractable/permission/quota thì không tự mởremaining26 hoặc nângcap; giữunknown và xử lý theo evidence. Nếu đạt mới pincontinuation26trongnamespace/modelcontractnày,capsriêngtổngkhôngquá30generation/tier.
- Dataset/gold/localraw/ledgerkhôngđổi;source mới chỉđưa vào multisourcemanifest khi fileđãpin bấtbiến, không sửa manifestcũ.

Artifacts`data/processed/audits/2026-12-05/101512-130207-groq-pilot-microbatch`, response root`data/responses/groq-pilot-101512-130207-groq-pilot-microbatch`.

## Continuation đã mở sau gate

Micro8/8completed/reviewedcorrect, rawfilesfrozen;remaining26 dùngrun`102130-985988-groq-pilot-continuation26`/sourcefilesriêngđểkhônglàmdriftledger4. GroqFreeBillingrechecked. Outputcaps1024/2048 vàgenerationcontractkhôngđổi;prodispatch1→2RPM trongprofileauditriêng, khôngsửaconfigproduction. Caps52HTTP/tier,26generation/tier;deadline1200s,môphỏngUSDreserveflash0.60/pro1.20;aggregatecảpilot30generation/60HTTPmỗitier. Latencybáoriêngtheopha/rate;khôngcoilàdeploymentbenchmark.

## Output-budget calibration có evidence

V1đãcóincompleteởcả2tiers trênVNH2023_49,functional1239,precalc593. Chuẩnbịrun`103246-096191-groq-output-budget-calibration` chỉ3casechưa cófinal×2tiers; khônglặpcasecompleted. ĐợiV1kếtthúc+65sgiãnTPM. Candidateprofileaudit3072/6144tokens,1RPM;caps6HTTP/3generationmỗitier,deadline240sflash/300spro,reserve0.09/0.16USD modeled. Khôngtăngtiếpcapnếuvẫnbịcắt,khôngmergekhácfingerprintvàoV1. Kếtquả3casekhôngthaynghiệmthu30IDsvớiV2.

## Checkpoint qualification V2 — preparation DONE, chưa launch

Reuse3 completed V2/tier, pinremaining27/tier disjoint/union30; native dry-run27/tier/fingerprint PASS,0API. ContractV2/source namespace mới ở `data/processed/audits/2026-12-05/103246-096191-groq-output-budget-calibration/qualification-preparation`; không dùng V1 để lấp V2. Mỗi tier27generations/54HTTP/retry0/deadline1800s; output3072/6144/tổng82944/165888; modeled reserve0.66/1.35USD. **Chạy hai tầng tuần tự,1RPM**, vì worst-case tổng9216output tokens/phút vượt8000TPM đã quan sát; không launch song song chỉ vì từngtier nằm dướiquota. Checkmetadata/quota lại trước chạy; V2 qualification vẫnTODO, production chưa promote.

## Qualification V2 DONE — 110654-731957-groq-v2-qualification27

54new+6reuse;Flash28correct/2wrong/0unknown;Pro28correct/2wrong/0unknown. Shared reviewed view30READY/labels{'0': 16, '1': 14}. Defaultcaps3072/6144/1RPM đã áp dụng sau gate, model/key không đổi. 775 passed in 7.93s;Notebook25/visualPASS. Không full2995 hoặc training. Xem report và next-steps để pin batch/caps tiếp, không rerun30đãđạt.
