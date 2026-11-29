# Công việc tiếp theo sau baseline tuần 1

Chuẩn bị ngày **29/11/2026** sau khi merge [PR #1](https://github.com/Thanh-xyz/pear/pull/1) vào `main` (`8568a6d`). Nhánh chuẩn bị: `chore/week1-follow-up`.

Mục tiêu trước mắt là hoàn tất các điều kiện bàn giao tuần 1, rồi chuyển sang kế hoạch [tuần 2, 30/11–06/12/2026](weeks/week02.md). Các mục đã tích được xác minh hoàn thành; các mục chưa tích vẫn là công việc còn phải làm.

## 1. Sửa bộ chấm đáp án — ưu tiên đầu tiên

Phạm vi: `src/answer_extract.py`, `tests/test_answer_extract.py`.

- [x] Thêm test hồi quy cho lỗi `exprs_equal(r"\frac{1}{23}", r"\frac{12}{3}")` đang trả `True`, dù hai phân số khác nhau.
- [x] Thay phép so sánh bỏ toàn bộ dấu ngoặc bằng cách chuẩn hóa giữ được cấu trúc toán học.
- [x] Thêm test `exprs_equal("0.0000001", "0")` phải trả `False`; tránh làm tròn giá trị khác nhau thành cùng phân số.
- [x] Giữ các trường hợp tương đương đã được hỗ trợ, như `0.5` và `\frac{1}{2}`.
- [x] Chạy toàn bộ `python -m pytest -q`; ghi kết quả mới vào nhật ký tiến độ.

**Hoàn thành ngày 29/11/2026:** 51/51 test pass (30 test cũ + 21 trường hợp mới); kiểm tra bổ sung 408 phép so sánh phân số cũng pass. Phép so sánh giữ cấu trúc LaTeX và các nhóm/chỉ số tương đương; số hữu tỉ được tính chính xác từ literal bằng AST giới hạn + `Fraction`, không dùng `eval` hay làm tròn mẫu số. Các phép biến đổi ký hiệu phức tạp vẫn dùng `math-verify` nếu thư viện này được cài.

## 2. Kiểm chất lượng dữ liệu

Phạm vi: `scripts/build_dataset.py`, test kiểm dữ liệu nếu cần; dữ liệu sinh ra tiếp tục nằm ngoài Git.

- [ ] Kiểm tay ít nhất 10 câu mỗi nguồn hiện có; ghi ID và kết luận cho từng mẫu lỗi.
- [ ] Đối chiếu nguồn cho `vigsm8k-train-1264`: sai khác giữa mật độ theo diện tích trong đề và cách tính trong lời giải/gold.
- [ ] Xử lý mẫu `vimathqa-vimathqa_test_v1-1064`: mất dấu toán học và nhãn lựa chọn lẫn vào đề.
- [ ] Phân biệt câu hợp lệ chỉ có 2–3 lựa chọn với câu bị mất lựa chọn; không loại toàn bộ chỉ vì không đủ A–D.
- [ ] Đưa quy tắc sửa/lọc vào pipeline có thể tái tạo; tránh chỉ sửa tay file dataset đầu ra.
- [ ] Sau khi build lại, kiểm lại số lượng, trường bắt buộc, gold, ID/nội dung trùng và phân chia train/val/test.

**Xong khi:** các mẫu lỗi đã biết được xử lý và kết quả kiểm tay được ghi nhận; dữ liệu tái tạo được từ code/config.

## 3. Cấu hình và đo thực tế 3 tầng model

- [ ] Điền API key riêng vào `.env` từ `.env.example`.
- [ ] Cài/chạy Ollama, tải model local và kiểm tra endpoint cấu hình.
- [ ] Liệt kê model dùng được, xác nhận tên model, giá và quota thực tế rồi cập nhật `configs/models.yaml`.
- [ ] Chạy câu thử cho cả local, Flash và Pro; lưu token/latency/cost.
- [ ] Đo tốc độ model local để chọn 3B hoặc 1.5B; thử mức thinking của Pro theo checklist tuần 1.

```bash
source .venv/bin/activate
python -m scripts.check_setup --list-models
python -m scripts.check_setup
```

**Xong khi:** 3 tầng trả đúng câu thử, có số liệu thực tế để chọn cấu hình. Các lệnh ở phần này cần môi trường model/API đã sẵn sàng và chưa được thực thi trong bước chuẩn bị.

## 4. Bổ sung MATH và chạy pilot

- [ ] Chạy `translate_math --dry-run`, sau đó dịch thử 20 câu và kiểm LaTeX/thuật ngữ.
- [ ] Hoàn thành khoảng 900 câu; kiểm tay thêm 30 bản dịch và ghi tỉ lệ lỗi.
- [ ] Gộp lại dataset 4 nguồn, kiểm phân bố theo nguồn/split.
- [ ] Chạy cùng tập pilot 30 câu trên split train cho cả 3 tầng, có đại diện 4 nguồn.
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

**Xong khi:** có log pilot 30 câu mỗi tầng, `no_pred` không quá 3%, kết quả kiểm tay và dự toán ghi trong `PROGRESS.md`. Lệnh dịch và gọi Gemini có thể phát sinh chi phí; bước chuẩn bị này chưa thực hiện chúng.

## 5. Hoàn thiện tài liệu và chuyển sang tuần 2

- [ ] Đọc các phần liên quan của RouteLLM và FrugalGPT; ghi nguồn cùng tóm tắt vào `docs/notes/related_work.md`.
- [ ] Cập nhật checklist bàn giao tuần 1 và `docs/PROGRESS.md` bằng kết quả đã xác minh.
- [ ] Khi dữ liệu và bộ chấm đạt yêu cầu, bắt đầu các lượt chạy dài theo kế hoạch tuần 2.
- [ ] Phần code tuần 2 tiếp theo: `scripts/make_labels.py`, `src/metrics.py` cùng test, và `notebooks/01_eda.ipynb`.

**Điều kiện chuyển sang chạy quy mô lớn:** bộ chấm đã sửa, dữ liệu đã kiểm chất lượng, 3 tầng hoạt động và pilot cung cấp dự toán đủ để kiểm soát thời gian/chi phí. Nếu MATH chậm, áp dụng phương án dự phòng 3 nguồn đã nêu trong kế hoạch tuần 1 và ghi rõ phạm vi dữ liệu.
