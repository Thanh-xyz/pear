# Báo cáo: chuẩn hóa snapshot, correction và grouped split

- Ngày / múi giờ: 29/11/2026 / Asia/Ho_Chi_Minh; bắt đầu 21:48:58 +07. Run-id do `src.reporting.new_report_run` sinh: `214858-125207-snapshot-normalization`.
- Thời điểm export UTC: `2026-11-29T15:30:37.130564+00:00`; notebook chạy từ kernel sạch sau export.
- Trạng thái: **PASS pipeline offline, integrity/accounting và kiểm nhóm trong phạm vi khóa hiện tại; WARN chất lượng nội dung chưa chứng nhận toàn bộ**.
- Tiếp nối: [snapshot bốn nguồn](205413-954326-source-snapshots.md); [kế hoạch đợt này](../../templates/history/snapshot-normalization.md).
- Phạm vi đã được người dùng xác nhận: adapter pandas → correction có bằng chứng → trùng/xung đột → quota/grouped split → version riêng và notebook. Chỉ local, không chạy inference/dịch API.

## Đã làm và artifact

`source_curator` tạo adapter giữ mọi dòng nguồn và raw locator; `math_reviewer` đọc độc lập 8 ID có chủ đích; `data_engineer` triển khai correction/quality/build; `qa_reviewer` review và kiểm version độc lập; `notebook_analyst` dựng notebook, coordinator hoàn tất Run All/kiểm hình/tích hợp. Tối đa ba agent ngoài parent, không có writer trùng file.

- [Version mới](../../../data/processed/versions/214858-125207-snapshot-normalization/) gồm `staging`, `findings`, `corrections`, `quarantine`, `excluded`, `duplicates`, `groups`, `not_selected`, `dataset` JSONL, `summary.json`, `manifest.json`; tổng **100.282.277 byte / 11 file**. 10 payload được manifest liệt kê hash; hash manifest kiểm riêng.
- [Artifact đợt](../../../data/processed/audits/2026-11-29/214858-125207-snapshot-normalization/): baseline, adapter result ban đầu, quality result cuối, math review, verification và independent QA. `adapters-result.json` là mốc trước bổ sung numeric validator; code/hash cuối lấy từ version manifest và quality result.
- [Notebook đã chạy](../../../notebooks/01_snapshot_preparation.ipynb); [execution/verification/hình](../../../data/processed/audits/2026-11-29/214858-125207-snapshot-normalization/notebook/223537-730397-preparation-notebook/).
- [Quyết định tái áp dụng được](../../../configs/data_corrections.jsonl): ID/revision/content hash, before/after, lý do, bằng chứng và `assistant_math_review`. Hash không khớp, ID không biết/trùng hoặc before sai đều dừng.

Các file logic mới: `src/data_adapters.py`, `src/data_quality.py`; thay `scripts/build_dataset.py` bằng reader pinned offline/version export. `scripts/translate_math.py` chọn mẫu từ snapshot đã verify, giữ revision/hash nguồn và chỉ nạp client/key khi thực sự chạy dịch. Dùng chung numeric validator cho adapter và correction; không dùng bộ trích số từ response để xác nhận toàn bộ gold nguồn.

## Số liệu thực chạy

Staging giữ đủ **24.753 dòng** từ bốn revision trong config; ID/gold/raw ID dạng chuỗi, lưu raw question/gold/explanation/choices/level và file/hash/row locator. Chỉ NFC và chuẩn hóa định dạng có kiểm soát; không đổi hoa/thường của biến, toán tử, số mũ hoặc chọn gold bằng ký tự đầu tùy ý.

| Nguồn | Raw | Eligible | Quarantine | Duplicate | Deferred | Chọn |
|---|---:|---:|---:|---:|---:|---:|
| ViMathQA | 8.211 | 7.924 | 83 | 204 | 0 | 900 |
| ViGSM8K | 8.792 | 8.791 | 1 | 0 | 0 | 1.000 |
| VNHSGE | 250 | 195 | 55 | 0 | 0 | 195 |
| MATH tiếng Anh | 7.500 | 0 | 713 | 0 | 6.787 | 0 |
| Tổng | **24.753** | **16.910** | **852** | **204** | **6.787** | **2.095** |

