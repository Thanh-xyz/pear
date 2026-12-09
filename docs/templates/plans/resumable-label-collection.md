# LABEL-01/RESUMABLE-COLLECTION

## Lệnh hiện hành: thu liên tục đến full LABEL

**Operationalextension08/12:** `src/collection_local_recovery.py` + `src/collection_extended.py`/CLI thêmpropose/apply cho duy nhấtLocalPOST timeout90s cójournalhệthốngđốisoátPOST500,cancel-task,release,idle;cloud/HTTP200/429/stillrunning/multipleattempt/nativebody/mismatchgiữblock. Explicitapply1event giữoriginalattemptuncertainvàmọicounters/HTTP, chỉslotpending;khôngfabricateresponse hoặcrefund. Timeoutlocal180s là operationalextension đượcproofpin, cùngpayload/model/prompt vàimmutableplancũ;cloud60sgiữnguyên. 125targetedPASS/full1.411PASS+1knownlegacyFAIL;cloneapply/replayPASS. `drive_continuous.py` nốichunkvàcheckpointngay;khôngautorecoveryfailure.

Người dùng yêu cầu08/12/2026 làm liên tục gắn nhãn toàn bộ. Coordinator tiếp tục các chunk hữu hạn cùngjob/caps vàcheckpoint sau mỗi kết quả; không giới hạn cảđợt ở1chunk. Khôngdaemon khiagentkhônghoạtđộng, không bypassquota/auth/uncertainPOST hoặcđợi qua ngày vôhạn; giữ3incomplete+1vectorunknown đếncóreview/recoverycó bằng chứng. Làmmới Free evidence bằng Billing khi cần.

## Checkpoint hiện hành 08/12/2026 — tiếp tục cùng job

[Report](../../2026-12-08/reports/133752-495347-label-collection-continuation.md): chunk 8 train IDs đã hoàn tất 24 responses / 41 HTTP đều 200 / 458,656s. Shared reviewed export **113/2.995 nhãn / 2.882 unknown**, ledger **141 complete / 243 HTTP / 8.634 pending**, không block/cooldown. 106 nhãn cũ, runtime/input/counters/history giữ nguyên; hai quyết định parser gap có ID/hash/provenance assistant, không human/independent. Notebook47 clean/saved-output/visual đạt. Fullsuite gần nhất 1.384 PASS / 1 legacy inventory FAIL được giữ rõ.

Tiếp chunk ≤8 whole IDs / 1.800s bằng lệnh resume phía dưới, cùng canonical job/caps. Bằng chứng Free gốc hết hạn **14:57:11+07 ngày 08/12**; kiểm hạn trước mỗi run, sau hạn xác minh Billing và pin mới. Còn 2.878 IDs chưa thu; 3 incomplete + 1 vector output giữ unknown, không tự regenerate. Snapshot labels/manifest reviewed mới là nguồn kế thừa các manual decisions cho export tiếp. R2/R3 chờ full LABEL; chỉ local.

## UNSENT-RECONCILIATION — thực hiện22:16 ngày07/12

Task `LABEL-01/RESUMABLE-COLLECTION/UNSENT-RECONCILIATION`, run[221656-958167](../../2026-12-07/reports/221656-958167-unsent-reconciliation.md). Phương án được chọn: additive recovery extension (`src/collection_recovery.py`, `scripts/recover_collection.py`), không thay13 runtime/23 input pins, immutableplan hoặc code dispatch cũ. Vì không đổi runtime cũ, không cần migrate/ghi đè pins cũ; proof chứa đủ old-state hashes và hai codepins mới, event lưu append-only trong SQLite cùng transition.

CLI `propose` không mutate dữ liệu ledger. `apply` cần exact proof SHA256, kiểm lại toàn bộ evidence/pins dưới cùng registry/job locks; RecoveryLedger từ chối attemptstarted trước auto-recovery. Chỉ latestblocked/client_or_transport_error, cloudmetadataGET không có response,0POST/response trong toàn bộ lịch sử slot được xét; prior metadatafailure chỉ được chấp nhận khi đã có valid recovery audit. Các trường hợp auth/model/429/uncertain/stale/POST giữ block.

Atomic transaction chỉ chuyển đúng targetslot sangpending và thêm recoveryevent. Attempts/HTTP/meta/stoppedchunks và spent/reserved counters giữ nguyên; oldchunk vẫnstopped. Trigger/crash fault phải rollback slot/event; replay đúngproof là idempotent, không dispatch/refund. Đây là explicit reconciliation cho metadata-only failure, không phải automatic retry hoặc incomplete-response recovery.

