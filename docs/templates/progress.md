# Tiến độ project — cập nhật liên tục

**Cập nhật ngay khi có kết quả mới**, gồm PARTIAL/FAIL/BLOCKED; coordinator là writer của bảng chung. Đây là tiến độ hiện hành, không chuyển sang thư mục ngày.

**Báo cáo kết quả mới nhất:** [134215-339462-math-gold-review](../2026-11-30/reports/134215-339462-math-gold-review.md).

## Trạng thái tuần

| Tuần | Lịch dự kiến | Trạng thái thực tế | Còn thiếu chính |
|---|---|---|---|
| [01](weeks/week01.md) | 23/11–29/11/2026 | PARTIAL — nền tảng/pipeline có; dữ liệu/pilot chưa đủ | MATH900/900 và notebook đạt; local/ba tầng/pilot chưa đạt |
| [02](weeks/week02.md) | 30/11–06/12/2026 | TODO — chưa đủ đầu vào để chạy dài | Chốt dữ liệu, smoke/pilot, response hợp lệ rồi mới tạo nhãn |
| [03](weeks/week03.md) | 07/12–13/12/2026 | TODO | Khung metric/simulation và router cổ điển |
| [04](weeks/week04.md) | 14/12–20/12/2026 | TODO | Router nâng cao |
| [05](weeks/week05.md) | 21/12–27/12/2026 | TODO | Prompt chaining và cache |
| [06](weeks/week06.md) | 28/12/2026–03/01/2027 | TODO | Proxy/demo/benchmark |
| [07](weeks/week07.md) | 04/01–10/01/2027 | TODO | Phân tích lỗi, ablation, báo cáo |
| [08](weeks/week08.md) | 11/01–17/01/2027 | TODO | Buffer và hoàn thiện |

## Số liệu đã xác minh gần nhất

- Version hiện hành **`134215-339462-math-gold-review`**:2.996 câu = MATH900 + ViMathQA900 + ViGSM8K1.000 + VNHSGE196;train/val/test2.008/493/495. [Verify](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/version-verification.json),quality `snapshot-quality-v3`,group leakage0 theo khóa hiện tại. So đầu vào v2:2.996 ID/split/content hashes giữ nguyên,chỉ28 dòng đổi metadata review.
- MATH900/900 đã dịch/self-review,225 mỗi level2–5. **Gold nguồn28 assistant_reviewed/872 not_reviewed**;translation review là trường riêng. Toàn tập chọn122 assistant_reviewed/2.874 not_reviewed ở source-gold. Reviewer độc lập/human0;semantic_quality `not_certified`.
- DATA-05 batch28:7/level,4/topic,split10/9/9,seed2026113005;giải trước đối chiếu gold,có seal/hash. 28 gold khớp;25 accept/3 accept_with_note,0 gold sai phát hiện/0 sửa gold/content. **3 NOTE/3 ID**:2 lời giải nguồn EN,1 dấu câu VI;không phải3 gold sai. Còn872 gold chưa rà,không suy tỷ lệ lỗi toàn900.
- Staging24.753:eligible17.823/quarantine838/duplicate205/deferred5.887/excluded0. Findings8.776 trên7.958 ID (gồm INFO review,không phải số câu sai toán). Registry163:fix35/fix_and_revalidate2/review120/quarantine6,prefix135 giữ nguyên byte.
- **347 test PASS/2,73 giây**,gồm16 test mới;Notebook06 clean RunAll8,059giây/0 lỗi,14cell/8code,visualQA PASS. Notebook05/04 là snapshot đợt cũ,không rerun. Notebook06 đã kiểm161/162 baseline hash giữ nguyên,chỉ registry append;kiểm bàn giao hash/link/Git PASS.
- Dataset SHA `12f823c01108b3d4b632586f1e1c9863c0f74ddc4571dbfd06ed682636f0a494`;manifest `642692e7025135cb9c055b92c1029307c1a2c35163355f19408fa03e0d747b37`. Raw/legacy/version cũ/bundle dịch giữ nguyên. [Notebook06](../../notebooks/06_math_source_gold_review.ipynb).
- Không inference/API/Ollama hoặc nhãn routing;usage/cost chưa đo giữunknown/null. Tuần1 và DATA-02/03/05 vẫn PARTIAL;ưu tiên data trước model.

## Checkpoint kết quả mới

| Task ID | Kết quả | Trạng thái | Bằng chứng |
|---|---|---|---|
| DOCS-01 | Chuyển19tài liệu plan/progress/notes ra khỏi thư mục ngày; weekly đủ8 file | DONE | Report di chuyển + migration.json |
| DOCS-02 | Dashboard, WORKFLOW v2, AGENTS,8 role và mẫu task/result đã ghi quy tắc cập nhật ngay | DONE | Hướng dẫn/8 role đã kiểm tĩnh PASS và có 61 test đạt |
| DOCS-03 | Kiểm link, policy, Git và hash dữ liệu | DONE | 61 test pass; 8 role static PASS; link/hash/lịch sử/Git đạt |

## Giới hạn và nơi cập nhật

