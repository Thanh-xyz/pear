# Kế hoạch lấy và chuẩn bị dữ liệu

> **BẢN LƯU LỊCH SỬ:** giữ nội dung của tài liệu trước khi gom cấu trúc. Không cập nhật tiến độ tại đây; xem [tiến độ chung](../progress.md) và [nhiệm vụ hiện hành](../next-steps.md).

**Ngày lập:** 29/11/2026. **Trạng thái:** đã triển khai audit pandas + notebook (đợt 1), snapshot raw có revision/provenance (đợt 2); chuẩn hóa/sửa dữ liệu tiếp tục theo kế hoạch. Dataset hiện có chưa thay đổi. **GitHub:** giai đoạn này chỉ làm local.

## 1. Mục tiêu và kết luận hiện tại

Chuẩn bị bộ câu hỏi có gold đáng tin, tái tạo được và không trùng bài giữa các split để tạo nhãn routing, huấn luyện router và đánh giá chi phí/latency.

Hiện có **2.096 câu / 3 nguồn**, đủ số lượng để thử pipeline và chọn pilot sau khi xử lý lỗi đã biết. Chưa đạt điều kiện chốt thí nghiệm: có trùng xuyên split/gold mâu thuẫn, thiếu MATH và chưa có response/nhãn routing. Khoảng 3.000 là mục tiêu lấy mẫu của project, không phải ngưỡng bảo đảm chất lượng mô hình.

Báo cáo kiểm tra hiện trạng: [data_quality_2026-11-29.md](../../2026-11-29/reports/01-data-quality.md).

## 2. Lấy dữ liệu từ đâu

Các nguồn dưới đây là nguồn cấu hình trong `configs/data.yaml`. Đợt snapshot đã tải 4 nguồn/12 partition tại commit SHA, 24.753 dòng raw; license ViMathQA/VNHSGE vẫn unknown, ViGSM8K/MATH khai MIT. [Plan đợt nguồn](source-snapshots.md), [bằng chứng provenance](../notes/source-provenance.md), [báo cáo](../../2026-11-29/reports/205413-954326-source-snapshots.md). Các quota trong bảng vẫn là mục tiêu sau QA, không phải số raw đã tải.

| Nguồn | Dataset ID / cấu hình | Split gốc dự kiến | Mục tiêu sau QA | Vai trò |
|---|---|---|---:|---|
| ViMathQA | `vinhnq29/vietnamese-elementary-math` | `vimathqa_train_v1`, `vimathqa_test_v1` | 900 | Toán tiểu học, MCQ |
| ViGSM8K | `hllj/vi_gsm8k` | `train`, `test` | 1.000 | Bài toán lời văn, gold số |
| VNHSGE | `Elfsong/vnhsge-v`, `Mathematics` | `test` | Tất cả mẫu text hợp lệ; hiện có 196 | Toán THPT |
| MATH | `EleutherAI/hendrycks_math`, 7 chủ đề trong script hiện tại | `train`, level 2–5 | 900 bản dịch đạt QA | Bổ sung bài khó và gold LaTeX |

Nếu VNHSGE vẫn có 196 câu hợp lệ và các quota khác đủ thì tổng khoảng **2.996**, không ép đúng 3.000 bằng cách giữ câu lỗi. Các quota là mục tiêu, cần báo số đủ điều kiện thực tế sau QA.

**Cách lấy:** dùng `datasets`/Hugging Face để tải snapshot đã ghim commit revision; pandas dùng cho xử lý sau tải. Bổ sung trường provenance vào adapter, không chỉ ghi ID tự sinh rồi bỏ split gốc. Nếu một nguồn thiếu quota sau làm sạch, lấy thêm từ pool hợp lệ của chính nguồn; nếu vẫn thiếu thì báo thiếu, không sao chép câu hoặc thay nguồn âm thầm.

**Đầu ra mỗi nguồn:** snapshot gốc bất biến trong `data/raw/<source>/<revision>/`, cùng manifest ghi `hf_id`, config, revision, license/điều kiện sử dụng, split gốc, số dòng, thời điểm lấy UTC, đường dẫn/hash file và phiên bản thư viện. Giấy phép chưa rõ phải được ghi là chưa xác minh trước khi quyết định phát hành/chia sẻ dữ liệu.

