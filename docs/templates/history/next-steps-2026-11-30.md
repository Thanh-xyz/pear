# Kế hoạch tiếp nối: rà xung đột gold và chuẩn bị dịch MATH

> **BẢN LƯU LỊCH SỬ:** giữ nội dung của tài liệu trước khi gom cấu trúc. Không cập nhật tiến độ tại đây; xem [tiến độ chung](../progress.md) và [nhiệm vụ hiện hành](../next-steps.md).

- Ngày / múi giờ: 2026-11-30 / Asia/Ho_Chi_Minh.
- Trạng thái: đã dịch trực tiếp và assistant self-review20/900, nhập version2.116câu; còn880MATH. API không còn là blocker bắt buộc. [Bàn giao](../../2026-11-30/reports/095108-694838-math-direct-translation.md).
- Tiếp nối: [bàn giao normalization](../../2026-11-29/reports/214858-125207-snapshot-normalization.md), [next steps ngày trước](next-steps-2026-11-29.md).
- Phạm vi đã xác nhận tiếp nối: review có bằng chứng → correction/revalidate/version → batch dịch đại diện và workflow acceptance/build → dịch thử theo các cổng QA. Chỉ mở rộng 900 sau khi smoke QA đạt; pilot còn phụ thuộc ba tầng sẵn sàng. Không commit/push/merge.
- Input: version `214858-125207-snapshot-normalization`, dataset SHA-256 `d4e5934dcf8474a1270fd833060555ce2ec87f8133757ba51a913296e9512c7f`, manifest SHA-256 `e6bc1453e4164040eaf27bc64f43e4ddbb633ef794836dd8b051bfa2ba584b94`; source revisions trong manifest/config đã pin.

- Output hiện hành: version `095108-694838-math-direct-translation`, dataset SHA-256 `02f90977d310f24147d1b3df33b7cfa359cfe945d4669c4694f8475ad603f07c`; MATH20/900, bốn nguồn thử nghiệm; raw/legacy/version trước giữ nguyên.

## Các bước theo ưu tiên

| Thứ tự | Công việc | Artifact dự kiến | Tiêu chí đạt | Trạng thái |
|---|---|---|---|---|
| 0 | Đối chiếu plan/artifact, hash và dry-run MATH | Report `next-work-check`, evidence JSON | Count/group/hash khớp; không đổi dữ liệu hoặc gọi API | hoàn thành: verifier/hash/dry-run đạt |
| 1 | Rà 15 nhóm ứng viên gold xung đột / 30 dòng ViMathQA | Bảng review theo group/ID/source revision/content hash, lời giải và bằng chứng | Kiểm cùng nghĩa đề/lựa chọn trước khi kết luận gold; mỗi dòng có kết luận fix/giữ/quarantine, không ép đủ 15 sửa | hoàn thành review 15 nhóm/30 dòng; 1 nhóm/2 dòng unresolved giữ quarantine |
| 2 | Áp dụng quyết định có chứng cứ và thiết kế revalidate/release quarantine | Correction JSONL + test + version mới nếu thay dữ liệu | Khớp hash/before; sửa cấu trúc phải kiểm lại rồi mới release; dedup/group split/integrity đạt; giữ raw/legacy | hoàn thành correction/revalidate và import20bản dịch; version2.116câu,0leakage phát hiện |
| 3 | Chuẩn bị batch dịch thử đại diện | Manifest 20 ID có seed/revision/hash, phân bố level/chủ đề; notebook giao diện | Bao phủ level 2–5/chủ đề phù hợp; mặc định `not_reviewed`; không lấy máy móc 20 dòng đầu | hoàn thành: 20 ID, 5 mỗi level, đủ 7 chủ đề; notebook đã Run All |
| 4 | Hoàn thiện hợp đồng bản dịch và nhận vào build | Log dịch/version/prompt-model hash, review/accept/reject, adapter/build + test | Bảo toàn LaTeX/số/biến/điều kiện; source hash/prompt-model version/resume kiểm được; chỉ nhận bản dịch được duyệt | hoàn thành contract và kiểm thực tế20bản dịch direct, không chỉ fixture |
| 5 | Dịch thử20câu trực tiếp trong phiên hoặc qua provider tùy chọn | Response gốc, bản dịch, usage/latency/cost và bảng QA | Ghi lỗi với mẫu số; review từng bản dịch; giá/usage chưa xác minh giữ unknown/null; không gán lỗi API thành sai toán | hoàn thành20bản dịch direct+assistant self-review;0API,0review độc lập |
| 6 | Sau smoke QA: dịch khoảng 900, kiểm thêm 30, build 4 nguồn | Dataset version mới + notebook Run All + report | Snapshot/provenance/hash, chất lượng dịch, phân bố nguồn/split và group leakage kiểm lại | PARTIAL:20/900; còn880, kiểm thêm30sau khi dịch tiếp |
| 7 | Chuẩn bị runner/3 tầng và pilot trước benchmark | Response theo dataset version/hash, smoke 3 tầng, pilot cùng 30 ID | Bỏ resume chỉ theo ID giữa version; xác minh inference/chi phí/quota thực; đủ dữ liệu pilot rồi mới ước tính chạy dài | guard/selection có sẵn; pilot inference chưa chạy, MATH mới20câu |