Mục tiêu tám tuần ở [project](project.md), việc cần làm ở [next-steps](next-steps.md). Không tự kế thừa trạng thái review qua hash khác; không gán response thiếu thành sai/nhãn 3. Không commit/push/merge khi chưa có yêu cầu. Các snapshot tiến độ cũ chỉ lưu trong [history](history/).

## Kết quả kiểm chứng đợt tổ chức templates

- 61 test policy/agent/reporting pass trong 0,15 giây; kiểm tĩnh đủ 8 role PASS, runtime_verified=false. Không chạy workload subagent, API hoặc pipeline dữ liệu.
- Đã chuyển 19 tài liệu, giữ đủ 8 tuần; 9 snapshot kế hoạch/tiến độ cũ giữ nội dung trong history. Thư mục ngày chỉ README/report.
- Báo cáo lịch sử chỉ đổi local link theo di chuyển, không sửa số liệu/kết luận. Bốn notebook chỉ đổi link markdown; toàn bộ code cell/output/metadata giữ nguyên, không rerun. Hash notebook sau đổi link ghi trong report di chuyển.
- Tại mốc tổ chức templates trước đó, version khi ấy có2.116 câu/MATH20; đây là số lịch sử. Version hiện hành đã2.996/MATH900 như bảng trên.
- DOCS-01/02/03 hoàn tất. Tại mốc tổ chức templates, DATA-01 còn dở; hiện DATA-01/04 đã DONE; ưu tiên người dùng mới nhất là tiếp tục data trước model. Phải cập nhật templates ngay mỗi kết quả mới, gồm partial/fail/blocked.


## Mốc dịch MATH trước DATA-05

- DATA-01:900/900 bản dịch,880 mới; hash/LaTeX/số đạt. [EN/VI đầy đủ](../../data/interim/math-translations/110020-728050-math-translation-continuation/assistant900/translation-pairs.jsonl).
- DATA-02: mẫu ngẫu nhiên30/880 mới, seed42; second-pass bằng trợ lý:0 lỗi ngữ nghĩa,2 lỗi dấu câu đã sửa có before/after/hash; chưa có review độc lập, QA mở rộng toàn nguồn còn dở. [Kết quả](../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/translation-qa30-results.jsonl).
- DATA-04: build/verify PASS2.996 câu;900 MATH,0 group leakage theo khóa hiện tại. Raw MATH vẫn còn5.887 deferred và713 quarantine; mục tiêu pool900 đã đủ, không tuyên bố dịch toàn bộ7.500 raw.
- API calls0; model phiên/usage/cost không đo được, giữ unknown/null. Notebook04 Run All12,307 giây/0 lỗi, hình PNG đã xem; 322 test đã pass; hash/link/Git kiểm cuối, chưa chuyển sang Ollama.
- Các checkpoint trung gian/batch bị chặn literal12/3 đã sửa trước nhập; dấu vết trong [artifact](../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/progress-checkpoints-before-consolidation.md).

DATA-01 và DATA-04 DONE theo phạm vi dịch/build/verify/notebook:900/900 và2.996 câu. [Notebook04](../../notebooks/04_math900_translation_review.ipynb),10 cell/6 code/1 hình; Run All từ `.venv`,0 lỗi. DATA-02 vẫn PARTIAL vì chưa review độc lập/QA mở rộng các nguồn. Kiểm bàn giao cuối PASS:322 test,126 protected hash không đổi, link local và git diff --check đạt; xem [handoff-checks](../../data/processed/audits/2026-11-30/110020-728050-math-translation-continuation/handoff-checks.json).

**Bàn giao đợt dịch đã đóng:** DATA-01/04 DONE;322 test pass,126 file protected giữ hash; version/legacy/raw cũ không đổi, không stage/commit/push/merge. Ollama chưa test.

## Đợt QA dữ liệu trước DATA-05 — 114217-630176-data-qa-expansion

