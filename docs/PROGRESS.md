# Nhật ký tiến độ

> Cập nhật cuối mỗi tuần (hoặc khi có thay đổi kế hoạch). Mẫu cho mỗi tuần:
>
> - **Đã xong:**
> - **Số liệu chính:**
> - **Vướng mắc:**
> - **Điều chỉnh kế hoạch:**

---

## Tuần 1 (23/11 – 29/11)

**Kiểm tra ngày 29/11/2026:** đã có nền tảng code và dữ liệu từ 3 nguồn; chưa đạt đầy đủ mốc bàn giao tuần 1.

- **Đã xác minh:**
  - [x] Khung code tuần 1: client 3 tầng, trích/chấm đáp án, build/translate dataset, pilot runner.
  - [x] Có `.venv` và các thư viện bắt buộc trong `requirements.txt`.
  - [x] `pytest`: **51 passed** (30 test cũ + 21 trường hợp mới cho bộ chấm biểu thức). Toàn bộ file Python trong `src/`, `scripts/`, `tests/` kiểm tra cú pháp thành công.
  - [x] Dataset có **2.096 câu**: ViMathQA **900**, ViGSM8K **1.000**, VNHSGE **196**.
  - [x] Train/val/test: **1.404 / 345 / 347**; seed cấu hình: **42**.
  - [x] Kiểm tra tự động: không có dòng JSON hỏng, ID trùng, câu hỏi trùng sau chuẩn hóa khoảng trắng/chữ hoa, trường bắt buộc thiếu hoặc gold sai kiểu trắc nghiệm/không parse được số. Đây là kiểm tra cấu trúc, chưa chứng minh nội dung đúng.
  - [x] Đã push và merge baseline lên `Thanh-xyz/pear`: [PR #1](https://github.com/Thanh-xyz/pear/pull/1), merge commit `8568a6d`. Dữ liệu sinh ra, `.venv` và thông tin môi trường thật được loại khỏi Git.
- **Thông số môi trường:**
  - Ollama: không tìm thấy executable trong PATH; endpoint cấu hình `http://localhost:11434` chưa kết nối được.
  - Gemini: chưa có `.env`; cả `GEMINI_API_KEY` và `GOOGLE_API_KEY` chưa được đặt trong môi trường kiểm tra. Flash/Pro trả lỗi thiếu key.
  - Model local, tốc độ tok/s, quota thực tế, giá/câu, accuracy và latency: **chưa đo**. Giá/RPM trong `configs/models.yaml` chưa được xác nhận với tài khoản thực tế.
- **Còn thiếu trong bàn giao:**
  - [ ] Bản dịch MATH khoảng 900 câu: chưa có `data/interim/math_vi.jsonl`.
  - [ ] Dataset đầy đủ 4 nguồn khoảng 3.000 câu.
  - [ ] Gọi thử thành công cả 3 tầng, có token/latency/cost.
  - [ ] Pilot 30 câu mỗi tầng: chưa có `data/responses/{local,flash,pro}.jsonl`.
  - [ ] Kiểm tay 20 câu model sai và xác nhận `no_pred` không quá 3%.
  - [ ] Ước tính chi phí/thời gian tuần 2 từ số liệu pilot.
  - [ ] Ghi chú RouteLLM/FrugalGPT: chưa có `docs/notes/related_work.md`.
- **Kết quả xử lý và vướng mắc còn lại:**
  - [x] Đã sửa lỗi chấm nhầm `\frac{1}{23}` với `\frac{12}{3}`, cùng lỗi `0.0000001` với `0`. Giữ cấu trúc LaTeX, chỉ bỏ các nhóm/chỉ số dư an toàn; dùng AST giới hạn và `Fraction` từ literal gốc để tính số hữu tỉ chính xác. Có test hồi quy cho cả lỗi cấu trúc, độ chính xác và các cách viết tương đương; thêm 408 phép so sánh phân số kiểm tra chéo đều pass.
  - Dữ liệu `vigsm8k-train-1264`: đề ghi kích thước 21 × 12 inch và mật độ 100 điểm ảnh/inch², suy ra 25.200; gold lại là 2.520.000. Cần đối chiếu nguồn để sửa bản dịch hoặc loại mẫu.
  - Dữ liệu `vimathqa-vimathqa_test_v1-1064`: lựa chọn B mất dấu nhân (`a 4`), nhãn D lẫn vào đề. Cần kiểm tay và xử lý lỗi định dạng ở bước tạo dữ liệu.
- **Điều chỉnh kế hoạch:** đã hoàn thành bản sửa bộ chấm; tiếp tục kiểm chất lượng dữ liệu trước khi chạy tạo nhãn quy mô lớn. Thứ tự thực hiện và tiêu chí hoàn tất ở [NEXT_STEPS.md](NEXT_STEPS.md).

## Tuần 2 (30/11 – 06/12)

## Tuần 3 (07/12 – 13/12)

## Tuần 4 (14/12 – 20/12)

## Tuần 5 (21/12 – 27/12)

## Tuần 6 (28/12 – 03/01)

## Tuần 7 (04/01 – 10/01)

## Tuần 8 (11/01 – 17/01)
