# UNSENT reconciliation và tiếp tục thu nhãn

- Run `221656-958167-unsent-reconciliation`,07/12/2026,Asia/Ho_Chi_Minh; task `LABEL-01/RESUMABLE-COLLECTION/UNSENT-RECONCILIATION`,tuần02.
- **Recovery DONE scoped và đã apply; live chunk hoàn tất; fullLABEL vẫn PARTIAL_READY_TO_CONTINUE:106/2.995 nhãn.**
- Baseline99/2.995nhãn,94responses,162HTTPreservations,8.680pending+1blocked.

## Phần sửa đã thực hiện

Thêm `src/collection_recovery.py`, `scripts/recover_collection.py`,34tests tại `tests/test_collection_recovery.py`. Công cụ offline có hai bướcpropose/apply; apply cần exactproofSHA. Không sửa13runtime/23input pins hoặc immutableplan cũ: dùng additive extension với hai codepins mới được ghim trongproof/event. Không bỏguard, không reset/refund counters.

RecoveryLedger giữ cùng registry/job locks và từ chối activeattempt trước auto-recovery. Chỉ latestblocked/client_or_transport_error, một metadataGET chưa có response và0POST trong toàn lịch sửslot được xét; prior failures phải có audit hợp lệ. POST/uncertain/auth/model/429/stale giữblock. Hash và parse proposal dùng đúng mộtbuffer. Transaction chỉ chuyển targetslotpending và ghi append-onlyrecoveryevent; verify exactexpectedslotshash và history trướccommit, rollback nếu fault/trigger sửa dữ liệu khác. Attempts/HTTP/meta/stoppedchunks giữ nguyên; oldchunk không được gửi lại.

## QA và test

QA tìm3P1 đầu (nullheaders, activeguard sauautorecovery, unsafepriorhistory), sau đó thêm1P1 hash/parseTOCTOU; tất cả đã sửa và có regressiontests. QA cuối fresh **34PASS/1,96s**,33refusals giữ nguyênstate,18/18checks proofv2 đạt. [QApreapply](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/qa-preapply-final.json), [QAinitial](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/qa-initial.json), [QAsecond](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/qa-second.json).

Fullsuite cuối **1.384PASS/1FAIL19,88s**, không báo green. Test `test_real_packet_readonly_verifies_without_creating_namespace` mong legacy packet32 inventory bất biến; tại thời điểmtest, receipts13→13,rawJSONL13→34 do21exports/snapshots đã có từ collection. Validator/launcher source nguyênhash, không mất file; giữpacket/guard và không sửa unrelatedtest để épPASS. [Fullsuitefinal](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/pytest-full-final.txt), [diagnosis](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/legacy-test-diagnosis.json). Tracefullsuiteđầu1.383PASS/1FAIL và targeted24/32 giữ riêng; final có34tests mới.

Replay offline trên cloneDB thật xác minh94responses/counters/plan giữ nguyên, recovery/idempotency đạt; đây là checkpoint trước fixsingle-buffer cuối, finalcode được QA34tests/proofv2 riêng. [Offlineclone](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/offline-replay.json).

## Apply thật đã đối soát

Proofv1 giữ lại nhưng codepins đã obsolete; chỉ apply [proofv2](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/recovery-proposal-v2.json), SHA `ee690f4a34c3c2641b74cbb845b8afd705514d0565987f568e00b752600d5686`. Modulefreeze `57ea08adc1bd497ad41268f06bfb5a6b3f11546da72bf516f47817d0a05229fd`.

Đã lưu backupDB trướcapply; `scripts.recover_collection apply` trả `APPLIED_PENDING_NO_DISPATCH`,1event. Target `vimathqa-vimathqa_test_v1-880/flash` vềpending; attempts/http/meta/stoppedchunks và94responses giữ nguyên. HTTP162,generation94,outputreserve318.464,modeledreserve$2.20112896 đều không đổi; slots8.681pending,manualblockfalse. Bản thân recovery có0model/API calls. [Receiptapply](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/recovery-apply-cli.json), [actualaudit](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/actual-recovery-audit.json).

Root cause metadata transport ở phiên trước vẫnunknown: không có exception detail/HTTPstatus,0POST và không quan sát429; không diễn giải thành hếtquota. Hai incomplete cũ vẫn giữunknown, không retry/gradeoverride.

## Thu nhãn tiếp đã hoàn tất

Sau QA/apply/counter audit, đã chạy cùng canonical job, `--max-ids 8 --deadline-seconds 1800`,1RPM/cloudmodel, giữ model/prompt/caps và Free evidence gốc còn trong24h. [Receipt chunk](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/chunk-001-cli.json): exit0,428,111s,23 responses mới/8IDs (7Local+8Flash+8Pro),40 HTTP đều200 (23generation+16metadata+1localtags),0error/429/retry. Worker đã reap, khôngautomaticrestart/daemon. Cumulative job117complete/202HTTP/8.658pending, khôngreserved/blocked/cooldown; original blocked attempt vẫn được giữ tronghistory.

