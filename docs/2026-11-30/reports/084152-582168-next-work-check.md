# Báo cáo: kiểm bước tiếp theo — gold và chuẩn bị dịch MATH

- Ngày địa phương: 2026-11-30, Asia/Ho_Chi_Minh; UTC ghi trong evidence; run-id `084152-582168-next-work-check` do `src.reporting.new_report_run` sinh.
- Mục tiêu/phạm vi: xác nhận ưu tiên tiếp nối từ bàn giao, đối chiếu artifact/code bằng kiểm local read-only và dry-run; cập nhật tài liệu ngày mới.
- Trạng thái: **PASS kiểm integrity/count và xác nhận thứ tự công việc; WARN review nội dung và pipeline chấp nhận bản dịch còn chưa làm**.
- Kế hoạch hiện hành: [next steps](../../templates/next-steps.md). Tiếp nối [bàn giao normalization ngày 29/11](../../2026-11-29/reports/214858-125207-snapshot-normalization.md).
- Đầu vào: version `214858-125207-snapshot-normalization`; code/config còn local trên `docs/data-pipeline-plan`, không thay logic trong phiên này.

## Kết quả và artifact

Đúng ưu tiên là rà **15 nhóm ứng viên xung đột gold / 30 dòng**, rồi chuẩn bị batch dịch thử MATH và hợp đồng bản dịch. Tất cả 30 dòng thuộc **ViMathQA**, vẫn `quarantine`, `not_reviewed`, `selected=false`. Đây là cờ cần rà, chưa phải kết luận 15 nhóm sai đáp án; phải kiểm cùng nghĩa đề, nội dung lựa chọn, đơn vị và cấu trúc trước khi quyết định.

[Evidence JSON](../../../data/processed/audits/2026-11-30/084152-582168-next-work-check/evidence.json) lưu full group ID, từng ID/revision/content hash, kết quả verifier/dry-run và hash trước/sau. Không tạo quyết định gold hoặc sửa dữ liệu/correction. Chưa thực hiện review toán học mới.

| Mục | Kết quả đã kiểm phiên này |
|---|---|
| Staging | 24.753 dòng; verifier kiểm mọi row hash/type/group và accounting |
| Dataset mới | 2.095 câu: ViMathQA 900, ViGSM8K 1.000, VNHSGE 195 |
| Split | train/val/test 1.404 / 345 / 346; 0 nhóm phát hiện xuyên split theo khóa hiện tại |
| Trạng thái staging | eligible 16.910, quarantine 852, duplicate 204, deferred 6.787, excluded 0 |
| Findings / ID có finding | 8.632 / 7.847; không coi là số câu sai |
| Review dataset đã chọn | 2.093 `not_reviewed`, 2 `assistant_reviewed` |
| Conflict | 15 nhóm / 30 dòng ViMathQA; 30 `not_reviewed`; không dòng nào được chọn |
| MATH raw | 7.500 tiếng Anh; 6.787 deferred, 713 quarantine; chưa dịch |
| Mẫu MATH | 900 ID, seed 42; level 2/3/4/5 mỗi loại 225; đủ 7 chủ đề |
| Đầu ra dịch | Chưa có `data/interim/math_vi.jsonl` |
| API/inference/pilot phiên này | Không gọi; cost thực không đo, giữ unknown/null |

## Chuẩn bị MATH còn thiếu

1. **Chọn 20 câu đại diện trước smoke test.** Trên output trống hiện tại, `--limit 20` lấy 20 dòng đầu: cả 20 thuộc level 2, chỉ 5/7 chủ đề (algebra 9, intermediate algebra 2, geometry 3, precalculus 4, prealgebra 2). Chưa sửa sampler/CLI trong phiên này. Mẫu đầy đủ 900 vẫn cân bằng level; đây là hạn chế của batch 20 dòng đầu.
2. **Chốt workflow review/accept/reject bản dịch.** Giữ LaTeX, số, biến, điều kiện bài; ràng buộc source revision/content/manifest hash. Bổ sung metadata version/prompt/model, response/usage/latency/cost và test resume cần thiết khi triển khai. Source provenance đã có trong sampler và kiểm resume hiện tại; chưa kiểm đường live/resume trong phiên này.
3. **Tích hợp bản dịch đã duyệt vào build version mới.** Build hiện chỉ chọn ba nguồn tiếng Việt và giữ MATH English ở staging. Không coi có file dịch là đã nhập MATH thành công. Có thể chuẩn bị offline độc lập với nhóm gold khó còn quarantine.
4. Khi thực hiện đợt API: dịch thử 20 → review từng câu → đạt QA mới mở rộng khoảng 900, kiểm thêm 30 và ghi lỗi/mẫu số → build bốn nguồn/verify/notebook.
5. Trước pilot: runner vẫn mặc định legacy và dùng output chung `data/responses/<tier>.jsonl`, resume theo ID; cần ràng buộc dataset version/hash và tách log. Inference ba tầng/giá/quota/Ollama chưa kiểm lại. Chưa có response ở ba đường mặc định local/flash/pro tại thời điểm kiểm.

## Danh sách nhóm cần rà

Bảng này là hàng đợi **chưa review**; chữ cái gold là nhãn hiện có, không phải đáp án được xác nhận. Group ID đầy đủ và hash từng dòng nằm trong evidence.