## 3. Vai trò của pandas và định dạng dữ liệu

Môi trường hiện có pandas **2.3.3**; đã đọc thử dataset thành DataFrame **2.096 × 9**. Không cần thêm thư viện xử lý bảng chỉ cho giai đoạn này.

- `pd.read_json(..., lines=True, dtype=..., convert_dates=False)` để đọc JSONL, giữ ID/question/gold dưới dạng chuỗi.
- `isna`, điều kiện kiểm tra và bảng lỗi theo dòng để validate schema.
- `groupby`, `duplicated`, `crosstab` để tìm nhóm trùng/mâu thuẫn và thống kê theo nguồn/split.
- Merge với bảng quyết định sửa/loại theo ID và kiểm tra quan hệ một-một; tránh join làm tăng số dòng ngoài ý muốn.
- Xuất JSONL cuối cùng cho các script hiện tại; có thể lưu Parquet trung gian nếu cần, không đổi contract runner trong bước đầu.

Schema chuẩn dự kiến giữ các cột hiện có: `id`, `source`, `split`, `question`, `answer_type`, `gold`, `level`, `explanation`; bổ sung metadata như `raw_id`, `original_split`, `source_revision`, `choices`, `question_group_id`, `data_version`. Provenance đầy đủ có thể để ở sidecar manifest nếu cần giữ JSONL gọn.

Giữ thêm bản gốc (`question_raw`, `gold_raw`) trong bảng staging/trace. `level` chưa có phải để thiếu; không suy độ khó thật hoặc nhãn routing từ tên nguồn. Gold số được chuẩn hóa theo quy ước của từng nguồn, không ép float toàn cột hoặc lẫn dấu thập phân với phân cách hàng nghìn.

## 4. Pipeline và tiêu chí từng bước

| Bước | Thực hiện | Đầu ra | Điều kiện hoàn tất |
|---|---|---|---|
| A. Audit hiện trạng | Giữ nguyên dataset; đo schema, lỗi, trùng, phân bố và lấy mẫu rà soát | Báo cáo Markdown + JSON chi tiết | Có hash đầu vào và bằng chứng theo ID |
| B. Snapshot nguồn | Xác minh nguồn/schema/license; pin revision; tải và ghi manifest | `data/raw/` + manifest | Tải lại cùng revision được cùng snapshot/hash, hoặc giải thích rõ khác biệt |
| C. Chuẩn hóa | Adapter riêng từng nguồn trả DataFrame schema chuẩn | Bảng staging + trace | Không mất ID/gold/ký hiệu toán; lỗi parse được ghi riêng |
| D. Kiểm chất lượng | Quy tắc tự động + rà soát toán học; sửa có bằng chứng hoặc quarantine | Bảng quyết định + bảng đủ điều kiện | Không có lỗi nghiêm trọng đã biết trong tập được nhận |
| E. Khử trùng | Nhóm bản giống/tương đương, xử lý gold xung đột | Pool sạch + ánh xạ nhóm | Không chọn đại một gold khi nhóm còn mâu thuẫn |
| F. Lấy mẫu và chia split | Lấy quota từ pool sạch, chia theo nhóm và phân tầng | Dataset version + split manifest | 0 nhóm bài trùng xuyên split; có số lượng thực tế |
| G. Pilot | Chạy cùng danh sách ID trên các tầng; kiểm output và bộ chấm | Log pilot + báo cáo | Chất lượng và chi phí đủ rõ trước lượt chạy lớn |
| H. Tạo nhãn | Join response hợp lệ theo ID/data version | `labels.jsonl` versioned | Đủ response cho phạm vi thí nghiệm; lỗi/thiếu không bị gán thành sai |

Bước A đã có script tái chạy và notebook; bước B đã có snapshot/manifest/verify cùng reader pandas giữ nguyên raw fields và thêm locator. Bước C–H chưa triển khai đầy đủ; build/translate cũ chưa đọc snapshot mới. Notebook audit: [00_data_quality.ipynb](../../../notebooks/00_data_quality.ipynb); notebook nguồn: [00_source_snapshots.ipynb](../../../notebooks/00_source_snapshots.ipynb).

