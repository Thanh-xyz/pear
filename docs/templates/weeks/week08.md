# Tuần 8 (11/01 – 17/01): Buffer & Hoàn thiện

> **Trạng thái:** IN_PROGRESS (offline prep DONE — 13/12/2026). Đã hoàn tất offline [report/draft.md](../../../report/draft.md) (bản nháp 8 chương + phụ lục, giữ nguyên `[PENDING_VAL_RESULT]`/`[PENDING_TEST_RESULT]`), [report/slides_outline.md](../../../report/slides_outline.md) (16 slide / 15 phút + 3 kịch bản dự phòng demo + 10 câu hỏi phản biện), [scripts/check_repo_readiness.py](../../../scripts/check_repo_readiness.py) (`16/16` tests + `PASS` trên `489` file tracked / `0` secret), và cập nhật [README.md](../../../README.md); **402/402 targeted pytest PASS** trên 17 suites. Xem [Report PR13/14+Tuần 8+Chunks 67–69](../../2026-12-13/reports/173824-997211-pr13-merge-pr14-publish-label-chunks67-69-and-week8-offline-prep.md). Các checkbox nộp bài bên dưới vẫn giữ `[ ]` vì còn chờ số liệu `val`/`test` thật, xuất PDF, quay video demo và tập thuyết trình. Sau mỗi kết quả mới phải cập nhật [progress](../progress.md), [task](../next-steps.md) và checklist liên quan ngay; subagent trả templates_delta. Lịch đã qua không đồng nghĩa hoàn thành.

**Mục tiêu:** bù các phần bị trễ, hoàn thiện báo cáo, slide, repo. Đến **17/01** sẵn sàng nộp (còn ~5 ngày dự phòng trước deadline).

---

## Ngày 1–2 (T2–T3 11–12/01): Bù phần bị trễ

- [x] Mở docs/templates/progress.md, liệt kê mọi checklist chưa xong từ tuần 1–7. _(27/12 AP12005b gate PASS: bảng phân loại ô chưa xong tuần 1–7 theo (a) API live / (b) Kaggle / (c) người / (d) offline / (e) bỏ, `docs/2026-12-27/reports/AP12005b-remaining-and-limitations.md`; chưa chuyển mục Hạn chế vào báo cáo chính.)_
- [ ] Ưu tiên theo thứ tự: **phần bắt buộc** (PLAN.md mục 6), sau đó số liệu test còn thiếu, cuối cùng phần cộng điểm.
- [x] Phần nào bỏ hẳn thì chuyển thành "Hạn chế / Hướng phát triển" trong báo cáo. _(27/12 AP12012 gate PASS/review WARN: mục "Hạn chế và Hướng phát triển" đã thêm vào `report/draft.md` (28 ID cascade chưa kết luận, PhoBERT pro n=23, test chỉ có cận accuracy, hard set 23 câu, non-monotonic, cost null, chờ GPU/quota, claim lịch sử không truy được); chưa kiểm hash/link artifact độc lập.)_

## Ngày 3 (T4 13/01): Slide

Khoảng 15–18 slide cho 15 phút:
1. Vấn đề (1): chi phí/latency khi gia sư AI luôn dùng model lớn
2. Ý tưởng (1): router + chain, sơ đồ
3. Dữ liệu & nhãn (2)
4. Router (2): các phương pháp, hình Pareto
5. Chain (1–2)
6. Hệ thống & demo (2): kiến trúc proxy + video/live demo
7. Kết quả chính (2): bảng test, con số "giữ X% chất lượng, Y% chi phí, giảm Z% latency"
8. Phân tích (1–2)
9. Kết luận & hướng phát triển (1)

- [ ] Chuẩn bị **phương án dự phòng cho demo** (video) phòng khi mạng hoặc API lỗi lúc thuyết trình.

## Ngày 4 (T5 14/01): Repo

- [ ] README hoàn chỉnh: giới thiệu, kiến trúc, cài đặt, tái tạo kết quả (lệnh theo thứ tự), chạy proxy/demo, kết quả chính.
- [ ] Xoá code thừa, notebook chạy được từ đầu đến cuối (Restart & Run All).
- [x] `requirements.txt` cố định version (`pip freeze` lọc phần cần thiết). — AP001, 18/12/2026: 19/19 gói pin `==`, `audit_requirements ok=true`, 16/16 test `test_repo_readiness` PASS ([report](../../2026-12-18/reports/112545-049947-autopilot-run.md)).
- [x] Kiểm tra **không commit `.env`/API key** (`git log -p | grep -i "AIza"` phải rỗng). _(31/12: `git log -p --all` 0 khớp AIza/gsk_, không track `.env`)_
- [ ] Clone repo ra thư mục mới và chạy thử theo README.

## Ngày 5 (T6 15/01): Hoàn thiện báo cáo

- [ ] Sửa theo góp ý tuần 7.
- [ ] Tóm tắt (abstract) có đủ con số chính.
- [ ] Xuất PDF, kiểm tra hình, bảng, mục lục, trích dẫn.

## Ngày 6–7 (T7–CN 16–17/01): Tập thuyết trình

- [ ] Tập nói 2 lần, canh giờ.
- [x] Chuẩn bị câu hỏi phản biện có thể gặp: _(đóng offline 23/12/2026, review AP5005 CLOSE: `report/slides_outline.md:392-432` đủ năm chủ đề; chưa tập nói)_
  - "Nhãn dựa trên 1 lần sinh (temperature 0) có ổn định không?" → nêu kết quả kiểm tra hoặc hạn chế
  - "Vì sao không dùng luôn Flash cho mọi câu?" → chỉ ra bảng acc của Flash trên câu khó
  - "Router có tổng quát hóa sang môn khác không?" → kết quả leave-one-source-out, hướng phát triển
  - "Chi phí của chính router?" → latency router (ms), chi phí 0đ cho R2–R4 so với R5
  - "So sánh với RouteLLM?" → khác biệt: tiếng Việt, 3 tầng có local, domain Toán, có chain
- [ ] Nộp bài.

---

## Checklist nộp bài

- [ ] Báo cáo PDF
- [ ] Slide
- [ ] Video demo
- [ ] Link repo (đã kiểm tra chạy lại được)
- [ ] File kết quả (`report/results/`)

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.
