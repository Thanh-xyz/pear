# Hoàn tất local24 review và multisource view30

Run `101031-246292-local-review-multisource-completion`,05/12/2026,Asia/Ho_Chi_Minh. Tasks`LABEL-01-LOCAL24-REVIEW` và`LABEL-01-MULTISOURCE-OVERLAY`: **DONE trong scope local30/offline**. Không nhận human/independent/blind review. Cloudpilot là runriêng, không suy rằng toànlượt làm việc không có API.

[Plan](../../templates/plans/local30-reviewed.md) · [Progress](../../templates/progress.md) · [Tasks](../../templates/next-steps.md) · [Notebook23](../../../notebooks/23_local30_multisource_review.ipynb).

## Phạm vi thực hiện

Đã đọc workflow/templates/tuần02 và bàn giao gần nhất, bảo toàn workspace dirty. Tái dùng questions-first24 đã pin từ03/12 (`cc271853b191c8b8d3a1f1816d08690dd6d0aa9e8e7af25a1859acd2cbf7dec9`), không giải lại và không nhận là blind ởpha này. Đối chiếu24gold/modeltexts theoID/hash; ràcontext-aware bằng lời giải đãpin. DatasetV2, raw6/raw24, ledger6 vàderivations giữhash; không gọi lại local hoặc sửa gold.

## Kết quả review

| Phạm vi | Đúng | Sai | Unknown |
|---|---:|---:|---:|
|24new automatic|12|8|4|
|24new assistant reviewed|13|11|0|
|30local raw aggregate|14|10|6|
|30local reviewed view|16|14|0|

Bốn gaps mới: functional recurrence đápán14(sai so364), geometricmaximumsqrt3/3(sai so2), intervalθ sai, và bàihoa8000đúng nhưngcâu kếtmeta-instructionkhôngcanonical. Reviewledger chỉ thay verdicttrongviewtườngminh,khôngsửaraw/parser/gold. Gold24/24khớp lời giải đãpin. **18findingrecords/13uniqueIDs** gồm11incorrectfinal,4gradinggaps,1rightanswer-invalidreasoning và2text/optioninconsistencies(codes cóoverlap). CâuMCQ2023_49chọnBđúng nhưnglýluậnMtrênOBkhôngđúng,khôngcoilàlờigiảiđãđạt. Artifact `reviews24.jsonl`, `manual-adjudication24.jsonl`, `review-findings24.jsonl`, `review24-summary.json`.

## Multisource native/sharedjoin

Thêm`src/multisource_labels.py`: mỗi physicalsource khai rõtier,path,sha256,IDs,sourceIDvàmanualledger/hash. Cùngtier/IDkhôngđượcoverlapgiữacácnguồn; khônglast-write-wins. Xácminh từngfile với existing sharedjoin vàsource-reviewprovenance; recordnumberinggiữnguyên mỗi file (source6record1kháccáchsource24record1). Khôngconcat/sửaraw đểvừaledger6.

`build_labels(...include_provenance=True)` cungcấp trace khi đượcyêucầu, mặcđịnh cũkhôngđổi. CLI thêm`--response-sources-manifest` và`--apply-source-reviews`; phảiopt-inreview,khôngkếthợpvới legacyroot/singleledger, exportkhôngoverwrite. Schema`response-sources-v1`, actualID/filehash/contract/model/revocation/scopeguards failclosed.

NativeCLI raw/reviewed đềuexit2INCOMPLETE đúngdựkiến vìcloudthiếu; localvalid24→30, labels0assigned/30unknown. Hai sourcefilesđềuimmutable, mỗi nguồn dùngledgerriêng; view30 cósourcepath/filehash/physicalrecord/reviewer/human-independentflags. `response-sources.json`, `raw/reviewed-view30.jsonl`, `*-readiness30.json`, `*-cli-execution.json`. View cócộtlabelnull chỉlàauditreadiness,khôngxuất labelsdatasetfinal.

## Kiểm chứng

- Targeted67PASS/1.14s; **full775PASS/6.33s**,16newtests trênmức759trước. Cases: rawdefault/optin,fulltriples,overlap/duplicate/sourceID/filehash/ledgerhash/schema/dataset/tier/drift,recordnumbercollision,revokedreview,scopeorder,CLI/nooverwrite.
- Notebook23cleanexternal.venvkernel:7codecells/0errors/6HTMLtables/1embeddedPNG/2.046s; seed42/dataset+sourcehashes; runtimePythonnetworkguardPASS, không API. InitialRunAll cóPNGfile nhưng0inline vìAgg; giữinitialnotebook/execution vàrecoveryartifact, sửaexplicitImageembed rồiRunAllsạch. Khôngrerunmodel/tests chỉvìfixinline.
- ĐãrenderHTMLbằngChromeheadlessvàxem screenshot1700×5100;6bảng vàchartkhôngclipping/legendoverlap; `visual-qa.json`. Đây là scope30trainresponse, không là accuracyheldout/toàndataset.
- SourcePythoncũ sửa cósnapshotbefore; cácchỉnhsửacósẵnđượcbảotoàn. Git chỉlocal,khôngstage/commit/push/merge. Hash/link/diff/secret checks cuốitrong`verification.json`.

## Bàn giao

Localreview24 vàmultisource30 DONE; Cloudreview hiệnđượcđóng trongrunriêng; tuần02 vẫnthiếufullvalidcoverage/productionlabels/baseline thực. Đãchuyển sang Groqmicro4×2sauofflinegate; cụ thểtheo[planGroq](../../templates/plans/groq-pilot.md), nguồnlog vàcapsriêng. Khôngđánh dấu toànpilot/benchmarkDONE từkếtquảlocal hoặc775tests.

## Kiểm cuối bàn giao

Đã đối chiếu read-only1.909 baseline files:1.907 nguyên hash,2 thay đổi code có chủ đích (`src/labeling.py`, `scripts/make_labels.py`); không có missing/unexpected drift. Các file mới không thuộc sốbaseline này. Dataset/gold/raw/ledger/config cũ nguyên hash; nguồncloud mới đãpin.1.351 liên kếtlocal/0broken;442files quét5credentialvalues/0leak;`.env`ignored/0600;`git diff --check`vàwhitespacefilemớiPASS. Không insecret. Reuse775tests vì code không đổi sau test;chỉlocal,khôngstage/commit/push/merge. Chi tiết trong [verification](../../../data/processed/audits/2026-12-05/101031-246292-local-review-multisource-completion/verification.json).