Không có quyết định exclude vĩnh viễn. `16.910 eligible = 2.095 selected + 14.815 not_selected`; các bảng phụ là view/trace, không cộng lại vào staging. Cả 7.500 dòng MATH vẫn có `deferred_translation`, trong đó 713 đồng thời có blocker cấu trúc/hình nên trạng thái cuối là quarantine.

- **8.632 findings / 7.847 ID**, bao gồm 7.500 ghi chú chưa dịch và findings lịch sử/correction/dedup; không phải 8.632 câu sai hoặc tỷ lệ lỗi.
- **806 nhóm ứng viên trùng**, **204 bản sao chính xác** được bỏ khỏi pool bằng trace ID/hash/representative/before/evidence; raw và staging vẫn giữ. **15 nhóm / 30 dòng** có gold đáp án xung đột được quarantine trước quota.
- Khóa nhóm v2 dùng stem và tập nội dung lựa chọn, cho phép hoán vị nhãn/thứ tự; gold MCQ được đối chiếu bằng nội dung lựa chọn mà nhãn trỏ tới. Exact dedup vẫn yêu cầu đề render, lựa chọn có thứ tự và gold khớp chính xác. Không tự loại các nhóm chỉ giống sau chuẩn hóa.
- Seed **42**, quota đạt đúng 900/1.000/toàn bộ 195 VNHSGE eligible. Có **2.034 nhóm được chọn**, **0 nhóm phát hiện xuyên split**. Tỷ lệ là mục tiêu, số nguyên giữ nguyên nhóm.

| Nguồn | Train | Val | Test | Tổng |
|---|---:|---:|---:|---:|
| ViMathQA | 603 | 148 | 149 | 900 |
| ViGSM8K | 670 | 165 | 165 | 1.000 |
| VNHSGE | 131 | 32 | 32 | 195 |
| Tổng | **1.404** | **345** | **346** | **2.095** |

## Correction và phạm vi review

Rà có chủ đích **8 ID**, không phải mẫu ngẫu nhiên: **5 fix**, **2 unresolved → quarantine**, 1 bản trùng liên quan có gold đúng và không sửa. Cả 7 quyết định ghi `assistant_reviewed`, chưa có human review.

| ID | Quyết định có bằng chứng |
|---|---|
| `vimathqa-vimathqa_test_v1-4` | Gold D → C và nhãn lời giải D → C: 5 thửa/10 giờ, 18 giờ được 9 thửa. |
| `vnhsge-MET_Math_IE_2022_48` | Gold B → D, thay lời giải bằng chứng minh đơn điệu/bất đẳng thức cho đúng 7 giá trị a từ −3 đến 3; kiểm hữu tỉ độc lập hỗ trợ. |
| `vigsm8k-train-7178` | Sửa lời giải 1152/1536 = 0,5 → 0,75; gold 1 giữ nguyên. |
| `vnhsge-MET_Math_IE_2023_23` | Loại dòng lựa chọn D lặp đúng nội dung; giữ gold C. **Vẫn quarantine cấu trúc**, chưa tự mở lại sau fix. |
| `vnhsge-MET_Math_IE_2023_42` | Sửa lời giải mất bình phương và bổ sung chứng minh hai cực trị đạt được; gold C = 14 giữ nguyên. |
| `vigsm8k-train-1264` | Quarantine: mật độ diện tích trong đề dẫn tới 25.200, nhưng gold 2.520.000 dùng mật độ theo từng chiều; chưa đủ chứng cứ chọn sửa đề hay gold. |
| `vimathqa-vimathqa_test_v1-1064` | Quarantine: thiếu toán tử và nhãn D tràn vào stem; không đoán bản phục hồi. |

Staging có **24.746 not_reviewed / 7 assistant_reviewed**. Dataset được chọn có **2.093 not_reviewed / 2 assistant_reviewed**; việc được chọn hoặc qua schema không nâng trạng thái review. Không suy chất lượng toàn bộ từ 8 mẫu nghi lỗi.

## Hash và kiểm chứng

