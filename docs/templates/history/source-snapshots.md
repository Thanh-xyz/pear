# Kế hoạch: snapshot nguồn có revision và provenance

> **BẢN LƯU LỊCH SỬ:** giữ nội dung của tài liệu trước khi gom cấu trúc. Không cập nhật tiến độ tại đây; xem [tiến độ chung](../progress.md) và [nhiệm vụ hiện hành](../next-steps.md).

- Ngày / múi giờ: 2026-11-29 / Asia/Ho_Chi_Minh.
- Trạng thái: hoàn thành raw snapshot/verify/notebook; người dùng yêu cầu tiếp tục snapshot và chia việc cho agent. [Báo cáo](../../2026-11-29/reports/205413-954326-source-snapshots.md).
- Tiếp nối: [kế hoạch dữ liệu](../plans/data-pipeline.md), [bàn giao agent](../../2026-11-29/reports/204336-147846-agent-team-handoff.md).
- Mục tiêu: tải file gốc bốn nguồn theo commit SHA, lưu bất biến, manifest/count/schema/hash và bằng chứng nguồn/license; giữ nguyên dataset 2.096 câu.
- Input: `configs/data.yaml`; dataset SHA-256 `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`; Python `.venv`, datasets 5.2.0, huggingface-hub 2.4.0, pandas 2.3.3, pyarrow 25.0.1.
- Run-id: `205413-954326-source-snapshots`; artifact riêng tại `data/processed/audits/2026-11-29/205413-954326-source-snapshots/`.

## Phạm vi nguồn

| Nguồn | Repo/cấu hình | Split tải |
|---|---|---|
| vimathqa | vinhnq29/vietnamese-elementary-math | vimathqa_train_v1, vimathqa_test_v1 |
| vigsm8k | hllj/vi_gsm8k | train, test |
| vnhsge | Elfsong/vnhsge-v / Mathematics | test |
| math_vi | EleutherAI/hendrycks_math / 7 chủ đề hiện có | train; tiếng Anh gốc, chưa dịch |

Không tự đổi nguồn, sửa gold, chuẩn hóa/build lại dataset, chia split, dịch hay gọi model API. Raw snapshots có thể chứa hình trong shard đã chọn; không tải thêm cấu hình không thuộc phạm vi. Trước tải xem kích thước, giới hạn tổng file được chọn 500 MB; hiện có khoảng 12 GB đĩa trống.

## Ownership và trình tự

| Thứ tự | Agent / công việc | Được ghi | Kiểm chứng / trạng thái |
|---|---|---|---|
| 1 | research_reader: kiểm repo SHA, card/license/schema/split | notes/source-provenance.md, source-discovery.json riêng | hoàn thành; 4 pin khớp curator, 2 license unknown |
| 2 | source_curator: downloader/reader/manifest và tải pinned raw | src/data_sources.py, scripts/fetch_data.py, tests/test_data_sources.py, data/raw/**, curator-result.json | hoàn thành; 4 snapshot/12 partition/24.753 dòng raw |
| 3 | qa_reviewer: review contract/code rồi manifest/hash | chỉ đọc; reproducer tạm nếu cần | hoàn thành; độc lập kiểm 24 file/hash/count và read-back PASS |
| 4 | notebook_analyst: giao diện snapshot sau khi contract ổn định | notebook mới và artifact riêng | hoàn thành; 19 cell/9 code/1 figure |
| 5 | Coordinator: tích hợp pin config, full test, report/index/progress | configs/data.yaml, docs chung, artifact tổng hợp | hoàn thành; 176 test pass, verify/reuse không đổi hash |

Một file có một writer; agent không spawn tiếp và không làm Git ghi. Lời gọi model của runtime Codex phục vụ điều phối; project inference/translation/benchmark không nằm trong đợt này.

## Điều kiện đạt

- Revision là commit SHA, file tải ở chính SHA đó, lưu raw bytes và README/metadata nguồn.
- Manifest có repo/config/split, đường dẫn/file SHA-256/size, count/schema, row locator ổn định, thời gian UTC, phiên bản thư viện, thông tin license có nguồn; chưa rõ ghi unknown.
- File đã tồn tại phải verify trước reuse; corrupt/partial không bị ghi đè. Verify offline không cần network.
- Reader trả pandas và giữ text/ký hiệu/gold gốc; raw_id hoặc config/split/index phải truy lại được dòng gốc. Chưa gọi đó là dataset sạch/đủ điều kiện QA.
- Notebook mới Run All sạch, số liệu khớp manifest/CLI; kiểm độc lập hash/count và review phù hợp.
- Test phù hợp + toàn suite khi tích hợp, git diff --check, link/path và hash dataset trước/sau; không commit/push/merge.

## Bàn giao dự kiến

Report theo run-id mới, manifest/raw snapshots local, công cụ tải/verify/đọc lại offline, notebook summary, notes nguồn/license, pin cấu hình và bước correction/grouped split kế tiếp. Không suy ngược raw snapshot mới chính là revision đã tạo dataset cũ nếu thiếu bằng chứng.

## Kết quả và phần chưa làm

Đã đạt raw integrity/provenance theo phạm vi: 12 payload/32.025.157 byte, 24.753 dòng; dataset 2.096 câu giữ nguyên hash. Notebook/CLI khớp, 4 snapshot reuse không đổi file. Chưa xử lý toán/gold/trùng, chưa chuyển legacy build/translate sang snapshot; 2 nguồn thiếu license vẫn unknown. Chuyển các phần đó sang đợt adapter/correction, chưa đánh dấu toàn pipeline dữ liệu đã xong.