Checkpoint cuối:34 tests mới; fullsuite1.384PASS/1legacyinventoryFAIL19,88s. Independent preapply QA đóng4P1 và proofv2 đạt; đã apply1event thật,94responses/counters/36pins giữ nguyên. Bounded chunk8 hoàn tất23responses/40HTTPall200/428,111s. Hiện106labels/2.889unknown,117complete/202HTTP/8.658pending,khôngblock/cooldown. Notebook46 clean5code/0errors/10tables/1,327s,4panels đã xem; independent actual/saved QA cuối PASS36/36;117/117 DB-native-export và10/10savedtables khớp. Giữ guard/packet inventory cũ; measuredraw13→34 là tại lúc fullsuite trước chunk mới, không sửa test để épgreen.

## Mốc lịch sử trước recovery —99 nhãn

[Report `213521-162283-label-collection-resume`](../../2026-12-07/reports/213521-162283-label-collection-resume.md): đã phục hồi75 responses cũ và thu19 responses mới; reviewed99/2.995 nhãn,2.896unknown. Cumulative94completed/162HTTPreservations,8.680pending+1blockedslot. Notebook45 là view offline mới; các số79/chunk27 bên dưới là mốc triển khai lịch sử.

**Trạng thái trước recovery (nay DONE theo checkpoint trên): `LABEL-01/RESUMABLE-COLLECTION/UNSENT-RECONCILIATION`.** MetadataGET của attempt`3e144be3e0d04b7898cf11e0fe71f6f8` không có response; đã xác minh0generationPOST cho attempt này, không429. Existing runner không lưu exception detail và chưa có lệnh reconciliation đã kiểm cho finished-blocked attempt. Giữ manualblock; không gửi lại completed/incomplete response hoặc sửa SQLite/immutableplan để bỏ guard.

Yêu cầu nghiệm thu repair: durable audit transition chỉ cho metadata-only/zeroPOST đã chứng minh; reject POST/uncertain/auth/model/429-unknown cases; giữ attempt/HTTP history và mọi spent/reserved counters, exclusive lock/idempotency/crash tests; protocol pin-migration có old/newhash và bằng chứng cho runtime thay đổi, không tự cập nhật immutable pins. Chỉ sau QA và fresh Free evidence mới resume cùng job. Hai incomplete2019_48Flash/2019_38Local cần quy trình riêng; không biến thành model sai/nhãn3.

- User xác nhận bước tiếp theo07/12/2026;run `145609-780789-resumable-label-collection`;statusDONE_IMPLEMENTATION_AND_LIVE_ACCEPTANCE.
- Mục tiêu: thay đườngdispatch mới bằng boundedcollection nhỏ có persistentcaps/checkpoint/resume; không sửa/bỏ guard packet32 cũ. Giữ model/prompt/config và70labels có sẵn. Old packet32 được hoãn, không đồng thời launch với job mới.
- Specialist model_engineer owns `src/collection_ledger.py`, `tests/test_collection_ledger.py`; coordinator owns `src/resumable_collection.py`, `scripts/collect_labels.py`, `tests/test_resumable_collection.py`, Notebook44 vàtracking/report; QA read-only theo ownershipreview trong next-admission-fix/AGENT_TEAM, khôngsubagenttầngcon.
- DataV2 SHA4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128;source manifestderived210/9sources pin trong currentfullscopeexport. Rebuild reviewedjoin trước prepare đểkhôngtin opaqueassignedfile.

## Protocol mới trong phạm vi user xác nhận

