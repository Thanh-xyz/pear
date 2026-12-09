# Làm rõ blocker gắn nhãn và dependency các task

Run `143733-169579-labeling-blocker-diagnosis`, 2026-12-07, Asia/Ho_Chi_Minh; tạo bằng `src.reporting.new_report_run`. Scope: giải thích code/plan đang chặn và xác định đường hoàn tất LABEL. Không sửa runtime hoặc gọi inference. [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md).

## Chẩn đoán

`src/quota_admission.py` yêu cầu exactcurrent remaining/reset/concurrentorgusage, modelinputcount/framing và bằng chứng account lease trước mọi request. Vì thiếu proof, runner chặn local trướcdispatch. Không có providerquotaerror hoặc keyfailure mới trong đợt này. Metadata audit cũ chỉ xác minh catalog/digest, không phải quota inference.

Đọc lại [Groq rate-limit docs](https://console.groq.com/docs/rate-limits) bằng GETpublic sau webtool400:requestheaders mô tả RPD, tokenheaders mô tả TPM,429 khi vượtgiới hạn vàretry-after khi429. Không suy TPMheaderthànhdailyremaining. Tài liệu không xác minh currentaccountquota. [Evidence/code pins](../../../data/processed/audits/2026-12-07/143733-169579-labeling-blocker-diagnosis/diagnosis.json).

## Cần gì để hoàn tất

1. Xử lý design/protocolblocker: triểnkhai runner bounded nhỏ từngđợt, durableattempt/token/cost/timecounters, checkpoint/resume tránhtrùng, stop429/quota/error, khôngpaid/modelfallback; xác minh Free/model/config khi cần. Đây là hướngimplementation chưa thực hiện, không phải bypassguard đãđược chạy.
2. Thu **8775responses** cho2925IDs,2925mỗitier. Dùngcùngmodel/prompt/config, khôngtrộnfingerprint hoặcresetoldspent. Lỗi/thiếu giữunknown.
3. Grade và review cácresponsekhôngchấmtựđộngđược, rồi gán0/1/2/3 vàexportđủ2995nhãn vớihash/provenance. File2995rows hiệnchỉ70assigned chưađápứng.

## Task sau có thể làm tới đâu

Cóthể viếtcode/fixture choR2/R3, xửlýfeaturekhôngdùngnhãn, hoànthiệnproxy/mock/demo vàsoạnphươngpháp; chỉ70train cónhãn đểthửdevelopment. Chưathể nghiệmthu baselineheldout,tuneval,so sánhrouter/Pareto/metricstest hoặcfinetuneđạtchấtlượng trênfullscope. Không bắtbuộcđủtestlabels để viếtcode hoặcfittrain, nhưng phảiđủlabelsđúngsplitđểđánhgiá tươngứng. Thứtựuserhiệnhành vẫnLABELtrước nênkhôngmởroutermới.

## Kiểm chứng, templates và Git

Chỉđọccode/plan vàpublicdocs;runtime/test/configkhôngđổi,khôngrerunmodel/kernel/fullsuite. Đã cậpnhật README/progress/next-steps/week02 vàmetrics-labelsplan đểnêu đây làrunnerdesignblocker cầnxửlý,thayvìmặcđịnh chỉđợiproviderproof. UserchưađượcyêucầumuagóihoặcđưaAPIkeymới. LABELvẫn70/2995;implementationhướngmới vàcollectionđềuchưathựchiện. Report/dayindex/docsindexđượccậpnhật;kiểmcuốilink/diff/readback ởverification. Gitlocal,khôngstage/commit/push/merge.
