# Tiếp tục thu nhãn và kiểm tra tiến độ

- Run `133752-495347-label-collection-continuation`, 08/12/2026, Asia/Ho_Chi_Minh; tạo bằng `src.reporting.new_report_run`.
- Task `LABEL-01/FULL-DATASET`, tuần02; tác động ưu tiên tuần03. Trạng thái **PARTIAL_READY_TO_CONTINUE**.
- Baseline đã đối soát: 106/2.995 nhãn, 117 collected responses, 202 HTTP, 8.658 pending slots; 71 pins bàn giao khớp. Không lặp recovery đã apply.

## Đã thực chạy

Đã chạy `.venv/bin/python -m scripts.collect_labels run` trên canonical job `data/responses/resumable-labels-v1`, `--max-ids 8 --deadline-seconds 1800`, Free evidence SHA `d0609b8f8923110e46b05efcf17e85d02ba41109594ab9562aa0e13123df2996` còn hạn. Không đổi model/prompt/profile/dataset hoặc reset root/cumulative counters. Seed42; dataset V2 `150506-226498-data-registry-v2`, SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`.

[Receipt](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/chunk-001-cli.json): **24 responses mới / 8 train IDs**, mỗi tier8; **41 HTTP đều200** =24 generation+16 metadata+1localtags, **458,656s**, exit0, không429/error/retry. Worker đã reap, không automatic restart/daemon. Ledger hiện **141 complete / 243 HTTP / 8.634 pending**, không blocked/reserved/cooldown. Giữ recovery event, 118 attempts và202HTTP cũ, khôngrefund.

## Nhãn và review

Shared pipeline xuất đủ **2.995 rows /2.932 groups**, **113 nhãn /111 nhóm /2.882 unknown**, nhãn0/1/2/3=**55/56/2/0**. Tất cả113 thuộc train: chưa nhãn1.895train/493val/494test. Nguồn đã có nhãn: MATH28,ViGSM8K30,ViMathQA29,VNHSGE26. Tổng351physicalrecords/117triples;30findings/25IDs gồm27kếthừa+3mới, không suy thành30dòng lỗi.

Đã kế thừa đúng các manual ledgers có sẵn và thêm hai quyết định parser gap có ID/question/response-file/record/text hashes, before/after và provenance file gốc:

- `vnhsge-MET_Math_IE_2022_50/local`: completed final ghi rõ A, automatic null → manual A/incorrect. Đạo hàm `4x(x²-4)u(u+10)` cho10giá trị nguyên m=-9,…,0, lựa chọnD. Không đổi goldD hoặc raw.
- `math-prealgebra-1135/flash`: completed final LaTeX ghi rõ63, automatic null → manual63/correct. Đổi24knocks→18knacks→63knicks. Không đổi gold/raw/parser.

Đây là assistant self-review, **không human/independent semantic review**. [Quyết định](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/current-decisions.json), [observations](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/assistant-observations.json), [manifest](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/reviewed-final/response-sources.json).

Giữ4unresolved unknown:3incompletecũ (`2019_48/flash`, `2019_38/local`, `math-precalculus-737/flash`) và `math-precalculus-284/local` trảvector chứa z khi câu hỏi cần scalarz. Không lấy response thiếu/lỗi/khôngchấm được làm model sai/nhãn3. Câu Ben income3000 giữ sourcegold; observations ghi cách hiểu1/3gross là thuế và giới hạn câu dịch thiếu danh từ thuế, chưa source/gold adjudication. Chưa chứng nhận chất lượng/accuracy toàn dataset hoặc heldout.

[Nhãn113](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/reviewed-final/labels.jsonl), SHA **`a4cf8819eee851d00c4286a8126b0f5fe6b9748275bbfce9b22f2b6e1fb10479`**. Manifest SHA`21944dcb0883e94ee009d92f2ed0a49b0ed804d2902ec5a8a7a2f49c5909e89e`.

## Kiểm chứng

[Actual audit](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/collection-final-audit.json) PASS:141DB/export/nativebodies khớp text/model/usage;106nhãn cũ×97fields giữ nguyên;118attempts/202HTTPcũ không đổi;95pins+141nativepins đạt, khôngduplicate tier/ID, group khôngcắt split. Shared/CLIlabels byteparity vàsummary/findingskhớp;CLIexit2INCOMPLETE đúng. HTTP/output/modeledUSD reservations đốisoát bằngDecimal, khôngrefund.

Usage mới:input4.754,visibleoutput4.572,reasoning11.757;khôngcộngtrùngreasoning. Public modeledcost **$0.00920313**, billed/hardwareunknown; cumulative reserved output481.280/modelled$3.33719552 là reservations, không phải hóa đơn. Remainingquota/resetunknown; Free evidence hết hạn14:57:11+07ngày08/12.

[Notebook47](../../../notebooks/47_label_collection_continuation.ipynb) final cleanRunAll **5code/0errors/10tables/2,032s**, networkdenied,kernelshutdown. [Saved-outputQA](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/notebook47-saved-output-qa.json) khớp10/10bảng;đủ24previewrows,2manualstatuses/95fullpins. [Visual](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/notebook47-visual-review.json):4panels đã xem (pins chia2ảnh đểđọc),khôngclipping. Initialeffective_correctfloat đãđổi boolean vàthêmeffective_pred;rerunoffline,traceinitialgiữriêng. Helperstatusđầu dùng sai cộtitem_id đãsửa;chỉread-only,khôngcanonicalmutation.

Runtime/config/tests giữhash; khônglặpruntimefullsuite sau chỉthu dữliệu/đổi view. Kếtquảfullsuitegầnnhất07/12 vẫn **1.384PASS/1legacyinventoryFAIL**, khôngbáogreen. Actual/saved-outputQAđợtnày doroot tựkiểm,khônggọi là independentQA.

## Tracking và Git

Templates đã checkpoint ngay tạipreflight,partial7/19responses,chunk/export,audit,notebookvàvisualfix;đãcậpnhậtprogress/next-steps/dashboard/week02,priorityweek03vàplancollector. R1rules/treeDONEscopedtrain70;R2/R3chờLABEL;tuần02vẫnPARTIAL,còn2.878IDschưathu+4unresolved. Nhiệmvụtiếptheo ở [next-steps](../../templates/next-steps.md), khôngbacklogriêng trongreport.

Filemới chính:Notebook47,report vàartifactrun;filechungthayđổi:docs/README,templatesREADME/progress/next-steps/week02/week03/collectorplan. Bảo toàn dirtytree trướcphiên,khôngstage/commit/push/merge. Documentation/link/hash/diff/readback cuối ghi trongverification khi hoàn tất.

**Kiểm cuối PASS:**17documentationtests;451protectedpaths=444giữhash+7docsđổiđúngscope,0missing;95checkpointpins+141nativepinsgiữnguyên;tracked/newfilediffcheckvàlink/readbackđạt. [Verification](../../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/verification.json). HEAD`5010090807d5d4afc2345b528464ef88dab3a6cd`;khôngGitmutation.
