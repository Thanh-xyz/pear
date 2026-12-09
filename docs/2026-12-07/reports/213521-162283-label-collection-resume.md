# LABEL-01/FULL-DATASET — đối soát và tiếp tục collection

- Run: `213521-162283-label-collection-resume`, ngày07/12/2026, múi giờ `Asia/Ho_Chi_Minh`.
- Task: `LABEL-01/FULL-DATASET/CONTINUATION`, tuần02; LABEL trước R2/R3.
- Kết quả: **99/2.995 nhãn, 2.896 unknown; PARTIAL / BLOCKED_PRE_GENERATION_METADATA_TRANSPORT**. FullLABEL chưa DONE.
- Theo dõi chung: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [plan](../../templates/plans/resumable-label-collection.md).

## Đối soát trạng thái đầu phiên

Ledger thật có75 completed responses/129 HTTP reservations/8.700 pending slots, không worker còn chạy hoặc uncertain/reserved/manual block. Checkpoint51 responses/90HTTP chưa theo kịp kết quả cuối phiên trước. Đã phục hồi export từ SQLite mà không gọi lại model:91 assigned/2.904 unknown,26 findings. Áp lại hai source ledgers geometry741 và thêm một explicit review cho `vigsm8k-train-2963/local` đưa baseline lên93 nhãn.

