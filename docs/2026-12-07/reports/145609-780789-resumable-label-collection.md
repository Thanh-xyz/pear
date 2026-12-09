# Resumable collection: runner hoàn tất, nhãn70→79

- Task `LABEL-01/RESUMABLE-COLLECTION`, tuần02; run `145609-780789-resumable-label-collection`, 07/12/2026, Asia/Ho_Chi_Minh; tạo qua `src.reporting.new_report_run`.
- **DONE implementation + live acceptance**; mục tiêu `LABEL-01/FULL-DATASET` vẫn **PARTIAL_READY_TO_CONTINUE**.
- Đã thu/chấm/xuất thêm27 responses trên9 train IDs. **79/2.995 assigned,2.916 unknown**; phân bố nhãn0/1/2/3 =40/38/1/0. Dataset/gold/model/prompt không đổi.

## Thay đổi đã thực hiện

`src/collection_ledger.py` lưu SQLite intent/HTTP/output/modeled USD reservations trước network, atomic response+completion, lock và registry dùng chung. Reopen giữ counter và bỏ qua completed responses; POST không rõ kết quả bị chặn để đối soát. Registry cũng chặn newroot/newjobkey cho cùng dataset để tránh reset allocation.

`src/resumable_collection.py` dùng đúng ba native clients hiện hành, pin dataset/source/contract/runtime/profile, payload/model/cap và digest Ollama. Mọi physical HTTP được reserve trước gửi; no redirects/retries/fallback. 429 lưu UTCcooldown, missing/invalid reset giữ block; lỗi auth/model/usage/RAM/deadline dừng chunk. Supervisor kết thúc/reap worker khi cần. CLI `scripts.collect_labels` có prepare/status/run/export; `worker` cần ticket một lần từ parent supervisor. `src/next_run_launcher.py` phối hợp registry, chặn legacy packet replay cùng dataset. Giữ lỗi lịch sử train40 204/cap203; không reset old counters hoặc launch packet32.

Export giữ raw/SQLite/native bodies, tạo response manifest và labels snapshot bất biến qua shared builder. Raw đã có nhưng chưa chấm được phải review; không regenerate chỉ để né review. Notebook44 là view offline, không gọi model khi Run All.

## Kết quả thực chạy

| Scope | IDs | Responses | Physical HTTP | Wall time | Kết quả |
|---|---:|---:|---:|---:|---|
| Acceptance |1 train|3|6|7,768s|3 completed/valid, export71labels|
| Chunk tiếp |8 train|24|41|435,695s|24 completed/valid, export79labels|
| Tổng mới |9 train/9 whole groups|27|47|Hai process hữu hạn|47×HTTP200,0retry/error/429|

Cấu thành HTTP:27 POST generation +18 metadataGET +2 localtagsGET. Cloud interval nhỏ nhất:Flash60,00424s/Pro60,00454s. Output reserve92.160, cumulative modeled reserve$0,63903744; first modeled reserve$0,07100416 dưới cap$0,08, chunk8$0,56803328 dưới cap$0,64. Jobcaps:8.805 generation attempts/18.110 HTTP/500aux/30.136.320 output tokens/$209,12 modeled upper bound. Đây là caps và estimate theo context bound/giá công bố, không phải bill hoặc số tiền đã thu.

Actual usage mới:5.314 input,2.994 visible output +3.427 reasoning tokens; public modeled actual$0,00406622. BilledUSD/hardware cost và current daily remaining/reset quota vẫn unknown/null. Evidence Billing authenticated thể hiện Free/$0/CurrentPlan, Personal/Default Project lúc14:57:11+07:00 ngày07/12; không upgrade.

[Final audit](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/collection-final-audit.json) · [First receipt](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/live-first-cli.json) · [Second receipt](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/live-second-cli.json).

## Nhãn và review

[Snapshot nhãn2995rows](../../../data/responses/resumable-labels-v1/snapshots/cea26428b1304d70bb86f825b717873d/labels.jsonl) SHA256 `8bc142431a3caee00801d492eb68302fd8515b8045cda41e9d62a0bfcbf55ec3`; manifestSHA `9e38257744620069aebd17b81ad51cfdeeebda370d358324b0f1ba6ea203eec4`. Có237 effective responses =210cũ+27mới,79assigned. 70 nhãn cũ/6.790 fields giữ nguyên;21 inherited findings/17IDs,0 findings mới. Train coverage79/2.008; val493/test494 chưa có nhãn.

