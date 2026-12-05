# Công việc tiếp theo sau baseline tuần 1

> **BẢN LƯU LỊCH SỬ:** giữ nội dung của tài liệu trước khi gom cấu trúc. Không cập nhật tiến độ tại đây; xem [tiến độ chung](../progress.md) và [nhiệm vụ hiện hành](../next-steps.md).

Chuẩn bị ngày **29/11/2026** sau khi merge [PR #1](https://github.com/Thanh-xyz/pear/pull/1) vào `main` (`8568a6d`). Nhánh chuẩn bị: `chore/week1-follow-up`.

Mục tiêu trước mắt là hoàn tất các điều kiện bàn giao tuần 1, rồi chuyển sang kế hoạch [tuần 2, 30/11–06/12/2026](../weeks/week02.md). Các mục đã tích được xác minh hoàn thành; các mục chưa tích vẫn là công việc còn phải làm.

## 1. Sửa bộ chấm đáp án — ưu tiên đầu tiên

Phạm vi: `src/answer_extract.py`, `tests/test_answer_extract.py`.

- [x] Thêm test hồi quy cho lỗi `exprs_equal(r"\frac{1}{23}", r"\frac{12}{3}")` đang trả `True`, dù hai phân số khác nhau.
- [x] Thay phép so sánh bỏ toàn bộ dấu ngoặc bằng cách chuẩn hóa giữ được cấu trúc toán học.
- [x] Thêm test `exprs_equal("0.0000001", "0")` phải trả `False`; tránh làm tròn giá trị khác nhau thành cùng phân số.
- [x] Giữ các trường hợp tương đương đã được hỗ trợ, như `0.5` và `\frac{1}{2}`.
- [x] Chạy toàn bộ `python -m pytest -q`; ghi kết quả mới vào nhật ký tiến độ.

**Hoàn thành ngày 29/11/2026:** 51/51 test pass (30 test cũ + 21 trường hợp mới); kiểm tra bổ sung 408 phép so sánh phân số cũng pass. Phép so sánh giữ cấu trúc LaTeX và các nhóm/chỉ số tương đương; số hữu tỉ được tính chính xác từ literal bằng AST giới hạn + `Fraction`, không dùng `eval` hay làm tròn mẫu số. Các phép biến đổi ký hiệu phức tạp vẫn dùng `math-verify` nếu thư viện này được cài.

## 2. Kiểm chất lượng dữ liệu

Phạm vi: pipeline dữ liệu dùng pandas, giữ đầu ra JSONL cho runner. Kế hoạch chi tiết: [DATA_PIPELINE_PLAN.md](../plans/data-pipeline.md); bằng chứng hiện trạng: [báo cáo 29/11/2026](../../2026-11-29/reports/01-data-quality.md).

- [x] Rà soát toán học bởi trợ lý trên 10 câu mỗi nguồn (30 câu, seed 20261129), lưu ID và kết quả chi tiết; chưa có kiểm định độc lập bởi người.
- [x] Audit hiện trạng: 11 nhóm trùng nâng cao, 5 nhóm xuyên split và 1 nhóm gold mâu thuẫn; dataset giữ nguyên hash.
- [x] Đóng gói audit pandas: `scripts/audit_dataset.py`, 41 test mới và báo cáo Markdown/JSON. CLI hiện trả 2 (dữ liệu BLOCKED), không phải lỗi chạy.
- [x] Notebook trực quan [00_data_quality.ipynb](../../../notebooks/00_data_quality.ipynb): 22 cell, 11 cell code chạy từ đầu đến cuối, 2 biểu đồ; kết quả khớp CLI. [Báo cáo bàn giao](../../2026-11-29/reports/03-notebook-handoff.md).
- [x] Tải snapshot nguồn đã pin revision, kiểm schema/count/hash và ghi provenance/manifest: 4 nguồn, 12 partition, 24.753 dòng raw; ViMathQA/VNHSGE chưa khai license, giữ unknown. [Báo cáo](../../2026-11-29/reports/205413-954326-source-snapshots.md).
- [x] Tích hợp reader snapshot vào adapter/build và translation sampling; build offline, dry-run chọn 900 câu MATH pinned, không gọi API. [Bàn giao](../../2026-11-29/reports/214858-125207-snapshot-normalization.md).
- [x] Quyết định có ID/revision/hash/before/after/bằng chứng; 5 fix, 2 quarantine. Xử lý exact duplicate và quarantine nhóm xung đột trước quota/grouped split; chưa giải quyết ngữ nghĩa mọi nhóm.
- [ ] Rà 15 nhóm gold xung đột / 30 dòng của version mới; giữ quarantine khi thiếu bằng chứng. Xây điều kiện revalidate/release cho các dòng đã sửa cấu trúc.
- [ ] Nâng mẫu rà soát theo nguồn và tách thống kê mẫu ngẫu nhiên với mẫu nghi lỗi.
- [ ] Đối chiếu nguồn rõ hơn cho `vigsm8k-train-1264`: đã quarantine vì mật độ theo diện tích mâu thuẫn lời giải/gold, chưa tự sửa đề hoặc gold.
- [x] Quarantine `vimathqa-vimathqa_test_v1-1064` có ID/hash/bằng chứng; chưa phục hồi ký hiệu khi chưa đủ nguồn rõ.
- [x] Adapter giữ câu 2–3 lựa chọn hợp lệ, không loại toàn bộ chỉ vì không đủ A–D; kiểm numeric gold toàn token và bảo toàn ký hiệu toán.
- [x] Đưa correction/duplicate/quarantine/group split vào pipeline tái tạo, không sửa trực tiếp dataset legacy.
- [x] Build/verify version 2.095 câu, nguồn 900/1.000/195, split 1.404/345/346; kiểm tự động và QA độc lập không nhóm phát hiện xuyên split. 258 test pass, notebook Run All sạch.

**Đã đạt pipeline offline:** version mới có trace/quarantine, nhóm phát hiện không xuyên split; raw/legacy giữ nguyên. **Chưa chốt benchmark:** 2.093/2.095 câu được chọn còn `not_reviewed`, chưa kiểm đúng nội dung toán toàn bộ hoặc mọi paraphrase; cần tiếp tục review theo version/hash.

## 3. Cấu hình và đo thực tế 3 tầng model

- [x] Key Gemini ở `.env`, template sạch; catalog kiểm lại HTTP 200 có Flash/Pro cấu hình. Chưa kiểm sinh nội dung/quota.
- [ ] Cài/chạy Ollama, tải model local và kiểm tra endpoint cấu hình.
- [x] Kiểm catalog Gemini và provider tham chiếu; đã thêm `reference` tùy chọn, không đổi 3 tầng routing.
- [ ] Xác nhận giá/quota và smoke test inference khi chủ động chạy model; catalog không chứng minh các mục này.
- [ ] Chạy câu thử cho cả local, Flash và Pro; lưu token/latency/cost.
- [ ] Đo tốc độ model local để chọn 3B hoặc 1.5B; thử mức thinking của Pro theo checklist tuần 1.

```bash
source .venv/bin/activate
python -m scripts.check_setup --list-models
python -m scripts.check_setup
```

**Xong khi:** 3 tầng trả đúng câu thử, có số liệu thực tế để chọn cấu hình. Các lệnh ở phần này cần môi trường model/API đã sẵn sàng và chưa được thực thi trong bước chuẩn bị.

## 4. Bổ sung MATH và chạy pilot

- [x] Chạy `translate_math --dry-run`: 900 câu lấy từ snapshot đã pin, chưa API, chi phí unknown.
- [ ] Dịch thử 20 câu và kiểm LaTeX/thuật ngữ theo revision/hash; phát triển bước chấp nhận bản dịch đã kiểm vào version mới (build hiện giữ MATH English ở staging).
- [ ] Hoàn thành khoảng 900 câu; kiểm tay thêm 30 bản dịch và ghi tỉ lệ lỗi.
- [ ] Gộp lại dataset 4 nguồn, kiểm phân bố theo nguồn/split.
- [ ] Gắn input dataset version/hash và tách output response theo version trước khi chạy; runner mặc định vẫn legacy, không resume chỉ theo ID giữa các version.
- [ ] Chạy cùng tập pilot 30 câu trên split train cho cả 3 tầng, có đại diện 4 nguồn sau khi dữ liệu/dịch được chấp nhận.
- [ ] Kiểm `no_pred`, đọc tay 20 dòng sai để phân biệt lỗi model với lỗi chấm.
- [ ] Từ số liệu pilot, ước tính tổng chi phí và thời gian chạy tuần 2; tính thêm ảnh hưởng rate limit/retry khi dự toán thời gian.

```bash
python -m scripts.translate_math --dry-run
python -m scripts.translate_math --limit 20
# Kiểm chất lượng trước khi dịch toàn bộ:
python -m scripts.translate_math
python -m scripts.build_dataset
python -m scripts.run_models --tier local --split train --limit 30
python -m scripts.run_models --tier flash --split train --limit 30
python -m scripts.run_models --tier pro --split train --limit 30
```

**Xong khi:** có log pilot 30 câu mỗi tầng, `no_pred` không quá 3%, kết quả kiểm tay và dự toán ghi trong `progress.md`. Lệnh dịch và gọi Gemini có thể phát sinh chi phí; bước chuẩn bị này chưa thực hiện chúng.

## 5. Hoàn thiện tài liệu và chuyển sang tuần 2

- [ ] Đọc các phần liên quan của RouteLLM và FrugalGPT; ghi nguồn cùng tóm tắt vào `docs/notes/related_work.md`.
- [ ] Cập nhật checklist bàn giao tuần 1 và `docs/2026-11-29/progress.md` bằng kết quả đã xác minh.
- [ ] Khi dữ liệu và bộ chấm đạt yêu cầu, bắt đầu các lượt chạy dài theo kế hoạch tuần 2.
- [ ] Phần code tuần 2 tiếp theo: `scripts/make_labels.py`, `src/metrics.py` cùng test, và `notebooks/01_eda.ipynb`.

**Điều kiện chuyển sang chạy quy mô lớn:** bộ chấm đã sửa, dữ liệu đã kiểm chất lượng, 3 tầng hoạt động và pilot cung cấp dự toán đủ để kiểm soát thời gian/chi phí. Nếu MATH chậm, áp dụng phương án dự phòng 3 nguồn đã nêu trong kế hoạch tuần 1 và ghi rõ phạm vi dữ liệu.

## Quy chuẩn và trạng thái bàn giao hiện tại

Theo [WORKFLOW](../../WORKFLOW.md), đọc chỉ mục ngày và báo cáo gần nhất trước mỗi phiên. Báo cáo dùng `docs/YYYY-MM-DD/reports/HHMMSS-ffffff-*.md`; chưa commit/push/merge. Gemini/reference vẫn chỉ catalog + test mock. Snapshot và pipeline chuẩn hóa đã có version riêng; ưu tiên tiếp theo là review nội dung/quarantine và quản lý translation/response theo version trước pilot. Runner mặc định vẫn dùng legacy; không gộp response các version chỉ vì cùng ID.

## Công cụ điều phối đã hoàn thiện

Bộ 8 subagent có cấu hình và hướng dẫn tại [AGENT_TEAM](../../AGENT_TEAM.md); [plan](specialized-agents.md) và [bàn giao](../../2026-11-29/reports/204336-147846-agent-team-handoff.md) ghi kiểm chứng giai đoạn 147 test. Đợt snapshot và normalization đã dùng các role chuyên môn; hiện toàn suite 258 test pass.

Đợt nguồn dùng `source_curator`, `research_reader`, `qa_reviewer`, `notebook_analyst`; đợt normalization bổ sung `data_engineer` và `math_reviewer`, có QA độc lập/version/notebook. Một file có một writer, tối đa 3 subagent, không tự spawn tầng sau. Công việc review nội dung/dịch/pilot còn lại được phân biệt với pipeline đã hoàn tất.
