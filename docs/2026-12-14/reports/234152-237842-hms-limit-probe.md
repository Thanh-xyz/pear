# Test giới hạn luồng điều phối DeepSeek HMS

- **Thời gian:** 2026-12-14 23:41 (`Asia/Ho_Chi_Minh`)
- **Run ID:** `234152-237842-hms-limit-probe`
- **Trạng thái:** **DONE scoped** — đã đo giới hạn thật; không thay đổi dữ liệu/nhãn/model bài toán.
- **Liên kết:** [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) ·
  [Luồng chi tiết](../../templates/plans/hms-worker-flow.md) · [Report trước](223237-962866-hms-opencode-worker-flow.md)

## 1. Câu hỏi cần trả lời

1. Đang chạy đúng vai Coordinator chưa?
2. Coordinator DeepSeek có thật sự spawn subagent song song được không?
3. Giới hạn thực tế ở đâu: token/lượt, số worker, kích thước ngữ cảnh?
4. Có rủi ro mất dữ liệu âm thầm không?

## 2. Kết luận ngắn

| Câu hỏi | Kết luận | Bằng chứng |
|---|---|---|
| Đúng vai Coordinator | **Đúng** — phiên chạy `hms/deepseek-v4.1-flash-free` | `opencode debug agents` |
| Spawn subagent thật | **Có**, 2 subagent song song, đúng role | `data/processed/audits/2026-12-14/limit-probe/coordinator/result.json` |
| 3 worker song song ghi file | **PASS 3/3**, JSON hợp lệ, không xung đột | `.../limit-probe/parallel-result.json` |
| Giới hạn số worker | Luồng đặt **3**; OpenCode không chặn cứng, `subagent_depth` mặc định 1 | docs OpenCode |
| Chi phí/lượt tối giản | **11.979 token input** | probe baseline |
| Chi phí 1 việc 2 subagent | **71.420 token input** tổng coordinator | `coordinator/result.json` |
| Mốc file đính kèm | ~**600 KiB** (614.400 byte): dưới thì nạp đầy, trên thì **bị cắt/bỏ** | `context/inline-threshold.json` |
| Mất dữ liệu âm thầm | **CÓ** — file lớn không báo lỗi, chỉ còn phần đầu | probe `over`, `sz650` |

Giới hạn nguy hiểm nhất không phải token, mà là **file lớn bị cắt mà không có cảnh báo**.

## 3. Chi phí đo được

| Phép đo | Token input | Ghi chú |
|---|---|---|
| 1 lượt tối giản (`OK`) | 11.979 | nền của mọi lượt |
| Coordinator + 2 subagent + tự kiểm | 71.420 | 5 step, 5 tool call |
| 1 worker Codex (input mới) | ~3.970 | phần tăng thêm mỗi worker |
| Worker chạy nền, cache đọc | 12.032–12.928 | cache hit tốt khi brief lặp cấu trúc |

Suy ra: việc 2 subagent ≈ **71k token**; việc 3 subagent ≈ **101k token** → ngân sách 100M đủ khoảng
**1.000–1.400 việc** kiểu này, *nếu* coordinator không đọc tài liệu lớn.

Điểm chí tử: đọc trọn 7 file bắt buộc (~91k token) mỗi lượt làm số lượt tụt từ ~7.150 xuống **~966**.

## 4. Phát hiện quan trọng: ngưỡng ~600 KiB và cắt im lặng

Đo bằng file tổng hợp tiếng Việt, marker ngẫu nhiên ở đầu/giữa/cuối:

| Kích thước file | Token input nhận được | Nội dung |
|---|---|---|
| 154.890 B (20k dòng) | 63.090 | đầy đủ, trả lời đúng |
| 432.846 B | 179.106 | đầy đủ (đầu + giữa + cuối) |
| 588.842 B | 227.038 | đầy đủ |
| 604.945 B | 224.441 | đầy đủ |
| 614.388 B | 12.253 | **chỉ còn phần đầu** |
| 936.890 B | 12.694 | **chỉ còn phần đầu** |
| 2.148.843 B | 12.357 | **chỉ còn phần đầu** |

Ngưỡng nằm giữa **604.945** và **614.388** byte. Mốc 600 KiB = 614.400 byte, nhưng file 614.388 vẫn bị bỏ,
nên giới hạn áp lên **tổng mục đính kèm (file + phần vỏ tin nhắn/JSON)**, không phải riêng nội dung file.
Con số an toàn để dùng: **≤ 600.000 byte**. Vượt mốc, OpenCode
không nạp file và **không báo lỗi**; model chỉ thấy phần đầu, vẫn trả lời tự tin là "đã đọc toàn bộ".