- Dataset mới SHA-256: `d4e5934dcf8474a1270fd833060555ce2ec87f8133757ba51a913296e9512c7f`.
- Manifest mới SHA-256: `e6bc1453e4164040eaf27bc64f43e4ddbb633ef794836dd8b051bfa2ba584b94`.
- Adapter cuối: `81364c65004ac1bb2a8afea28ff5c28fce22940da45d9a7d25eb5b524faddfc5`; quality cuối: `c9c0722b54133756499e0b24b5ffb9a955f710dc799fae0a9ae965f58f5fd3ff`. Code/config/source manifest/correction hash được ghi trong export manifest.
- Dataset legacy **2.096 câu** giữ SHA-256 `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`; **28 raw file hash trước/sau không đổi**.
- `.venv/bin/python -m pytest -q`: **258 passed / 1,85 giây** (82 test mới của đợt: 44 adapter, 32 quality, 4 CLI, 2 translation sampling). Test fixture kiểm stale correction, bảo toàn input, case/Unicode, deterministic selection, hoán vị lựa chọn, quota/split, export race/no-overwrite và verifier phát hiện tamper. Test pass không chứng minh gold đúng.
- CLI thực chạy `.venv/bin/python -m scripts.build_dataset --version 214858-125207-snapshot-normalization`: PASS. Export atomic exclusive; không ghi đè dataset cũ hoặc version đã tồn tại. `verify_dataset_version` kiểm 10 file, mọi content/group hash, subset/accounting/trace và split: PASS.
- QA độc lập kiểm size/hash của 10 file; **toàn bộ 24.753 dòng** đối chiếu hash, raw locator và trường raw với snapshot; 7 correction before/after/evidence/revision; nhóm lại độc lập và 28 baseline raw hash: PASS. Hai regression về hoán vị lựa chọn gây leakage và gold chứa văn bản bị nhận nhầm là số đã được sửa/kiểm lại trước export.
- Notebook **25 cell / 12 code / 2 hình**, kernel sạch `.venv/bin/python`, Run All **13,640 giây**, **0 lỗi**; output đã lưu. Hai PNG đã xem trực tiếp, nhãn/trục/legend đọc được, không clipping. 6 mẫu hiển thị đều `not_reviewed`; raw/bundle/code/legacy hash không đổi. Notebook SHA-256 `f097dfb44dc5cc289b0c8773b187b74c32ed0f21e804551e9f3ebad6befbe246`.
- `translate_math --dry-run`: chọn **900 câu** pinned, không tải HF hoặc gọi API; ước tính thô 150.614 input / 49.716 output token, **không phải usage thực**, chi phí `unknown` vì giá chưa xác minh.
- `git diff --check` PASS; kiểm 134 link local trong 32 tài liệu thực tế, không có target thiếu. Template được kiểm theo ngữ cảnh file sinh ra (`progress.md` là placeholder tương đối), không coi là tài liệu ngày đã tạo. Kết quả lưu `handoff-checks.json` trong artifact đợt.

## Giới hạn, bước tiếp theo và Git

Chưa chứng nhận đúng toán/gold toàn bộ; khóa nhóm chưa bao phủ mọi paraphrase hoặc biến đổi ký hiệu tương đương. 852 quarantine và 15 nhóm xung đột cần tiếp tục review theo ID/hash, không tự gán gold. Giấy phép ViMathQA/VNHSGE vẫn unknown theo snapshot trước; ViGSM8K/MATH card khai MIT chưa thay kiểm pháp lý đầy đủ.

Chưa dịch MATH, chưa tích hợp chấp nhận bản dịch vào version tiếng Việt, chưa chạy pilot/benchmark hoặc tạo nhãn routing. Bước translation sampling đã pin, còn client/resume là đường chạy live chưa kiểm trong đợt này. `paths.processed`/runner mặc định vẫn chỉ bản legacy; khi chọn version cho pilot phải truyền đường dẫn và tách log response theo version/hash trước khi chạy.

Ưu tiên kế tiếp: rà 15 nhóm xung đột và mẫu theo từng nguồn trên version mới; quyết định release quarantine bằng kiểm cấu trúc + nội dung có bằng chứng; thiết kế kiểm bản dịch/response gắn version rồi dịch thử 20 câu khi thực hiện đợt API. Chỉ sau QA nội dung/pilot mới chốt benchmark/nhãn.

File thay đổi của đợt: hai module mới, hai CLI build/translate, bốn file test mới, correction JSONL, comments config, README, notebook mới, plan/report/index/progress/next steps; raw và dữ liệu legacy giữ nguyên. Nhánh `docs/data-pipeline-plan` còn nhiều thay đổi có sẵn được bảo toàn; toàn bộ đợt này **local, chưa stage/commit/push/merge**. Dữ liệu/artifact nằm trong vùng Git ignore; tái tạo từ snapshots/config/decisions.
