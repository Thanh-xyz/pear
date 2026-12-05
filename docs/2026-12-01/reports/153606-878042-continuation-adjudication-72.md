# 153606-878042-continuation-adjudication-72

- Ngày Việt Nam: **01/12/2026**, `Asia/Ho_Chi_Minh`; run-id tạo bằng `src.reporting.new_report_run`.
- Task/tuần: **DATA-02-RECONCILE / tuần01**. Phạm vi72candidates **DONE disposition/preview**; DATA-02 và DATA-COMPLETION vẫn **PARTIAL**.
- Theo dõi chung: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [plan DATA](../../templates/plans/data-completion.md).

## Input và phạm vi thực chạy

Tiếp tục đúng [hàng đợi72 đã pin ở đợt trước](../../../data/processed/audits/2026-12-01/152027-863879-vimathqa-adjudication/pending-continuation-candidates-v2.jsonl), không rà lại18ID đã chốt. Dùng pandas và version V1 `153245-747204-data-task-completion`:2.996câu/MATH900,split2.008/493/495. **4ViMathQA +68ViGSM8K**, theo split release **54train/18val/0test**. Đối chiếu ID/revision/question hash/content hash và source span trước khi ghi mỗi quyết định.

Đã thực hiện4batch hữu hạn20/20/20/12ID, checkpoint templates sau mỗi batch. Toàn bộ review là **coordinator context-aware**, do đã có reference/trace trong ngữ cảnh; không ghi là blind/human/independent review mới.

## Kết quả

| Hạng mục | Kết quả theo phạm vi |
|---|---|
| Candidate/adjudication rows |72/72unique IDs,0chưa códisposition |
| Actions đề xuất |**26fix /24quarantine /22review** |
| Gold changes đề xuất |**13ID**;before/after/hash/evidence đầy đủ |
| Source-action |VG:25fix/22quarantine/21review;VM:1fix/2quarantine/1review |
| Resolution |39ID `confirmed_source_finding`,11`retained_unresolved`,9`reviewer_error_corrected`,7`candidate_dismissed`,4`retained_with_caveat`,1`review_record_misalignment`,1`unit_equivalence_verified` |
| Bộ cộng dồn |99trước +72mới = **171ID**, không trùng;**89fix/49quarantine/33review**,27gold changes |
| Native preview |72/72 và171/171PASS;raw/split/group/provenance giữ nguyên |

39là số **ID có finding được xác nhận theo phân loại**, không phải thống kê mọi issue riêng trong từng câu;72là candidate/adjudication rows, không phải72source errors.24quarantine mới gồm13confirmed findings và11ca unresolved; **chưa xác nhận gold của24ca này**. Bốn review cases còn caveat:3088,5204,5387,test510.49quarantine tổng cộng là quyết định trong proposal/preview; **V1 và registry chưa được sửa**.

### Gold changes đề xuất

| ID | Trước | Sau |
|---|---|---|
| `vimathqa-vimathqa_train_v1-2778` | B | A |
| `vigsm8k-train-2278` | 1500 | 500 |
| `vigsm8k-train-228` | 40 | 80 |
| `vigsm8k-train-2410` | 18 | 22 |
| `vigsm8k-train-2597` | 27 | 18 |
| `vigsm8k-train-2620` | 22 | 57 |
| `vigsm8k-train-3324` | 35 | 70 |
| `vigsm8k-train-4280` | 817 | 883.5 |
| `vigsm8k-train-670` | 56 | 70 |
| `vigsm8k-train-4267` | 94000 | 90000 |
| `vigsm8k-train-3302` | 400 | 200 |
| `vigsm8k-train-5410` | 1 | 4 |
| `vigsm8k-train-914` | 66 | 43 |

Các bản sửa question/explanation dựa vào lời giải nội bộ có source span được ghi rõ; không giả là đã verify external upstream.13gold changes không bao gồm những sửa chỉ làm rõ đơn vị/chiều/comparison base trong câu hỏi.

## Các kiểm tra có tác động

- `train-3302`:đề hỏi **đôi**;150+20+30=200đôi,400là chiếc riêng lẻ. Đề xuất gold400→200 và sửa lời giải theo đơn vị hỏi.
- `train-1213`:Lyssa60,Precious63. Đề xuất đổi rõ chiều hỏi sang **ít hơn** và sửa câu kết;giữ magnitude3 sau sửa chiều,không bỏ từ chỉ chiều khi so số.
- `train-3417`:`35%` khớp numeric gold35 **vì đề yêu cầu phần trăm và đã giải7/20×100**;không dùng quy tắc bỏ `%` chung.
- `train-2472`:enumeration50schedules cho30trường hợp pastry-day trùngham→60%;nếu thêm một ngày học được chọn độc lập thì30/250→12%. Sampling frame chưa rõ nên quarantine,không ép một gold.
- `train-3324` có ghi chú cassettes/headphones lạc đề trong review cũ;đề boots thực tế cần70tổng cộng,35mỗi người. `train-6735` có ghi chú rau củ lạc sang đề quần áo. Đã lưu lại nhận diện sai review,không suy đó là lỗi nguồn.
- Các ca thiếu số ống nghiệm,số xe buýt,thông tin đến hang,hợp đồng/trang,group overlap hoặc actor/đơn vị mâu thuẫn được giữ quarantine thay vì dựng dữ kiện để khớp reference.

