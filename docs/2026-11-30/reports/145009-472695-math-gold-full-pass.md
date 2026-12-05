# DATA-05 — rà toàn bộ 816 gold còn lại

Run `145009-472695-math-gold-full-pass`, ngày 30/11/2026, Asia/Ho_Chi_Minh. Run ID và đường dẫn đã cấp bằng `src.reporting.new_report_run("math-gold-full-pass")` ở đầu đợt; không cấp lại hoặc ghi đè báo cáo cũ. Theo yêu cầu “tiếp tục rà”, hoàn tất toàn hàng đợi, không dừng theo quota28 hoặc lập lịch strata mới. Chỉ local.

## Kết quả đã thực hiện

**816/816 ID đã rà**, cộng84 đã rà trước đó: toàn900 ID MATH của input đã có quyết định self-review. Đợt này có812 gold giữ nguyên,3 gold sửa và1 đề quarantine. **11 findings/11 ID** gồm7 NOTE,3 ERROR gold và1 WARNING thiếu giả thiết. Không gọi11 findings là11 gold sai. [Ledger816](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/gold-reviews.jsonl) · [Findings11](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/gold-findings.jsonl) · [Thống kê](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/review-summary.json).

Dataset mới có **2.995 câu = MATH899 + ViMathQA900 + ViGSM8K1.000 + VNHSGE196**. Cả899 MATH giữ lại đều `assistant_reviewed`,0 `not_reviewed`; quota900 thiếu1 do quarantine, không tự bổ sung câu mới. Không đổi split của2.995 ID chung. DATA-05 census của input DONE; follow-up ghi chú/quarantine và review độc lập vẫn mở. DATA-04 quota hiện PARTIAL, DATA-02/03 và tuần1 vẫn PARTIAL.

## Input và phương pháp

- Input `142549-300382-math-gold-batch03`, dataset SHA `c99b0d86e36c6d63d75fc75246cf683a9047fce8fdf6a35bc58df60906048aca`; manifest SHA `7377ab0424f2743c57de772c1fba1bd398ba2a6c2e95230bd6bbbd866eb3817b`.
- [Queue816](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/review-queue.jsonl) là toàn MATH được chọn còn `not_reviewed`, theo chuỗi ID, không chọn theo độ dễ/gold. SHA `e50b35342d1f5a373e75dee8c356fdef327150e29a4691b1bc753ebd5785ec14`. Không phải toàn7.500 raw MATH.
- Giải EN và lưu đáp án/lập luận/hash trước đối chiếu gold từng đoạn liên tục. Các file `blind-*.jsonl` và `seal-*.json` giữ nguyên; checkpoint chỉ phục hồi tiến trình.815 ID không có pre-exposure được ghi nhận,1 ID `math-algebra-1161` đã thấy gold trong setup được ghi context-aware. Seal không chứng minh độc lập nhận thức.
- Giữ nhận xét sửa lỗi của người rà: câu400 ban đầu dùng sai chỉ số dấu ở số chính phương, câu280 nhầm góc tam giác đều; kiểm lại rồi giữ gold nguồn. Câu608 có ghi chú một dòng scratch cũ. Không sửa sealed files để tạo kết quả khớp giả.
- Assistant self-review; independent/human reviewers0. Không API/Ollama/inference/nhãn routing; usage/cost unknown/null. Không suy chứng nhận toán học toàn nguồn từ metadata/schema/RunAll.

## Ba gold sửa có before/after

| ID | Gold trước | Gold sau | Bằng chứng |
|---|---|---|---|
| `math-counting_and_probability-582` | `0.20` | `C` | Xác suất C(12,7)/2^12=99/512≈0.19336; lựa chọn gần nhất C=0.20, đề EN/VI yêu cầu chữ cái |
| `math-intermediate_algebra-612` | `9` | `1,9` | Quỹ tích (x+5)^2+y^2=16, hai bán kính tiếp xúc với tâmO là1 và9; lời giải nguồn cũng có hai boxed values |
| `math-number_theory-35` | `4\!:\!51\!:\!06 \text{ p.m.}` | `04:51:06` | 6666giây=1giờ51phút6giây; đề yêu cầu HH:MM:SS, bỏam/pm |

Hai lỗi định dạng và một gold thiếu giá trị, không phải ba đáp án số tính sai. Registry ghi đủ ID/revision/hash trước sửa, before/after/lý do/bằng chứng. `gold_raw`, question, explanation và choices của2.995 ID chung giữ nguyên. MATH có lựa chọn inline hơn4 phương án vẫn dùng answer_type nguồn; không ép sang contract mcq2–4 lựa chọn.

## Đề thiếu giả thiết: giữ gold và quarantine

`math-intermediate_algebra-1026` có hai đa thức chung nghiệm hữu tỉ âm không nguyên, nhưng EN/VI không yêu cầu hệ số a..g nguyên. Gold nguồn `-\frac{1}{3}` dùng định lý nghiệm hữu tỉ, vốn cần điều kiện đó. Đặt b=c=e=f=g=0:

- k=-1/2, a=267/2, d=-1194: cả hai đa thức đều bằng0.
- k=-1/3, a=349, d=-6071: cả hai đa thức cũng bằng0.