## 5. Kiểm chất lượng cụ thể

### Kiểm tự động trên toàn bộ dữ liệu

- Đủ trường bắt buộc, ID duy nhất, không có question/gold rỗng; kiểu đáp án hợp lệ.
- MCQ: tách lựa chọn thành cấu trúc nhãn/nội dung; nhãn không trùng và gold trỏ tới lựa chọn có thật. Câu hợp lệ 2–3 lựa chọn vẫn được giữ; không yêu cầu máy móc đủ A–D. Nhãn D lặp là lỗi cấu trúc.
- Gold số: parse được và bảo toàn giá trị; ca mơ hồ về locale đưa vào review. Parse được chưa chứng minh gold đúng với đề.
- Công thức/đơn vị: phát hiện gợi ý mất ký hiệu, ngoặc/LaTeX hỏng hoặc tham chiếu hình/bảng thiếu nội dung để rà soát, không tự sửa suy đoán.
- Giữ dấu toán học và chuỗi số trong khóa so khớp. Script dùng Unicode NFC và giữ hoa/thường/số mũ Unicode; không dùng NFKC/casefold cho toàn đề vì có thể làm mất khác biệt toán học. Chỉ bỏ câu dẫn cố định/khoảng trắng và quy dấu gạch tương đương; nhóm phát hiện vẫn cần review.
- Cùng stem nhưng khác lựa chọn chỉ là ứng viên rà soát. Không tự gộp các bài khác số, khác toán tử hay khác dữ kiện chỉ vì giống từ vựng.
- Thống kê mỗi nhóm trùng, split liên quan và gold. Cùng đề + cùng lựa chọn mà khác gold phải được giải quyết/quarantine.

### Rà soát nội dung

- Đã rà soát ban đầu 10 câu/nguồn hiện có, seed `20261129`, nguồn theo thứ tự `vimathqa`, `vigsm8k`, `vnhsge` (chi tiết trong báo cáo). Đây là rà soát toán học bởi trợ lý, chưa phải kiểm định độc lập bởi người.
- Đợt kế tiếp đề xuất nâng lên **100 câu mỗi nguồn** nếu nguồn có đủ; lấy theo source/split và mức rủi ro. Báo riêng mẫu ngẫu nhiên và mẫu được chọn do nghi lỗi; không trộn để suy ra tỉ lệ lỗi chung.
- Ghi kết quả riêng cho: đề đủ nghĩa, lựa chọn, gold, lời giải và ngôn ngữ/ký hiệu. Gold đúng nhưng lời giải sai vẫn là một loại lỗi cần báo cáo.
- Mỗi quyết định có `id`, hash nội dung trước sửa, loại lỗi, hành động, giá trị trước/sau, bằng chứng và phương pháp kiểm tra. Khi nội dung nguồn đổi, quyết định cũ phải dừng để xem lại.
- Bảng quyết định dự kiến ở `configs/data_corrections.jsonl`; đây là file sẽ viết ở giai đoạn triển khai, hiện chưa có. Không sửa trực tiếp dataset đầu ra làm mất khả năng tái tạo.

### Các lỗi phải ưu tiên xử lý

1. 11 nhóm trùng sau chuẩn hóa, trong đó 5 nhóm xuyên split; một nhóm có gold khác nhau.
2. `vimathqa-vimathqa_test_v1-4`: bài cày ruộng cho kết quả 9 (C), gold đang là D (13).
3. `vnhsge-MET_Math_IE_2022_48`: gold B (6) mâu thuẫn lời giải 7; ít nhất 7 giá trị a đã được kiểm tra thỏa điều kiện.
4. `vigsm8k-train-1264`: mật độ theo inch² trong đề mâu thuẫn cách tính/gold; cần đối chiếu nguồn trước khi sửa dịch hoặc loại.
5. `vimathqa-vimathqa_test_v1-1064`: mất dấu nhân và nhãn lựa chọn lẫn đề; `vnhsge-MET_Math_IE_2023_23`: nhãn D lặp.

## 6. MATH: bổ sung phần khó có kiểm soát