Shared export kế thừa đúng3 review ledgers thêm từ snapshot99 bên cạnh các ledgers nền đã pin. Hiện **106/2.995 nhãn /104 nhóm;2.889unknown**,0/1/2/3=53/52/1/0. All106train;train nguồnMATH27/ViGSM28/ViMath27/VNHSGE24. Unknown1.902train/493val/494test;2.886 IDs còn thiếu3responses và3IDs đã đủrecord nhưng incomplete. Tổng327 physical records/109triples; không gọi327records là327nhãn. Findings27trên22IDs =26kế thừa+1mới, khôngphải27dònglỗi.

New finding `math-precalculus-737/flash`: finishincomplete,text rỗng,2 visible outputtokens+3.070reasoning; correct/prednull. Giữunknown cùng2019_48Flash/2019_38Local, không automaticregenerate hoặc chuyển nhãn3. Raw/gold/model/prompt giữ nguyên. Mẫu preview mặc địnhnot_reviewed; không có human/independent semantic review mới.

[Parent actual audit](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/collection-final-audit.json) PASS:99nhãn cũ×97fields nguyênvẹn,95oldattempts/162oldHTTP khôngđổi,117DB/export match,0duplicate,71pins match,cloud intervalminFlash60,004240s/Pro60,004466s. Shared/CLI labels byte+summarycore/findings parity dưới networkdeny,exit2INCOMPLETE đúng. [Labels106](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/reviewed-final/labels.jsonl), SHA `fe2f2cdcd6b9dfeac06cbf413ef394dde95c9497332831b0cef4f54b90369a7b`; [manifest](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/reviewed-final/response-sources.json), SHA `b950cd8f378518807e64e3db1ac722df2dd9905094ba2b002d037783edb11f1b`.

Usage mới4.490input/2.262visibleoutput/10.455reasoning; publicmodeled$0.008055, billed/hardwareunknown. Cumulativeoutputreserve399.360,modeledreserve$2.76916224 không phải hóa đơn. Tất cảcounters khôngrefund; caps18.110HTTP/8.805generations/500aux/$209.12 giữnguyên.

## Notebook46 và lỗi presentation đã đóng

[Notebook46](../../../notebooks/46_unsent_reconciliation.ipynb) clean Run All **5code/0errors/10tables/1,327s**, count1..5,networkdenied,kernelshutdown. [Execution](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/notebook46-execution.json) và [full saved output](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/notebook46-full-output.html) chứaMarkdown/streams, cảnh báofullsuiteFAIL/unknown, không chỉtable. Đã xem4renderpanels: dữliệu/recovery,coverage12rows/labelcounts,usage+23/23previews,3unresolved+71pins/fullhash; khôngclipping.

Lượtđầu1,340s chạyđược nhưng visualpháthiện pandas rútgọn71pins/fullhash. Đã setdisplaymaxrows/columns/colwidthNone và chạy lại để sửaoutputthực; initialexecution/fullHTML giữriêng. Audithelper banđầu dừng do sai basenameslots.jsonl, đã xácminhslots.json/sửahelper vàfinalPASS; canonicaldata khôngđổi. Không lặp runtimefullsuite sau prose/data.

Independent actual/saved-output QA cuối **PASS36/36**:117/117 DB-native-export match,99rows×97fields giữ nguyên,71pins match,10/10savedtables tái dựng khớp; đủ23previews/71fullhashes vàMarkdown/streams. [QA cuối](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/qa-final.json). Đây là integrity/output QA, không human/independent semantic review hoặc chứng nhận accuracy toàn dataset. Không RunAll model/API hoặc applyrecovery trong notebook.

## Tracking, phần còn và Git

Đã cập nhật templates ngay tại các mốc tests,QAfindings,proof,replay,apply,chunk/export vànotebook/visualfix. Recovery DONEscoped; fullLABEL còn2.889unknown. Tiếp tục cùng job,cumulativecaps,chunk≤8IDs/1.800s;327recordscũ và3incomplete không tự gửi lại. Free evidence14:57:11+07 ngày07/12 chỉ dùng24h, hết hạn phảixácminh/pinmới; quota remaining/resetunknown. R2/R3 tiếp tục chờLABEL.

Phạm vi file mới: `src/collection_recovery.py`, `scripts/recover_collection.py`, `tests/test_collection_recovery.py`,Notebook46; artifacts dướirun vàreport hiện tại. Tracking/index/plan cập nhật tại docs/templates,docs/README vàdayindex. Không sửaexisting runtime/config; bảo toàn dirtytree. Chỉlocal, khôngstage/commit/push/merge. Final parent checks PASS:17documentationtests/0,19s;209Markdown/49notebooks không thiếu local links;71pins khôngdrift;392protectedpaths có384nguyênhash và8docs thayđổiđúngscope,0missing/unexpected;tracked/newfilediffcheckđạt. HEAD5010090807d5d4afc2345b528464ef88dab3a6cd,dirtytree được giữ. [Verification](../../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/verification.json). Independent actual/savedQA PASS36/36; report/templates/index đã đọc lại khớp nhau, bàn giao checkpoint hoàn tất. FullLABEL vẫn PARTIAL_READY_TO_CONTINUE.