| STT | Group prefix | ID | Gold label hiện có |
|---|---|---|---|
| 1 | `18306562c960` | `vimathqa-vimathqa_train_v1-3898` / `vimathqa-vimathqa_train_v1-6552` | A / B |
| 2 | `2593bcd40447` | `vimathqa-vimathqa_train_v1-2172` / `vimathqa-vimathqa_train_v1-3622` | A / C |
| 3 | `2d6666e0eb37` | `vimathqa-vimathqa_train_v1-5892` / `vimathqa-vimathqa_train_v1-631` | A / D |
| 4 | `34d62eea4b30` | `vimathqa-vimathqa_train_v1-1598` / `vimathqa-vimathqa_train_v1-496` | A / D |
| 5 | `360faa5e28fe` | `vimathqa-vimathqa_test_v1-825` / `vimathqa-vimathqa_train_v1-5116` | A / B |
| 6 | `56a875d90e8d` | `vimathqa-vimathqa_train_v1-1295` / `vimathqa-vimathqa_train_v1-3103` | C / D |
| 7 | `5b4b79c0bd5f` | `vimathqa-vimathqa_train_v1-2282` / `vimathqa-vimathqa_train_v1-4180` | A / B |
| 8 | `68dc27de373a` | `vimathqa-vimathqa_train_v1-1197` / `vimathqa-vimathqa_train_v1-1756` | A / B |
| 9 | `728ad5b3319b` | `vimathqa-vimathqa_test_v1-26` / `vimathqa-vimathqa_train_v1-6689` | A / D |
| 10 | `7c8939ab1775` | `vimathqa-vimathqa_train_v1-2713` / `vimathqa-vimathqa_train_v1-6269` | C |
| 11 | `7f7256ae047f` | `vimathqa-vimathqa_train_v1-1432` / `vimathqa-vimathqa_train_v1-517` | A / B |
| 12 | `806254671688` | `vimathqa-vimathqa_train_v1-3665` / `vimathqa-vimathqa_train_v1-6271` | A / C |
| 13 | `aeffb2845116` | `vimathqa-vimathqa_train_v1-1772` / `vimathqa-vimathqa_train_v1-4567` | D |
| 14 | `b8f73b5f3a36` | `vimathqa-vimathqa_test_v1-260` / `vimathqa-vimathqa_test_v1-725` | A / C |
| 15 | `c542be25e699` | `vimathqa-vimathqa_train_v1-305` / `vimathqa-vimathqa_train_v1-5524` | A / B |

## Kiểm chứng mới và hash

- `.venv/bin/python`: chạy `verify_dataset_version` read-only, **PASS 10 payload / 24.753 staging rows**, 0 leakage phát hiện; semantic quality vẫn `not_certified`.
- `verify_snapshot` bốn nguồn theo revision/config pinned: đều PASS; không tải lại nguồn hoặc dùng key.
- `.venv/bin/python -m scripts.translate_math --dry-run`: exit 0, mẫu 900/đã dịch 0/cần dịch 900; ước tính thô 150.614 input và 49.716 output token, **không phải usage thực**, giá unknown.
- `.venv/bin/python -m scripts.translate_math --dry-run --limit 20`: exit 0, cần dịch 20; ước tính thô 3.196 input và 929 output token. Đây là batch level 2 đã nêu, không phải mẫu đại diện được duyệt.
- **44 file được hash trước/sau không đổi:** 28 raw + 11 file version + legacy + correction/config + hai CLI translate/run_models.
- Dataset mới SHA-256: `d4e5934dcf8474a1270fd833060555ce2ec87f8133757ba51a913296e9512c7f`; manifest: `e6bc1453e4164040eaf27bc64f43e4ddbb633ef794836dd8b051bfa2ba584b94`.
- Legacy SHA-256: `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.
- `python` không có trong PATH ở lượt đọc đầu; chuyển đúng sang `.venv/bin/python`, các lượt kiểm sau hoàn thành.
- Không chạy lại pytest/notebook vì chỉ cập nhật tài liệu. **258 test pass và notebook 25 cell/2 hình Run All sạch là kết quả lịch sử ngày 29/11**, không ghi là lượt chạy mới.
- Kiểm 26 link local trong 5 tài liệu cập nhật: không có target thiếu; `git diff --check` PASS, kiểm whitespace file mới PASS. Hash 44 file được kiểm lại sau khi ghi tài liệu vẫn khớp baseline.

## Giới hạn, file thay đổi và bước tiếp

Integrity/group key không chứng minh toàn bộ gold đúng hoặc phát hiện mọi paraphrase. Chưa rà nội dung 15 nhóm, chưa thay correction/release quarantine, chưa tạo batch đại diện mới, chưa sửa code, dịch thật, nhập bản dịch, pilot, benchmark hay nhãn routing. Giá/quota/key/inference chưa xác minh lại.

Thay đổi phiên này: `docs/README.md`, `docs/2026-11-30/README.md`, `docs/2026-11-30/progress.md`, `docs/2026-11-30/plans/next-steps.md`, report này; artifact evidence nằm trong data ignore. Ngày 29/11 giữ nguyên làm lịch sử.

Bước thực thi kế tiếp: rà 15 nhóm theo ID/hash, ghi kết luận có bằng chứng và giữ quarantine khi chưa rõ; tiếp đó chốt cơ chế release cùng chuẩn bị batch MATH 20 câu đại diện/acceptance. Nhánh `docs/data-pipeline-plan` có nhiều thay đổi từ trước; bảo toàn toàn bộ. Phiên này chỉ local, không stage/commit/push/merge.