- Tải bản tiếng Anh/solution gốc đã pin revision; lọc level 2–5 và các bài phụ thuộc hình theo quy tắc được báo cáo.
- Lấy mục tiêu 225 câu mỗi level; kiểm tra phân bố 7 chủ đề và số đủ điều kiện trước khi dịch.
- Chỉ dịch đề, giữ nguyên dữ kiện, công thức và gold từ lời giải gốc. Lưu liên kết ID gốc, bản tiếng Anh, bản dịch, prompt/model/version, token/cost và trạng thái kiểm tra.
- Dịch thử 20 câu, rà soát trước khi chạy phần còn lại. Kiểm thêm 30 câu ngẫu nhiên theo checklist tuần 1; báo số lỗi quan sát và giới hạn mẫu, không suy ra bảo đảm chất lượng toàn bộ.
- Lỗi API, bản dịch rỗng, tự thêm lời giải hoặc thay dữ kiện chưa được nhận vào pool. Resume theo ID + revision + phiên bản prompt, tránh trộn bản dịch khác cấu hình.
- Có thể phát triển trên bản 3 nguồn đã làm sạch trong lúc chờ MATH. Báo cáo rõ phạm vi 3 nguồn và chưa kết luận cho nhóm MATH/đáp án biểu thức.

## 7. Chia split, đóng băng và sử dụng ở bước sau

- Chia **sau** khi xử lý các lỗi đã biết và nhóm trùng. Toàn bộ biến thể của cùng bài nằm cùng một split; phân tầng theo nguồn và MATH level khi có thể.
- Giữ mục tiêu 67/16,5/16,5; báo số nguyên thực tế và chênh lệch, không cắt nhóm để ép tỉ lệ.
- Lưu split gốc để phân biệt benchmark nội bộ với benchmark gốc của nguồn; không gọi điểm số trên split mới là điểm benchmark chính thức của nguồn.
- Bản hiện tại là provisional, chưa đóng băng. Tạo phiên bản riêng cho bộ 3 nguồn và bộ 4 nguồn; mỗi bản có danh sách ID, hash, seed, config, revision nguồn và lịch sử quyết định.
- Đóng băng test khi QA xong; dùng train/val để phát triển/tune. Kết quả xem test phải được ghi rõ, không dùng để điều chỉnh router rồi gọi là đánh giá cuối độc lập.
- Với khoảng 1.400 câu train hiện tại, có thể làm thử TF-IDF/embedding sau khi có nhãn; mức đủ thực tế phải xem phân bố nhãn và learning curve. Không cam kết chất lượng router/PhoBERT chỉ từ tổng số câu.
- Hiện chưa có response/nhãn routing. Cần response của từng tầng với `data_version`, prompt/model/config và gold version phù hợp; response lỗi/thiếu là chưa hoàn chỉnh, không tự gán nhãn 3 hoặc giả định Pro đúng.

## 8. Tiêu chí cho phép đi tiếp

| Mốc | Tiêu chí |
|---|---|
| Thử code pipeline | Có thể dùng dữ liệu hiện tại để kiểm I/O/report; không coi số đo là kết quả mô hình |
| Chạy pilot có báo cáo | Các ID pilot đã qua QA; không còn lỗi nghiêm trọng đã biết; cùng tập ID ở các tầng; mô hình/API hoạt động |
| Chạy API quy mô lớn | Snapshot/version/split đã chốt, trùng/gold xung đột đã xử lý, pilot và dự toán rõ |
| Train baseline router | Có nhãn hợp lệ trên train/val; báo phủ nhãn, phân bố lớp và chất lượng dữ liệu |
| Kết luận đủ 4 nguồn | Có MATH hợp lệ, có báo cáo theo từng nguồn/loại đáp án và tập test đã chốt |

Pilot 30 câu: bộ 3 nguồn chọn 10/nguồn; bộ 4 nguồn chọn 8/8/7/7 và ghi cụ thể nguồn được 8. Với yêu cầu `no_pred` ≤ 3%, 30 câu mỗi tầng phải đạt **0/30** không trích được đáp án. Báo riêng lỗi API, số response thành công và mẫu số của mọi tỉ lệ; kiểm 20 câu sai theo checklist trước khi chạy lớn.

## 9. Thứ tự triển khai và sản phẩm bàn giao

