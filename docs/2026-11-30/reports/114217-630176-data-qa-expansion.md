# QA dữ liệu mở rộng — 114217-630176-data-qa-expansion

- Ngày thực thi:30/11/2026,Asia/Ho_Chi_Minh. Task DATA-02/03/04,coordinator tự thực hiện;không subagent.
- Tiếp nối [đợt dịch900](110020-728050-math-translation-continuation.md). Plan/progress/nhiệm vụ hiện hành ở [templates](../../templates/README.md); report này chỉ ghi việc đã chạy.
- Input `110020-728050-math-translation-continuation`,2.996 câu;dataset SHA `e51e308072b417183100725df85b0c4fac2cd142f2a4b62ee7d5ca55236a6983`.
- Output hiện hành **`114217-630176-data-qa-expansion-v2`**; [verify](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/version-verification.json),[review summary](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/review-summary.json).

## Phạm vi và cách kiểm

Mẫu120 mới:30 mỗi nguồn/10 mỗi split,seed20261130,một dòng mỗi nhóm,loại80 ID đã biết từ review/sample cũ. Sampling manifest pin input/hash và exclusion files;sample ban đầu giữ `not_reviewed`,verdict lưu riêng theo hash.90 câu VN được giải trước đối chiếu gold;30 MATH chỉ EN/VI,không review gold nguồn. Sau build,8 ID được chọn thay thế được rà riêng.2 ID46/46cm là targeted ngoài cả hai cohort. Không gộp các cohort để suy tỷ lệ lỗi toàn bộ.

| Cohort | Dòng | Accept | Accept/note | Fix | Quarantine | Findings/ID có findings |
|---|---:|---:|---:|---:|---:|---:|
| Phân tầng120 |120|100|4|14|2|21/19|
| Replacement8 |8|6|0|2|0|2/2|
| Targeted đơn vị cũ |2|0|0|0|2 giữ nguyên|Bằng chứng riêng,không cộng vào21|

Trong mẫu120:ViMathQA23/3/2/2;ViGSM8K24/0/6/0;VNHSGE24/0/6/0;MATH29/1/0/0 (thứ tự accept/note/fix/quarantine). Findings21 gồmERROR14/WARNING6/NOTE1. MATH30 không phát hiện lỗi dịch ngữ nghĩa;1 note distractor C/D lặp đã có trong EN,không đổ lỗi cho bản dịch.

[Sample manifest](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/sample-manifest.json) · [120 verdicts](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/qa-reviews.jsonl) · [21 findings](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/qa-findings.jsonl) · [8 replacement](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/replacement-qa-results.jsonl) · [targeted2](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/targeted-unit-group-review.jsonl).

## Sửa có bằng chứng và gate

Append98 quyết định:review80/fix16/quarantine2;registry37→127→135,hai prefix cũ giữ byte-for-byte.16 dòng sửa trong staging,10 dòng có trong selected cuối;không báo16 như thể tất cả thuộc dataset2996. Registry tổngfix35/fix_and_revalidate2/review92/quarantine6.

- ViMathQA:khôi phục513:36 và phân số36/60;replacement sửa thiếu1mm và kết luận16→4. Câu3944/3944cm² mơ hồ đơn vị được quarantine;C/D cùng52/11 cũng quarantine,không tạo distractor mới.
- ViGSM8K6 dòng:khôi phục tháng30ngày/đi-về/mỗi con gà,gấp3 và thuật ngữ/phần kết luận từ pinned source explanation. Không đổi gold để khớp dự đoán ban đầu.
- VNHSGE6 dòng:khôi phục công thức log,biếnz thay2,lỗiLaTeX/góc/tích phân và lời giải phức. Chỉ1 gold đổi: **`vnhsge-MET_Math_IE_2022_9`:D→C**,miền xác định củax^sqrt2 là(0,+∞),lời giải nguồn và choiceC khớp;rawD vẫn giữ.
- Hai ID1772/4567 cùng nhóm46/46cm tiếp tục quarantine;thiếu quy ước chấm đơn vị,không release theo cùng giá trị số.
- Trường hợp quy tròn6460 giữ goldA và note ngữ cảnh,không đổi sang dự đoánC. Hai tài liệu ngoài chỉ đọc được trích đoạn qua chỉ mục;PDF trực tiếp404/timeout. Giới hạn này lưu trong [reference check](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/rounding-reference-check.json). Các note ước lượng/giả định năng suất đều giữ rõ giới hạn.

Gate mới `gold_choice_text_nonunique`:so NFC/collapse whitespace giữa nội dung choice tại gold và các nhãn khác;không quy đổi số/đơn vị/biến/dấu. Scan toàn24.753 staging đầu có16 dòng (14eligible/2quarantine),1 trong selected. Cả16 quarantine sau gate;quarantine tổng823→838 gồm14 mới từ gate và1 câu đơn vị. Không chặn chỉ vì distractor sai lặp nhau. Correction đổi gold vẫn bị gate;release chỉ khi choices đã sửa hợp lệ/duy nhất. Quality version `snapshot-quality-v3`.

[Corrections delta](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/correction-registry-update.json) · [Replacement delta](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/replacement-registry-update.json) · [Duplicate-gold scan](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/duplicate-correct-choice-scan.json) · [Follow-up evidence queue](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/followup-review-queue.jsonl).