Hệ quả thực tế: nếu coordinator/worker `--file` một file >600 KiB rồi tin câu trả lời mà không kiểm,
kết luận có thể dựa trên dữ liệu thiếu. Đây là lý do brief phải dùng **hash + đường dẫn** thay vì đính kèm nội dung.

## 5. Spawn subagent: có, nhưng có điều kiện

Lượt kiểm `hms-coordinator` nhận 2 việc độc lập đã:

- gọi tool `subagent` **2 lần** với đúng `agent: qa_reviewer` và `agent: notebook_analyst`;
- tự chạy thêm `git status`, `grep`, `wc`/`sed` để **kiểm chứng lại** kết quả worker;
- trả lời tiếng Việt có bảng, nêu rõ giới hạn ("T1 chỉ đọc mã, chưa chạy test"), và **không** tạo report/templates.

Tổng 5 step, 71.420 input / 1.806 output. Nghĩa là mô hình điều phối *thật sự* dùng được, không chỉ trên lý thuyết.

## 6. Bài học về chi phí test

Đợt này chạy **27 lượt probe, ~1,57 triệu token input**. Năm lượt đắt nhất (222k–227k) chiếm ~1,1 triệu
chỉ để dò một con số ngưỡng. Bài học:

- Dò ngưỡng bằng file lớn là cách **tệ nhất** về token; đúng ra chỉ cần 1–2 mốc nhị phân.
- Không nên đính kèm nội dung để "kiểm tra model"; dùng hash/`grep`/`wc` là đủ và rẻ.
- Với ngân sách 100M, **mỗi lượt nạp tài liệu lớn phải được coi là hành động có giá**.

Đề xuất đưa vào luồng: cấm `--file` cho file >100 KB; brief chỉ chứa hash + đường dẫn.

## 7. Lỗi công cụ đã sửa trong đợt này

`scripts/worker_brief.py --summarize <thư mục>` trước đây chỉ quét `*.json` một cấp, nên layout thật
`workers/<task_id>/result.json` **không gộp được** (`Không tìm thấy file JSON nào`). Đã sửa:

- quét đệ quy `rglob("*.json")`;
- bỏ qua file không phải object JSON hoặc JSON hỏng, in cảnh báo ra `stderr`;
- thêm 2 test: `test_cli_summarize_recurses_into_task_folders`, `test_cli_summarize_skips_non_object_json`.

Kết quả: `tests/test_worker_brief.py` **30 passed**; `--summarize` gộp đúng 3/3 worker `PAR2-A/B/C`.

## 8. Kiểm chứng đã chạy

| Kiểm | Lệnh | Kết quả |
|---|---|---|
| Cấu hình agent | `opencode debug agents` | `hms-coordinator` primary `hms`; 8 subagent `codex` |
| Quyền chặn secret | `opencode debug agents` perms | `deny` cho `*.env`, `*.env.*`, `.secrets/*`, `git push/reset/clean` |
| Coordinator spawn | `opencode run --agent hms-coordinator` | 2 subagent + 3 tool tự kiểm, JSON hợp lệ |
| 3 worker song song | 3 process nền cùng lúc | PASS 3/3, chồng lấn thật (bắt đầu cách 0,4–7 s) |
| Hợp đồng từng kết quả | `worker_brief.py --validate` | PASS 3/3 |
| Gộp kết quả | `worker_brief.py --summarize` | 3 worker, `ready_to_integrate: true` |
| Unit test | `pytest tests/test_worker_brief.py -q` | **30 passed** |
| Chốt chặn phạm vi ghi | worker ghi ra `/tmp` ngoài scope | 3/3 **từ chối ghi**, báo ngoài phạm vi |

Artifact: `data/processed/audits/2026-12-14/limit-probe/` (`coordinator/`, `context/`, `workers/`, `parallel-result.json`).

## 9. Giới hạn còn lại

- Chưa test coordinator spawn **3** subagent trong một lượt (mới 2).
- Ngưỡng 600 KiB là **đo gián tiếp** qua token input, chưa đọc mã nguồn OpenCode để xác nhận hằng số.
- Chưa kiểm hành vi khi tổng ngữ cảnh (brief + kết quả + tài liệu) vượt 198k khai báo.
- Quota còn lại của HMS vẫn **không xác minh được** (`unknown`, không phải 0).
- Con số 100M chưa được đối chiếu với dashboard provider.

## 10. Đề xuất áp dụng ngay

1. Trong `worker-contract.md`: cấm `--file` với file >100 KB; bắt buộc dùng hash + đường dẫn.
2. Trong `hms-coordinator.md`: thêm quy tắc "không tin câu trả lời về nội dung file nếu chưa thấy hash/`wc`".
3. Ghi mức chi phí tham chiếu (11.979 / 71.420) vào tài liệu luồng để mọi phiên biết ngân sách.

## 11. Git

Chỉ local. Không stage/commit/push/merge. `git diff --check` sạch.