## Artifact và tái kiểm

- [Input queue72](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/input-queue-72.jsonl), [adjudications72](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/adjudications-72.jsonl), [decisions72](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/proposed-decisions-72.jsonl), [24quarantine](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/quarantine-24.jsonl).
- [Summary](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/adjudication-summary.json), [combined171decisions](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/combined-proposed-decisions-171.jsonl), [combined171trace](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/combined-patch-trace-171.jsonl), [72exact-arithmetic witness records](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/exact-checks-72.json).
- [Notebook11](../../../notebooks/11_continuation_adjudication.ipynb), [execution](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/notebook-execution.json), [PNG đã xem](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/adjudication-72-and-combined171.png).
- [Verifier chung CLI/notebook](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/verify-preview.py), [verification result](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/verification-result.json), [batch execution source](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/review-batch.py), [consolidation source](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/consolidate.py), [session/baseline](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/session.json).

Lệnh thực chạy: `.venv/bin/python data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/review-batch.py batch01` đến `batch04`, mỗi batch chỉ một lần; `.venv/bin/python data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/consolidate.py` một lần. Verifier read-only được gọi từ Notebook11; có thể tái kiểm bằng `.venv/bin/python data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/verify-preview.py`. Không rerun các script ghi artifact đã sealed.

Notebook11 **13cells/7code cells/0errors/2.324giây** từ kernel sạch `.venv/bin/python`;đã đọc bảng/text output và xem PNG,nội dung/nhãn không cắt hoặc chồng. Seed metadata20261201,không sampling vì census finite queue. Verifier kiểm native preview72/171,ID/hash/span và ba fail-closed contracts:stalehash,wrongbefore-value,duplicateID. **107/107protected hashes và35/35source/test hashes giữ nguyên**;Notebook10 và report trước cũng được giữ hash. V1 native verification PASS trước được reuse dựa trên hash bất biến, **không báo như một native V1 verify hoặc full rebuild mới**.

## Kiểm chứng bàn giao

**Bàn giao PASS:**379tests thực chạy trong3,05giây;link scan không thiếu target;107/107protected và35/35source/test hashes giữ nguyên;`git diff --check` đạt. Đã đọc lại tracking/report/index và đối chiếu72ID,26/24/22actions,13gold changes mới,171combined và27gold changes cộng dồn. [Pytest evidence](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/tests-full.json). Sau lượt test xanh chỉ chỉnh prose bàn giao,không rerun tests/notebook. [Handoff checks](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/handoff-checks.json).

## Điều chỉnh số liệu, giới hạn và tác động

Free-text summary/checkpoint ban đầu ghi5caveat trong khi danh sách và counters đều có4;đã sửa prose về4,giữ bản trước và [metric correction trace](../../../data/processed/audits/2026-12-01/153606-878042-continuation-adjudication-72/metric-correction.json). Không có thay đổi decision/gold do sửa số đếm này. Không có lỗi thực thi của4batch/native previews.

Hết queue chưa có disposition không đồng nghĩa toàn bộ gold đã đúng:24quarantine mới,4caveat và các quyết định đợt trước vẫn cần chính sách release/bằng chứng thích hợp.171proposals chưa supersede vào raw registry,chưa revalidation/quarantine release,review replacements,regroup/dedup/gold-conflict resolution hoặc split/fullbuildV2.8targetedMATH vẫn chưa cóIDlist,DATA-03 và MATH1026/627 chưa có evidence mới. Coverage VN vẫn2.096/2.096;semantic_quality `not_certified`. Đợt này human0,independent0,API0;model/usage/costunknown/null. Không inference/pilot/labels.

## Templates và Git

Đã cập nhật ngay progress/next-steps/dashboard/plan/week01 sau từng batch,consolidation,metric correction và notebook execution. DATA-02-RECONCILE ghi DONE đúng phạm vi;ưu tiên kế tiếp DATA-REGISTRY-V2. Tuần02 không đổi. File phiên này:7Markdowntracking/index,report mới,Notebook11 và artifact theo run;không sửa source/tests/registry hoặc report/notebook lịch sử. Giữ working tree dirty có sẵn trên `data/math-gold-batch02`;không stage/commit/push/merge.