## Build/verify và tính bất biến

| Chỉ số | Kết quả đã đo |
|---|---|
| Selected |2.996:ViMathQA900/ViGSM8K1.000/VNHSGE196/MATH900|
| Train/val/test |2.008/493/495|
| Staging |24.753;eligible17.823/quarantine838/duplicate205/deferred5.887/excluded0|
| Findings toàn staging |8.748 findings/7.958 ID;không phải số câu sai toán|
| Group leakage |0 theo `nfc-case-sensitive-stem-option-values-v2`;1 nhóm gold mơ hồ còn quarantine|
| Translation |MATH900 content/hash giữ nguyên;225 mỗi level2–5;raw MATH còn5.887 deferred/713 quarantine|
| Review trong selected |94 assistant_reviewed/2.902 not_reviewed ở source-gold;MATH900 gold not_reviewed,translation900 assistant_reviewed|
| Semantic/routing |not_certified/0 nhãn|
| Dataset SHA |`c283933abcbd0a058974554302156cdd06f24a92de9831a151ec94b01cd865dd`|
| Manifest SHA |`53961f37a37b32d291672b421074836b1786c3405c08778691e82208e31bcc9a`|

Build đầu `114217-630176-data-qa-expansion` verifyPASS trong26,223giây. Rà8 replacement thấy2 lỗi explanation nên xuấtv2 riêng,build+verify26,574giây;không ghi đèv1. V1→V2 không đổi IDs/split/question/gold,chỉ2 explanation. So input cũ:8ID ra/8ID vào,451 ID chung chuyển split,8 ID chung đổi content;hai sửa explanation bổ sung nằm trong8 ID mới,không cộng vào cohort ID chung. Giữ quota không bảo đảm cùngsplit;thí nghiệm phải pin version/hash mới. [Delta ban đầu](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/selection-delta.json) và [delta v1→v2](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/post-replacement-version-delta.json).

Một assertion tích hợp ban đầu đòi dòng release cũ phải eligible đã dừng trước ghi;đọc lại thấy dòng ấy làduplicate sau dedup,nên sửa assertion,không sửa data để vượt kiểm. Sau buildv1,lỗi serialization bỏID khỏi sidecar replacement được khôi phục từ output đã verify,không replay append/build. Artifact lỗi được giữ nhãn invalid và không dùng review. [Assertion recovery](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/integration-check-failure.json) · [Sidecar recovery](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/integration-serialization-recovery.json).

## Notebook và kiểm chứng

[Notebook05](../../../notebooks/05_data_qa_review.ipynb):13cell/9code,clean kernel`.venv/bin/python`,RunAll4,506giây/0lỗi. Có kiểm sampling/hash/prefix/gate/selectiondelta/accounting/MATH bất biến;PNG4nguồn được xem,không clipping,nhãn/legend đọc được. SHA `17090ba7fa1caf854e624ac62c1efa8b1f56042ccb6f70451dd903d02e889337`. [Execution](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/notebook-visual-qa.json).

93 test adapter/quality PASS0,79giây,gồm9 regression mới. **331 test toàn suite PASS/2,09giây** (wall2,460giây). Không rerun suite sau khi chỉ sửa prose. Kiểm payload/hash của cảv1/v2 PASS,registry135 vàprefix37/127 giữ nguyên,143/148 baseline file không đổi và5 thay đổi đúng phạm vi. Kiểm54 Markdown file cùng Markdown notebook:408 link targets thấy,0 local link hỏng;git diff --check PASS. [Full tests](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/full-tests.log) · [Handoff checks](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks.json).

Kiểm bàn giao từng dừng ở assertion đếm ID chung đổi content kỳ vọng10,thực tế8:hai sửa explanation bổ sung thuộc ID mới2401/4849. Đã đọc lại membership,sửa thống kê/assertion rồi chỉ tiếp tục kiểm còn lại,không mutate dataset hoặc rerun test. [Failure preserved](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks-count-assertion-failure.json).

## File thay đổi và giới hạn

Hai module `src/data_adapters.py`/`src/data_quality.py`,hai test tương ứng,registry `configs/data_corrections.jsonl`,notebook05 và các view templates/README/report. Baseline148 file:data/code/config/test/notebook trước đợt;143 không đổi,5 thay đổi có chủ đích như trên. Raw/legacy/version cũ,translation bundle và notebook04 giữ nguyên;v1 cũng giữ nguyên sau xuấtv2. Kiểm hash cuối PASS;prefix registry vàraw/legacy/versions/translation bundle cũ được bảo toàn.

Toàn bộ thực hiện local;không stage/commit/push/merge. Branch`docs/data-pipeline-plan` đã dirty trước phiên,không reset/revert/clean. Không inference/Ollama/API call,không dùng key để dịch/QA;model phiên/usage/cost không đo được giữunknown/null. Reviewer độc lập/human0;assistant tự rà không thay thế kiểm độc lập. DATA-02/03 projectPARTIAL,không chứng nhận cảdataset từ mẫu120. Phần còn làm ở [next-steps](../../templates/next-steps.md),gồmgoldMATH900 cònnot_reviewed.