Đợt 1 đã triển khai; đợt 2 đã tải/verify nguồn và có reader raw pandas. Code chuẩn hóa/correction ở đợt 3–5 vẫn là **dự kiến, chưa triển khai**. Giữ số test từng lần chạy trong report riêng.

| Đợt | Công việc | File/code dự kiến | Bàn giao bắt buộc |
|---|---|---|---|
| 1 — đã xong | Audit pandas + notebook, chưa sửa dữ liệu | `scripts/audit_dataset.py`, `notebooks/00_data_quality.ipynb`, 41 test | Báo cáo + findings theo ID + hash; 2 biểu đồ; CLI/notebook đồng nhất |
| 2 — đã tải/verify raw | Snapshot/provenance và reader raw | `src/data_sources.py`, `scripts/fetch_data.py`, pin `configs/data.yaml`, notebook nguồn | 4 snapshot/12 partition, 24.753 dòng raw; chưa phải pool hợp lệ sau QA |
| 3 | Chuẩn hóa, validation, quyết định sửa/loại và nhóm trùng | `src/data_quality.py`, `configs/data_corrections.jsonl`, test | Bảng sạch/quarantine + báo cáo thay đổi |
| 4 | Build và chia theo nhóm | Nâng cấp `scripts/build_dataset.py`, test | Dataset version + split manifest + 0 leakage đã xác định |
| 5 | Bổ sung MATH, pilot và chốt phạm vi | Hoàn thiện script dịch/runner hiện có | Báo cáo QA dịch, pilot, chi phí/thời gian |

Không viết lại toàn bộ project; giữ các script hiện có và thay từng bước có kiểm tra. Khi một đợt chưa đạt tiêu chí, báo lý do và dữ liệu còn dùng được trong phạm vi nào.

## 10. Báo cáo bắt buộc sau mỗi đợt

Tuân theo [WORKFLOW](../../WORKFLOW.md); dùng `src.reporting.new_report_run` và mẫu ở `docs/templates/`.

Lưu `docs/YYYY-MM-DD/reports/HHMMSS-ffffff-<đợt>.md` và dữ liệu chi tiết dưới `data/` (không đưa dataset vào Git).

Mỗi báo cáo có:

1. Mục tiêu, phạm vi, trạng thái PASS/WARN/BLOCKED theo mốc cụ thể, phương pháp/giới hạn kiểm tra.
2. Phiên bản code/config, dataset, revision nguồn, hash trước/sau, thời gian UTC, seed và lệnh đã chạy.
3. Số đầu vào, giữ nguyên, đã sửa, loại trùng, quarantine, chưa được chọn do quota; tách theo nguồn và split.
4. Lỗi schema, nhãn lựa chọn, gold mâu thuẫn, trùng trong/xuyên split, công thức/hình/bản dịch; kèm ID và bằng chứng.
5. Mẫu rà soát: cách chọn, số mẫu từng nguồn, người/phương pháp kiểm, kết quả từng loại lỗi; không coi kiểm mẫu là kiểm hết.
6. Tiêu chí đã đạt/chưa đạt, việc còn chặn, tác động tới bước sau, file thay đổi và việc tiếp theo.

Đếm theo dòng duy nhất và trạng thái cuối cùng: `n_in = n_accepted + n_quarantined + n_removed` trước bước lấy quota; `n_eligible = n_selected + n_not_selected` ở bước lấy quota. Số dòng đã sửa nằm trong accepted, không cộng thêm. Một dòng có thể có nhiều findings, vì vậy tổng findings không nhất thiết bằng số dòng lỗi.

Không báo số câu "sạch" khi chỉ mới phát hiện lỗi. Mỗi lần chạy phải nói rõ dataset có được sửa hay vẫn giữ nguyên. Trạng thái Git/việc publish phải được nêu trong báo cáo bàn giao.

## Tài liệu kỹ thuật

- pandas JSONL/dtype: `https://pandas.pydata.org/docs/reference/api/pandas.read_json.html`
- Hugging Face load/revision: `https://huggingface.co/docs/datasets/loading`

Các API pandas được chọn đã thử với phiên bản 2.3.3 của môi trường; không mặc định nâng lên phiên bản mới chỉ vì tài liệu trực tuyến đã thay đổi.