## Kết quả thực thi và điều kiện đi tiếp

- [Báo cáo mới](../../2026-11-30/reports/084517-838098-gold-math-preparation.md) thay trạng thái kiểm hiện trạng trước đó; report 08:41 giữ nguyên làm lịch sử.
- 15 nhóm/30 dòng đã review có chủ đích; 16 dòng đổi nội dung (13 đổi gold), 12 xác nhận giữ, 2 giữ quarantine. Tổng correction 37. Conflict 15→1, quarantine 852→823; version mới 2.096 câu/ba nguồn, split 1.404/345/347. Không chứng nhận gold toàn bộ.
- Đã sửa batch limit 20: level 2–5 mỗi loại 5 và đủ 7 chủ đề. Strict resume và accept/reject gắn source/prompt/model/batch/translation hash; build chỉ nhập bản dịch đã duyệt. Hiện 0 bản dịch được accept, path này mới kiểm bằng fixture.
- Translator riêng chuyển sang `gemini-3.8-flash` theo docs/catalog; ba tầng routing giữ nguyên, giá null. 2.5 trả 404, hai lần 3.8 trả 504; dừng sau tổng 3 request/1 ID. Chưa dịch tiếp hoặc mở rộng 900.
- Runner guard dataset version/hash và log riêng đã có, pilot 30 ID cố định theo seed dùng chung ba tầng; mới dry-run ba nguồn, chưa inference. Ollama chưa có executable trong PATH, quota/giá/inference ba tầng chưa kiểm lại.
- Toàn suite 305 test pass; notebook 17 cell/10 code/2 hình Run All sạch 8,033 giây, output đã lưu/xem hình. Raw/legacy/prior version không đổi; chỉ local, không stage/commit/push/merge.

## Ưu tiên tiếp

1. Resume đúng batch 20 khi API ổn định, QA từng bản dịch rồi accept/reject với hash/bằng chứng; không tự coi timeout là sai toán hoặc nhãn routing.
2. Chỉ khi smoke QA đạt mới mở rộng 900, kiểm thêm 30, build bốn nguồn/verify/notebook. Chi phí/usage chưa biết vẫn null/unknown.
3. Rà nguồn/đơn vị cho hai ID 1772/4567 còn mơ hồ và nâng mẫu QA theo nguồn, không mở quarantine tự động.
4. Chuẩn bị Ollama và inference ba tầng trước pilot thật; chốt chi phí/tốc độ từ số liệu thực, không từ catalog/dry-run.

## Chẩn đoán tiếp nối 091625-200492-gemini-error-diagnosis

Probe REST một request ngắn trả503 UNAVAILABLE/high demand; trước đó 404 model cũ và504 model mới. Chưa xác minh billing/tier/quota của project và chưa có lỗi429 được lưu, nên không kết luận lỗi do key free tier. [Chi tiết](../../2026-11-30/reports/091625-200492-gemini-error-diagnosis.md). Các mốc review/version/notebook đã hoàn tất giữ nguyên; smoke vẫn chờ response thành công/QA trước batch900.

### Thử câu hỏi ngắn 094325-992872-gemini38-short-probe

Theo yêu cầu người dùng: model3.8 Flash, một prompt 1+1 rất ngắn, một request/zero retries. HTTP 503, provider UNAVAILABLE, response ``. [Kết quả](../../2026-11-30/reports/094325-992872-gemini38-short-probe.md). Chưa chạy batch dịch tiếp hoặc thay đổi các mốc QA.

## Đợt dịch trực tiếp 095108-694838-math-direct-translation

Theo điều chỉnh của người dùng: dịch ngay batch20 trong phiên Codex, không dùng API key/token nội bộ hoặc gọi provider. Giữ source IDs/hash/LaTeX/số/biến, ghi generator assistant_session và model/token/cost unknown. Các bước: (1) đã dịch20; (2) self-review ngữ nghĩa + kiểm máy đạt, không gọi là review độc lập; (3) đã nhập version riêng/verify; (4) notebook Run All sạch và report đã lưu. API Gemini chỉ là một nhánh tự động hóa tùy chọn, không chặn phương pháp này.

### Kết quả đợt direct

20bản dịch được assistant self-review và nhập version `095108-694838-math-direct-translation`. Tổng2.116câu, split1.416/349/351; giữ nguyên gold, 0nhóm phát hiện xuyên split. Notebook03 có11cell/6code/1hình, RunAll8,443giây/0lỗi. Cần dịch tiếp880và thực hiện kiểm bổ sung trước khi chốt bộ900; API không phải điều kiện bắt buộc. [Report](../../2026-11-30/reports/095108-694838-math-direct-translation.md).