Hai nghiệm khác nhau đều phù hợp giả thiết đã cho. Vì vậy không tự thêm điều kiện nguyên vào đề hoặc sửa gold sang số khác. Giữ gold/content trước và quarantine. [Hai phản ví dụ chính xác](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/computation-checks.json).

Cùng với `math-precalculus-627` từ đợt trước, có2 MATH đã rà gold vẫn unresolved/quarantine ngoài selected. Không tính hai case này là gold đã xác nhận. Quarantine toàn staging840 gồm nhiều lỗi cấu trúc nguồn khác; không đồng nhất840 với số lỗi toán phát hiện trong đợt này. Bảy NOTE trong [queue follow-up](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/followup-review-queue.jsonl) giữ các giả định xác suất/miền xác định, không đổi gold.

## Build và split

Thực chạy `PYTHONPATH=. .venv/bin/python data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/build-version.py`. [Builder](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/build-version.py) dùng pandas cùng native normalize/ingest/prepare/export/verify. Nhập tuần tự hai bundle dịch cũ900 và replacement1; không sửa hoặc rebatch dữ liệu dịch. Tổng901 import,899 selected,2 case đã review quarantine.

Native curation có thể phân lại split sau loại1 ID. Đợt này khôi phục đúng input split theo ID/group trước export; assert group không đổi, không thêm ID, không rò nhóm. Policy cùng hash assignment và builder nằm trong manifest/config/summary. Seed42 và ratio mục tiêu giữ provenance, không coi ratio là yêu cầu tái cân bằng bản này. [Input split mapping](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/input-split-assignments.json) · [Verify/delta](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/version-verification.json).

| Chỉ số | Đã xác minh |
|---|---|
| Version | `145009-472695-math-gold-full-pass` |
| Selected / staging | 2.995 /24.753 |
| MATH retained | 899 reviewed /0 pending; level2/3/4/5=225/225/224/225 |
| Selected cả bốn nguồn | 993 assistant_reviewed /2.002 not_reviewed |
| Train /val /test | 2.007 /493 /495 |
| ID thêm /loại | 0 /1 (`math-intermediate_algebra-1026`) |
| ID chung đổi gold /split /question /explanation /gold_raw | 3 /0 /0 /0 /0 |
| Registry | 220→1.036, append816; prefix220 byte-identical |
| Registry actions | review987/fix39/fix_and_revalidate2/quarantine8 |
| Staging statuses | eligible17.822/quarantine840/duplicate205/deferred5.886/excluded0 |
| Pipeline findings | 9.649 findings/7.958 ID, gồm INFO review; không phải9.649 gold lỗi |
| Semantic quality /group leakage | not_certified /0 theo group key hiện tại |
| Build+verify | 33.430giây; PASS |

Dataset SHA `c69450ac98a943e40c8fa9232a184e98c77f76d672862db5416cef16bb270ae2`; manifest SHA `458a1c0880adf43427eee3cc97029b6afa325380348834379f2ae80db40a8e95`. Không ghi đè snapshot/version trước hoặc legacy dataset.

## Notebook và kiểm chứng

- [Notebook09](../../../notebooks/09_math_source_gold_full_pass.ipynb): clean RunAll từ `.venv/bin/python`,12cell/7code,0 lỗi,9.471giây; lưu output. SHA `ef2db260fc456fb60e8977e1d1e34a434b4b65a5ef75a9a9b89126b96bc5709a`. [Run log](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/notebook-run.json).
- Notebook kiểm đủ816 ID/hash/seals, các quyết định, native version, frozen splits, hai bundle và prefix registry; [exact checks](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/computation-checks.py) xác minh3 sửa gold và1 missing-assumption case, không phải reviewer độc lập thứ hai.
- PNG đã mở xem: nhãn/số rõ, trục0, không clipping/overlap, notes tách khỏi lỗi gold. [Hình](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/gold-review-coverage.png) · [Visual QA PASS](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/notebook-visual-qa.json).
- 203/204 protected baseline giữ hash; chỉ registry append. Core/test/raw/interim/version cũ/notebook trước giữ hash.354test PASS là mốc batch02 được reuse với code/test hash không đổi, **không phải pytest mới**.
- **Kiểm bàn giao cuối: PASS**; kết quả hash/link/Git/read-back ghi tại [handoff-checks](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/handoff-checks.json). Các checkpoint tiến trình đã hợp nhất, bản trước hợp nhất giữ trong [snapshot templates](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/templates-checkpoints-before-consolidation.json).

## File và trạng thái công việc

Mới: Notebook09, plan full-pass, report này, audit artifacts/version mới. Sửa: registry và README/progress/next-steps/week01/report indexes. Không sửa core/test trong đợt này; các thay đổi core/test batch02 có sẵn được bảo toàn. Branch local `data/math-gold-batch02`; không stage/commit/push/merge. PR#3 MERGED là mốc cũ, không lặp thao tác.

[Plan census](../../templates/plans/math-gold-full-pass.md) · [Tiến độ](../../templates/progress.md) · [Việc tiếp theo](../../templates/next-steps.md). Không còn hàng đợi gold MATH chưa rà trong selected; follow-up2 đề quarantine/ghi chú và quota thiếu1 theo dõi ở templates. Chưa tự chuyển sang inference hoặc tạo nhãn.
