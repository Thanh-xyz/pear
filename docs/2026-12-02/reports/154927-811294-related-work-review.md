# Sau human review: related work và chuẩn bị model/pilot

- Ngày địa phương: 2026-12-02, `Asia/Ho_Chi_Minh`.
- Run: `154927-811294-related-work-review`, sinh bằng `src.reporting.new_report_run("related-work-review")`.
- Task: RESEARCH-01 DONE; MODEL-01/PILOT-01 PARTIAL — chuẩn bị offline; tuần 01/02 chưa đạt inference/labels.
- Tracking: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [kế hoạch model/pilot](../../templates/plans/model-pilot.md).

## Việc thực chạy

Đọc AGENTS/WORKFLOW, docs index, dashboard/progress/next-steps, checklist tuần 1/2, kế hoạch tổng thể/DATA và handoff V2 mới nhất. Kiểm Git trước khi ghi; giữ branch `data/math-gold-batch02` và các thay đổi local có sẵn. Không delegate.

Người dùng xác nhận “human đã review data”. Ghi nhận xác nhận này để tiếp tục chuẩn bị model, không yêu cầu review lại toàn bộ. Không có phạm vi/ID/hash/disposition review trong thông tin vừa cung cấp nên không tự đếm coverage hoặc sửa registry/review metadata; DATA follow-up chưa có nguồn mới giữ riêng. [Attestation](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/human-review-attestation.json).

Đọc nguồn sơ cấp RouteLLM (bài toán, PGR/APGR/CPT, preference data và kết quả theo distribution), FrugalGPT (cascade/scorer/stop threshold) và README RouteLLM. Ghi [related_work.md](../../templates/notes/related_work.md); sửa chữ ký/mô tả APGR trong tuần 2 để yêu cầu cả curve thay vì ba accuracy đơn. Phân biệt strong-call share với USD và latency, CPT với accuracy tuyệt đối. [Source log](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/research-sources.json). Đây là reading summary, không reimplementation hoặc benchmark.

Chạy preflight bằng `.venv/bin/python`: kiểm Python và sự hiện diện key (boolean, không in giá trị), đọc config ba tầng, GET `/api/tags` ở host local. Chạy CLI `scripts.run_models --dry-run` lần lượt cho local/flash/pro, cùng V2, split train, limit 30, workers 1; đối chiếu ID, thứ tự, seed/hash bằng pandas và hàm `content_hash` dùng chung.

## Kết quả mới đã xác minh

| Phép kiểm | Kết quả |
|---|---|
| Python | 3.10.12, đúng `.venv/bin` |
| Gemini key | Có mặt; chưa xác minh inference/quota |
| Ollama metadata | Reachable; có model cấu hình `qwen2.5:3b` |
| CLI dry-run | 3/3 exit 0; cùng 30 ID và thứ tự |
| Pilot scope | 30 train IDs, seed 42; MATH 8 / VG 8 / VM 7 / VNH 7 |
| Dataset SHA-256 | `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128` |
| Manifest SHA-256 | `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359` |
| Generation mới | 0; không Gemini/Ollama generation, không nhãn |
| Usage / cost | null; chưa đo inference, giá chưa xác minh ở đợt này |

[Preflight](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/model-preflight.json) · [Pilot IDs/hash + ba kết quả dry-run](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/pilot-selection.json).

## Code inspection và giới hạn

Runner có version/hash guard, dry-run và deterministic pilot selection. Chưa có cap tổng USD, deadline hay tổng attempt ở CLI. Config retry=5 cho tối đa 6 attempt ở vòng project; retry nội bộ SDK chưa audit. Timeout request không phải deadline batch. Latency thành công hiện chỉ bao gồm attempt cuối, chưa gồm backoff/rate-limiter/prior attempts. Không sửa source hoặc tuyên bố benchmark end-to-end đã đúng; các phát hiện này được đưa vào phần công việc tiếp trong template model/pilot.

Đủ 30 ID được chọn không đồng nghĩa pilot đã trả lời. Metadata/key present không đồng nghĩa smoke đúng ba tầng. Chưa đo accuracy, tốc độ local, chi phí hoặc mức tiết kiệm. Tên model/giá/quota hiện có trong config chưa được kiểm lại với provider trong đợt này. Không lấy kết quả hai paper làm dự toán cho dataset Toán tiếng Việt.

Một patch docs ban đầu không áp dụng do context dòng không khớp; đã đọc lại mục tiêu và cập nhật từng phạm vi nhỏ. Không có dữ liệu/source nào bị ghi do lỗi này.

## Kiểm chứng và bàn giao

Chỉ thay documentation và thêm artifact audit/selection. Không thay `.env`, config model, dataset, registry, source/test code hoặc notebook. Không cần pytest/Run All mới cho phần prose/metadata preparation; 379 test và Notebook12 PASS được giữ nguyên là bằng chứng đợt trước, không phải lượt chạy của report này.

Đã cập nhật dashboard/progress/next-steps/DATA-completion và tuần 1/2, root/docs/day index; RESEARCH-01 TODO→DONE, MODEL-01/PILOT-01 TODO→PARTIAL (preflight/selection). Tuần 1 vẫn PARTIAL, tuần 2 chưa inference. Công việc kế tiếp cụ thể ở [model-pilot](../../templates/plans/model-pilot.md), không duy trì backlog theo ngày.

File chính của đợt: `docs/templates/notes/related_work.md`, `docs/templates/model-pilot.md`, các tracking templates, `README.md`, `docs/README.md`, day index và report này. Audit files ở thư mục run ignored by Git. Không stage/commit/push/merge.

Kiểm bàn giao cuối được lưu trong [handoff-checks.json](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/handoff-checks.json): hash read-only 62 file bảo vệ, local links, `git diff --check`, read-back và trạng thái Git. Chỉ báo PASS theo kết quả artifact đó; không dùng kiểm cấu trúc để chứng nhận nội dung toán.

Kết quả kiểm bàn giao thực chạy: **PASS**, 62/62 protected hashes không đổi, 224 local links/0 broken, `git diff --check` exit 0. Cả ba tầng còn 30 pending IDs mỗi tầng. Đã đọc lại các view và lưu hash documentation; không có lượt test/notebook/generation mới.
