# PILOT-01-LOCAL-OFFLINE — microbatch bằng chứng thật trên local

- Task/tuần/writer: PILOT-01-LOCAL-OFFLINE / 02 / coordinator; không delegate.
- Run `110517-348223-local-offline-microbatch`, 2026-12-03, Asia/Ho_Chi_Minh; **DONE — scope6**.
- Người dùng yêu cầu tiếp tục và giới hạn hiện hành là chỉoffline/chưa APItrảphí. Coordinator chọn scope hẹp6localcalls để lấy evidence thật thay vì lặp fixture. Không gán đây là user approval cho API trảphí hoặc profile Gemini.
- Đây là nhánh thu response local độc lập: **gate smoke3/3 cho full three-tier pilot vẫn BLOCKED**. Không chạy lại local smoke đãPASS. Không thay tier/model/prompt/output cap hoặc generation fingerprint.
- [Report](../../2026-12-03/reports/110517-348223-local-offline-microbatch.md) · [Progress](../progress.md) · [Next steps](../next-steps.md).

## Input, scope và giới hạn

V2 `150506-226498-data-registry-v2`, dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`, manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Chỉ6ID đầu của30trainIDs/seed42 đãpin; nguồnMATH2/VG2/VM1/VNH1, không chọn theo kết quả model. Một ID có chữtest trong raw ID nhưng split củareleasehiện hành làtrain; không động val/test củarelease.

Local `qwen2.5:3b`, fingerprint `f9d360d3852b46c841bebea039a48d792e2c1fc3a4fc77d46bb15bef03fffcda`, outputcap1024 như contractcũ. Endpoint loopback11434, modeldigest đãpin; không pull/installmodel, khôngAPIkey/providerngoài. Guard trong subprocess chỉchoPython socket tới loopback11434; proxybị bỏ ởprocess này. Đây không phải networknamespace sandbox hoặc hủy được server-side generation sau timeout.

**Tối đa6generationrequests / 480s admission deadline / 6144reserved outputtokens / 90s requesttimeout / retry0 / APIfee cap0USD.** Chi phí điện/phầncứng chưađo, không đồng nhất0USD APIfee với chi phívậnhành. Không rerun/resetcap khi lỗi hoặc thiếu; giữpartial/receipts vàkiểm trước lượt khác. Request server đãnhận cóthểkếtthúc sau timeout.

Response root riêng `data/responses/local-offline-110517-348223-local-offline-microbatch`; không dùng hoặc tạo candidateGeminiroot. Giữ đúng schema runner và contractlocal; full-labels vẫnunknown khi thiếutầng khác. Derivations6câu đãlưu trước khi xemgold/modeloutput, assistantself-review, không human/independent. Rawresponse không sửađè; manualgraderreview chỉkếtluận trongscope cólog hợp lệ.

| Bước | Việc | Tiêu chí | Trạng thái |
|---|---|---|---|
| 1 | Metadata/input/hash/scope/derivations | Khônggeneration, localmodelpresent | DONE |
| 2 | Bounded localmicrobatch | 6responses/6attempts/retry0/52,321s | DONE |
| 3 | Kiểm tay grader/hash/log + readiness | 6/6selfreview,3correct3incorrect,rawjoin4gradeable/30,labelsunknown30 | DONE |
| 4 | Notebook/report/templates/hash/link/diff | Notebook/visual/full652PASS;220hashes/1157links/0broken/diff/read-backPASS | DONE |

## Phát hiện cần sửa có căn cứ

Rawreceipt ghi pending_ids nhưinitialtodo dù6responsescompleted. Giữrawreceipt/hash, xuấtderivedreconciliation; cho phép sửa cục bộ bookkeeping trong scripts/run_models.py cho lượt sau vàtests mock, không replaymodel. Manualledger6/6 đãpin ID/questionhash/responsehash/sourcegold/derivedanswer/verdict; assistantself-review, khônghuman/independent. Hai autograderunknown giữnguyên trongrawjoin, khôngsilentoverride/label3.

## Kết quả local đã kiểm

6requests/allstop/noerror/retry0, driver52,321s;814input/470outputtokens, APIfee0USD, điện/phầncứngunknown. Assistantself-review3correct/3incorrect, autograder2correct/2incorrect/2unknown; khônghuman/independentreview. Fourfindings/4IDs,2gradinggapschồnglấp. Rawlogs/receipt/goldkhôngsửa; manualoverlaychưaáp vàojoin, fullscope0assigned/30unknown.

Codefixfuture pending receipt giữinitialtodo riêng, pendingactualloạicác requestkhônglỗi (kểcảungraded); không replaymodel. Firstfulltest649PASS/3newFAILvìtest giảđịnhsai seedorder; đã sửaexpectation, final652PASS/5,98s. LauncherđầuthiếuimportsrcFAILtrướcclient/worker/generation; giữfailure vàrecovery0requests/cùngcap. Initialvisuallegendoverlapgiữtrace vàchỉrenderlạihình. Notebook18 externalcleankernel7code/0errors/10tables/1PNG/2,125s, runtimeguard/visualQA PASS.

Bước tiếpoptionalmanualoverlayhash-bound trongsharedjoin; rawlocal4gradeablevà2ungradedgiữnguyênchođếnkhicóviewmớitườngminh. Khôngmởfullthree-tiergatehoặcnới cap từkếtquả6ca.

## Bàn giao cuối PASS

Giữ hash220/220immutablefiles, rawresponse/rawreceipt/derivations vàmodeldigestgiữnguyên. Trackingchecklist được cậpnhật cóbefore/afterhashriêng; oneexistingcodefileđược phépfixbookkeeping cósnapshot. 1157locallinks/0broken, whitespace/diffPASS. Full652PASS/5,98s;Notebook18 7code/0errors/10tables/1PNG/2,125s,guard/visualPASS. Khôngstage/commit/push/merge. ManualoverlayTODO; fullscope0assigned/30unknown vàpaidgateBLOCKED.