Coordinator đọc27finals/9câu và đối chiếu phép tính, ghi [observations theo ID/hash](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/new-response-observations.json). Trong9câu mới, Local đúng5/sai4, Flash/Pro đúng9; đây chỉ là phạm vi thu thập mới, không suy accuracy toàn bộ hoặc heldout. Không override gold/automatic grades. Review là assistant final-only có quan sát một số reasoning tails, không human/blind/independent semantic review. Mẫu hiển thị notebook mặc định `not_reviewed`; observations là artifact riêng.

Còn **2.916IDs/8.748 slots** =1.929train/493val/494test. Full-label goal chưa đạt. Hiện chưa bị provider rejection/cooldown/manual block; registry/pending queue sẵn để tiếp tục cùng job theo [next-steps](../../templates/next-steps.md). Không daemon/cron hoặc worker đang chạy sau checkpoint này.

## Kiểm chứng và giới hạn

- Targeted64PASS/4,69s; fullsuite **1.351PASS/17,11s**. Giữ trace first targeted58PASS/2fixtureFAIL và fullsuite đầu1.348PASS/3fixtureFAIL; sửa clock/RAM fixture và fake Response.close trước finalgreen. Không lặp fullsuite sau prose/notebook vì runtime source freeze giữ nguyên.
- Independent implementation QA134PASS/6,41s. Reviewer phát hiện1medium:localtags429 chưa persistcooldown; coordinator sửa atomicHTTPresult+cooldown/block, reviewer recheck CLOSED. [Implementation QA](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/qa-implementation.json).
- [Actual final QA](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/qa-final.json) PASS:36input/runtime+6implementationpins,27SQLite/native/export hashes, caps/processreap,9wholegroups,shared label byte parity và70oldrows giữ nguyên. Không independentsemanticclaim.
- [Notebook44](../../../notebooks/44_resumable_label_collection.ipynb): clean kernel5code/0errors/8tables/1,569s, saved counts1–5; shared data/hash assertions, network denied. Output79labels đã xem4Chrome renderpanels đủ27previewrows; kernel/localHTMLserver/tabs đã đóng. Lượt đầu71labels được thay bằng cleanrun79 sau khi có dữ liệu mới, không phải rerun vô cớ. [Execution](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/notebook-final-execution.json) · [Visual review](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/notebook-visual-review.json).
- Free evidence gắn tên org/project quan sát trong Billing, không attest API-keyorganization. Không suy TPM headers là TPD. UNCERTAIN cố ý bị chặn và cần đối soát thủ công từ body/HTTP/attempt; chưa có API tự chuyển thànhCOMPLETE.
- Giữ trace browser screenshot tabnền bị lỗi; switch_tab đã khắc phục và hoàn tất visual review. Không phải blocker collection.

## Templates và Git

Đã cập nhật dashboard/progress/next-steps/week02 ngay từng checkpoint test/QA/live, ghi rõ runnerDONE và full-labelPARTIAL. Plan có lệnh resume cùng canonical job và yêu cầu Free evidence còn hạn24h, không resetroot/counters. Indices báo cáo ngày/docs và planindex đã cập nhật. Các tuần01/03 không có mốc mới từ collector.

File chính:2modules mới, CLI mới,2testfiles mới, launcherwrapper, Notebook44, plan/report/tracking; bảo toàn các thay đổi R1/requirements/docs khác trước phiên. Chỉlocal, chưa stage/commit/push/merge. Kiểm hash/link/diff/readback cuối ghi trong [verification](../../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/verification.json).

Kiểm cuối: documentation17PASS/0.19s;204Markdown/47notebooks không link thiếu,114source/config/testpins không drift. Protected3.309paths:3.308 giữhash,1launcher thay đổi đúng scope,0missing. Giữ trace documentation16PASS/1link-orderFAIL ban đầu do verification.json chưa tạo; tạo file và recheck17PASS, không thay runtime hoặc rerun fullsuite. Prefixscan32file mới không phát hiện các prefixcredential đã biết; không phải chứng nhận mọi dạngsecret. GitHEAD5010090, indextrống.