Dataset V2 có2.995 IDs/2.932 nhóm, seed42, SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`. Cả23 input pins +13 runtime pins khớp. Free evidence14:57:11+07:00 ngày07/12 còn trong24h và đúng hash khi chạy; đây không phải chứng minh exact remaining quota hoặc billing. [Context](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/context.json), [export phục hồi](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/recovered-export.json).

## Chunk đã thực chạy

Chạy đúng CLI `scripts.collect_labels run`, cùng canonical job `data/responses/resumable-labels-v1`, `--max-ids 8 --deadline-seconds 1800`; giữ model/prompt/config,1RPM/cloud model và cumulative caps. Chunk`625a1ee9ad114a2db59e2e65a55cefae`, supervisor`35bdfb0ea17f46349de89abf96749e38`,334,063s, returncode2, worker đã reap, không restart tự động.

| Phạm vi | Kết quả |
|---|---|
| Phiên này |19 responses mới/7 IDs:6 triples+1 Local |
| HTTP phiên này |33 reservations:32 status200+1 metadataGET không có response |
| Canonical job |94 completed responses/162 HTTP reservations;32 IDs có ít nhất1 response |
| Slots còn lại |8.680 pending+1 blocked; không reserved/uncertain |
| Nhãn cuối |99 assigned trên97 nhóm;2.896 unknown;0/1/2/3=50/48/1/0 |
| Split đã có nhãn |99 train; còn1.909train/493val/494test chưa có nhãn |
| Findings |26 trên21 IDs:21 kế thừa/17IDs +5 collection/4IDs; chunk mới0 |

[CLI receipt](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/chunk-001-cli.json), [reviewed snapshot](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/reviewed-final/snapshot.json), [labels.jsonl](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/reviewed-final/labels.jsonl), [coverage theo nguồn/split](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/reviewed-final/coverage.csv).

## Block đã quan sát

Attempt`3e144be3e0d04b7898cf11e0fe71f6f8`, slot`vimathqa-vimathqa_test_v1-880/flash`, chỉ có HTTP162 metadataGET `/openai/v1/models`, statusnull, **0 generationPOST**. Runner ghi `client_or_transport_error`, không lưu exception detail, nên chưa xác định được lỗi mạng cụ thể. Không quan sát429/quota rejection; không suy từ lỗi này rằng user hết quota. Giữ manual block/counters/history; không tự gửi lại completed response hoặc sửa SQLite/immutable plan để bỏ guard. [Stop evidence](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/stop-evidence.json).

## Review và ý nghĩa của nhãn

Hai decisions geometry741 từ phiên trước được áp bằng đúng source/hash: Local6π sai, Flash81π/32 đúng. Decision mới `vigsm8k-train-2963/local`: final hoàn tất “Bảy tuổi.” nghĩa7; câu hỏi cho Kate29 hiện tại,32 sau3năm, Tully64 sau3năm/61 hiện tại/60 năm trước. Vì7≠60 nên manual_correct=false; automatic_pred/correct vẫnnull. Ba decisions có provenance nguồn, response/file/text/question hashes, không sửa gold/raw/parser. Đây là assistant review, **không phải human hoặc independent semantic review**.

Hai incomplete `vnhsge-MET_Math_IE_2019_48/flash` và `vnhsge-MET_Math_IE_2019_38/local` giữ unknown, không adjudicate hoặc tự tái sinh. 8.681 slots chưa thu được phân biệt với2 response đã thu nhưng incomplete. [Queue](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/unresolved-responses.json).

Đã đọc19 finals/7 câu và lưu [assistant observations theo ID/hash](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/question-review-observations.json). Một số finals đúng nhưng giải thích có lỗi: Local ví dụ chia10^6, Pro lập luận bất đẳng thức ở algebra467. Không đổi final-answer grade để chấm thay explanation; không suy chất lượng toàn bộ từ mẫu nhỏ. Preview notebook mặc định `not_reviewed`.

## Usage và chi phí

Phiên này:3.582 input tokens,1.952 visible output tokens+2.924 reasoning tokens. Public modeled USD mới **$0.00291166**; cumulative job **$0.01871408**. BilledUSD và hardwareUSD vẫnunknown/null. Cumulative reservation318.464 output tokens và modeled **$2.20112896** là upper-bound reservations, không phải hóa đơn. [Usage](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/usage.json).

## Kiểm chứng thực chạy

- Independent actual QA:94/94 DB/export/native unique records, hashes/model/text/usage/finish khớp;41 pins đạt.79 nhãn cũ/7.663 fields giữ nguyên, gồm70/6.790 fields gốc. Cloud intervals tối thiểu Flash60,004708s/Pro60,004839s. Shared raw/reviewed labels byte parity và summary/findings parity đạt. [QA actual](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/qa-actual.json).
- [Notebook45](../../../notebooks/45_full_label_collection_continuation.ipynb) final clean RunAll từ `.venv`:5code/0errors/9tables/1,321s, network denied và kernel shutdown. Bản đầu2,468s giữ trace riêng; chạy lại để phân biệt cumulative94/current19 và thêm cảnh báo manual block. [Execution](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/notebook-final-execution.json).
- Đã xem4 rendered panels đủ9 tables; số99/2.896,19 previews,2 incomplete và41pins đọc được, không clipping/overlap trong panels đã kiểm. [Visual review](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/notebook-visual-review.json).
- Offline CLI labels byte parity + shared summary/findings parity đạt; exit2INCOMPLETE đúng. Lần driver đầu thiếu `--allow-incomplete`, guard từ chối trước khi ghi; đã lưu trace và chạy lại đúng flag, không model/API. [CLI parity](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/cli-parity.json).
- Independent saved-output QA **9/9 bảng PASS**: final notebook hash ổn định, preview19/19 `not_reviewed`,41pins và cảnh báo manual-block đúng. [QA notebook](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/qa-notebook-final.json). Ghi chú LOW không chặn: bảnHTML chỉ chứa bảng nên thiếu Markdown/streams; đã giữ bản đó và bổ sung [full output HTML](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/notebook45-full-output.html) bảo toàn Markdown dạng preformatted text/stream, xem thêm panel cảnh báo; [closeout](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/render-note-closeout.json). Không cần rerun notebook.
- Documentation **17 PASS/0,23s** qua `.venv/bin/python -m pytest -q tests/test_documentation_layout.py`. Lệnh console-script `.venv/bin/pytest` ban đầu có shebang trỏ workspace cũ nên không khởi chạy; giữ [trace](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/documentation-tests-initial.txt), không sửa môi trường/dependency. [Kết quả17tests](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/documentation-tests.txt).
- Kiểm read-only208Markdown/48notebooks không link thiếu;391 protected paths có382 giữ nguyên hash+9 thay đổi đúng scope,0missing/unexpected;41pins và `git diff --check` đạt. [Verification](../../../data/processed/audits/2026-12-07/213521-162283-label-collection-resume/verification.json). Không rerun fullsuite model/runtime vì source/config không thay đổi;1.351tests là bằng chứng đợt triển khai trước, không phải test mới phiên này.

Label SHA256 cuối: `079e53741f3298d72d47fee657223ad8473f720e37933676091065522d3eaae3`; manifest SHA256: `4b0cfa1fac9f315b889f8fe9bf8d7bcf87f50f4f6807ee360658468b28d79e69`.

## Checkpoint templates và Git

Đã cập nhật ngay progress/next-steps/dashboard/tuần02 qua các mốc recovery, review, live block, Notebook và independentQA; tuần03 giữ ưu tiên LABEL trướcR2/R3. Plan đã ghi yêu cầu durable reconciliation trước resume; task tiếp chỉ nằm trong templates. R1 rules/tree đã DONE scoped train70 từ trước, không fit/tune/heldout mới.

File chủ động thay đổi trong phiên:Notebook45; docs/templates/{README,progress,next-steps}.md, weeks/week02.md vàweek03.md, plans/resumable-label-collection.md; docs/README.md, chỉ mục ngày và report này. Dữ liệu sinh mới nằm trong artifact run/canonical job. Git `main` tại`5010090`, dirty tree có sẵn được bảo toàn; chỉlocal, không stage/commit/push/merge. Worker/kernel đã kết thúc, không daemon/cron hoặc lời hứa tự chạy sau phiên.