- Phạm vi đã hoàn tất: **120 mẫu phân tầng** (30 mỗi nguồn, 10 mỗi split, seed20261130), **8 ID thay thế** và **2 ID đơn vị ngoài mẫu**. Ba nhóm được thống kê riêng; 30 MATH trong mẫu120 chỉ rà EN/VI, không xác nhận gold nguồn.
- QA120: accept100, accept_with_note4, fix14, quarantine2; **21 findings/19 ID**. Rà8 thay thế: accept6/fix2, **2 findings/2 ID**. Hai ID46/46cm vẫn quarantine vì chưa có bằng chứng mới về quy ước đơn vị.
- Append98 quyết định có ID/revision/hash/before/after/evidence: review80/fix16/quarantine2; registry135. Chỉ1 đổi gold (`vnhsge-MET_Math_IE_2022_9`,D→C). 16 dòng sửa trong staging,10 có trong tập chọn cuối. Giữ byte-prefix37 và127 quyết định trước.
- Gate `gold_choice_text_nonunique`: quarantine khi nội dung lựa chọn đúng lặp nguyên văn dưới nhãn khác sau NFC/collapse whitespace; không đồng nhất số/đơn vị/ký hiệu. Scan đầu16 dòng,1 đang chọn; cả16 đều quarantine sau gate. Không tự đặt distractor thay thế.
- Build đầu `114217-630176-data-qa-expansion` PASS; rà8 ID thay thế phát hiện2 lời giải lỗi nên xuất `114217-630176-data-qa-expansion-v2` riêng. V1→V2 giữ nguyên IDs/split/question/gold, chỉ2 explanation thay đổi. So version đầu vào:8 ID ra/8 ID vào,451 ID chung đổi split,8 ID chung đổi content;hai sửa explanation bổ sung thuộc ID mới được chọn. Phải dùng đúng version/hash cho thí nghiệm tiếp.
- Notebook05 clean Run All PASS:13 cell/9 code,0 lỗi,4,506 giây; PNG đã xem, nhãn/legend đọc được. SHA notebook `17090ba7fa1caf854e624ac62c1efa8b1f56042ccb6f70451dd903d02e889337`.
- 93 test adapter/quality pass trước tích hợp; **331 test toàn suite PASS/2,09 giây**,hash/link/Git PASS. Không chạy API/Ollama, không tạo nhãn; reviewer độc lập/human0. DATA-02/03 vẫn PARTIAL ở phạm vi project; checklist đợt hữu hạn xem [plan](data-qa.md).
- [Review summary](../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/review-summary.json) · [Notebook05](../../notebooks/05_data_qa_review.ipynb) · [Visual QA](../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/notebook-visual-qa.json). Các checkpoint trung gian (cả FAIL và phục hồi) giữ nguyên trong [snapshot](../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/templates-before-final-summary.json).

Kiểm bàn giao QA cuối: FAIL; full suite PASS; hash/link/Git FAIL. [Bằng chứng](../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks.json).

Hiệu chỉnh kiểm bàn giao:331 test PASS/2,09giây. Assertion đếm ID chung kỳ vọng10 sai vì2 sửa explanation thuộc ID mới2401/4849;thực tế8 ID chung đổi content. Đã sửa thống kê,không sửa dữ liệu;đang tiếp tục hash/link/Git.

Kiểm bàn giao tiếp nối: PASS;331 test đã PASS,không rerun;hash/link/Git PASS. [Kết quả](../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks.json).

**Bàn giao đợt QA đã đóng:** checklist hữu hạn120+8+2 DONE;331 test pass,Notebook05 clean RunAll/visualQA PASS,143/148 hash baseline không đổi và5 thay đổi đúng phạm vi,hai version mới giữ nguyên hash;local links/git diff --check PASS. DATA-02/03 toàn project PARTIAL;DATA-05 là ưu tiên data tiếp,không tự chuyển MODEL/Ollama. [kiểm bàn giao](../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/handoff-checks.json).

## DATA-05 — batch nguồn MATH hiện hành

Batch28 hữu hạn DONE;task toàn pool **PARTIAL:28/900**,còn872. [Plan](math-gold-review.md) · [Kết quả](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/review-summary.json) · [28 lời giải trước gold](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/blind-solutions.jsonl) · [3 ghi chú](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/followup-review-queue.jsonl). Seed2026113005,loại math-algebra-1161 vì đã thấy gold trong setup preview;không loại theo gold đúng/sai. So khớp biểu thức/đơn vị thủ công,không xóa đơn vị bằng normalizer.

Đã bổ sung module/CLI dùng chung với notebook và16 test về lấy mẫu,che gold,hash stale,scope review,không ghi đè. Các lần lỗi import/assertion/NaN và phục hồi giữ trong artifact;checkpoint trung gian ở [snapshot](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/templates-checkpoints-before-consolidation.json). Build đã xuất một lần,không re-export khi sửa assertion. Không thay nội dung nguồn/translation/gold hoặc loại câu nào.

**Kiểm bàn giao DATA-05: PASS**;347 test/Notebook06/visualQA/hash/link/Git đạt;161/162 baseline file giữ hash,chỉ registry append135→163. [Bàn giao](../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json). Batch28 DONE;DATA-05 PARTIAL28/900,còn872;không stage/commit/push/merge.


Checkpoint GIT-01/DATA-05 batch02:người dùng yêu cầu tạoPR vào main rồi tiếp tục batch mới. GIT-01 IN_PROGRESS;hash bàn giao28/900 vàcredential-pattern scan117file PASS,347test là lượt đã xác minh trước đó,chưa chạy lại. Chuẩn bị commit/push/PR phần hiện có trên docs/data-pipeline-plan;không merge. Batch02 sẽ chạy trên nhánh local riêng từ872câu chưa rà.

GIT-01 checkpoint staged-diff FAIL:report lịch sử095108 có1 dòng trống thừa ởEOF,mới lộ khi đưa file untracked vào index. Chỉ bỏ newline thừa,giữ nguyên wording/số liệu/kết luận;kiểm staged-diff tiếp,không rerun test do chỉ whitespace.

GIT-01 checkpoint:staged-diff PASS sau sửa1 newlineEOF;111file thay đổi thuộc pipeline/notebook/docs hiện có. Hash code/test vàkết quả347test giữ nguyên;chuẩn bị commit/push vàmởPR vào main theo yêu cầu người dùng,không merge.