1. SQLite durable ledger với lock độc quyền, per-slot intent trướcnetwork, HTTP/output/modeledUSD reservations không refund; pin inputs/profile/model/prompt/source đểresume khôngtrôi. Completed generation chờreview khôngtựgửi lại; crash/timeout ambiguity giữblocked khôngretryngầm.
2. Không cần exact remainingTPD/nativefulltoken proof của oldpacket. Dùng verifiedcontext131072 làm conservativeUSD reserve của GroqClient hiện có; quota unknown giữunknown. Metadata/mọiHTTP được count trướcsend; no redirects/retry;stop429 vàpersistcooldown; stopauth/model/usage/error/deadline/RAM.
3. Fulljobmissing8775slots; globalattemptcapmissing+30 dành rejected429, cappednativeHTTP+aux vàworstcaseoutput/USD reservation. Đây là policy mới gắnjob, khôngreset/refund oldreceipts. Source-scope/model/input hash match trước request, 1worker;1RPMcloud giữ nguyên.
4. Firstlive acceptancechunk tốiđa1trainID×3tiers=3generationattempts/5nativeHTTP+1localtagsGET, outputreserve10240, modeledceiling0.08USD; deadline240s, localtimeout90/cloud60;auxretry0/RAMmin3072MiB. Freeplan phải có evidence được kiểm mới trước cloud, no upgrade/paidfallback/reference substitution.
5. Mọi chunk hữu hạn; khôngdaemon/cron hoặc tựđợi sangngày.429 giữpending nhưng stopcurrentchunk; uncertaintransport blockslot, khôngduplicateautomaticresume. Notebook là view/control offline; không inference khiRunAll.

## Acceptance

Meaningful tests: success/reopen skip, crash ambiguity,429cooldown/caps acrossresume,timeout/auth/stop-on-error,metadata/POSTallowlist/prompt binding,model/config drift,inputpins,exclusive lock,chunk/global budgets,export-source manifest andsharedlabelparity. Fullsuite saufreeze;Notebook44 clean/visual;QAindependentprelive,actualreceipt/reopenhashchecks;report/templates ngaymỗicheckpoint. Goal2995labelsstillnotDONE chỉvìrunner/chunkPASS.

Contract QA checkpoint: bổ sung globaljobregistry/oldpacket conflict, atomicresponse+completion trongSQLite, UTCcooldown cho429/unknownretryafterblock, Freeevidenceaccountbinding/freshness vàprocesssupervisor deadline/RAM. Đang triểnkhai, chưapass.

## Checkpoint thực hiện

- [x] Durable ledger + native transport/CLI/supervisor/export: 64 targeted tests, fullsuite 1.351 PASS/17,11s.
- [x] Independent implementation QA 134 PASS/6,41s; finding auxiliary 429 đã đóng.
- [x] Canonical job pin 8.775 slots; old packet guard/counters giữ nguyên.
- [x] First live 1 ID/3 responses/6 HTTP/7,77s; independent actual QA đạt, 71 nhãn; old70/6.790 fields giữ nguyên.
- [x] Chunk8 tiếp theo hoàn tất: tổng27responses/47HTTPall200,79labels.
- [ ] Full response collection: hiện còn 8.634 pending slots / 2.878 IDs; dùng cùng job/cumulative caps. Ba incomplete + một vector output đã thu giữ unknown, không tự regenerate.
- [x] Notebook44 clean5code/0errors/8tables/1,569s, visual4panels; report/checks closeout.
- [ ] Full LABEL 2.995/2.995; hiện 113/2.995, 2.882 unknown; R2/R3 chờ LABEL theo ưu tiên user.

UNCERTAIN giữ blocked và cần đối soát thủ công từ transport body/HTTP/attempt; chưa có tự động reconciliation thành COMPLETE. Free evidence gắn tên organization/project đã thấy trong Billing, không attest API-key organization. Giới hạn này không được báo thành exact remaining quota hoặc billing proof.

## Resume cùng job

Không cần chuẩn bị job mới. Chạy từ repository, chỉ khi tiếp tục collection đang được giao:

```bash
.venv/bin/python -m scripts.collect_labels status --job data/responses/resumable-labels-v1
.venv/bin/python -m scripts.collect_labels run --job data/responses/resumable-labels-v1 --free-evidence data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/free-plan.json --free-sha256 d0609b8f8923110e46b05efcf17e85d02ba41109594ab9562aa0e13123df2996 --max-ids 8 --deadline-seconds 1800
```

Free evidence này được quan sát14:57:11+07:00 ngày07/12, chỉ dùng trong24h và cùng Personal/Default Project; sau đó phải xác minh lại Billing/pin snapshot mới. Hashruntime/input drift thì dừng để đối soát; không reset root/registry/counters hoặc tự sửa immutable plan. Mỗi lệnh chỉ chạy một chunk rồi export; không chạy daemon khi agent không hoạt động. Stop429 có futureRetry-After sẽ lưu UTCcooldown; missing/invalid reset và POSTuncertain giữ block để đối soát, không tự retry. Mỗi khi có thêm kết quả phải cập nhật progress/next-steps/week02 và report mới theo quy ước.
