# MODEL-01-MIGRATE — chuẩn bị migration và sửa lỗi token counting

- Ngày **02/12/2026**, Asia/Ho_Chi_Minh; run `194328-259319-gemini-migration-preparation`, sinh bằng `src.reporting.new_report_run("gemini-migration-preparation")`.
- Người dùng yêu cầu kiểm tiến độ, tiếp tục và tìm cách xử lý Gemini cũ không còn hỗ trợ. Đã đọc workflow/templates/tuần1–2/handoff, kiểm Git trước ghi; không delegate.
- **DONE phần chuẩn bị; live BLOCKED chờ chốt candidate + USD cap.** Model smoke vẫn 1/3; không generation/pilot/labels mới.
- [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Plan](../../templates/plans/gemini-migration.md).

## Việc thực chạy

Đối chiếu hiện trạng: V2 local 2.995 dòng đã bàn giao kỹ thuật; RESEARCH/METRIC/LABEL-PREP xong. Mốc trước có 469 tests PASS, readiness 0 assigned/30 unknown. Không rebuild hoặc review lại dữ liệu, không lặp local probe đã PASS.

Xác minh tài liệu Google và catalog read-only của API key hiện hành. Từ **01/12/2026**, hai alias 2.5 tự chuyển sang `gemini-3.5-flash-lite` và `gemini-3.8-flash`. Giá Standard công khai tương ứng là 0.30/2.50 và 0.75/3.75 USD/Mtokens đến 31/12/2026; giá 3.8 tăng thành 1.50/7.50 từ 01/01/2027. Đây chưa phải giá effective của account. [Nguồn](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/official-sources.json).

Tạo profile opt-in `configs/models.gemini3-candidate.yaml`, dùng thinking level minimal cho flash và medium cho pro-role, bỏ temperature. Thêm chọn profile bằng `NLP_MODELS_CONFIG` và cache client theo profile. Default config giữ hash. Fingerprint ghi điều kiện sampling/effective temperature; thay model/thinking/cap/prompt cần contract và namespace riêng. Nhãn vẫn theo thứ tự local/flash/pro; chưa giả định kết quả model monotonic.

Metadata API của hai model PASS. Hai lần SDK count ban đầu FAIL trước HTTP vì `system_instruction` không được hỗ trợ trong `CountTokensConfig` của Developer API. Kiểm source SDK 2.33.0 và Google API proto; sửa sang REST countTokens với full `generateContentRequest`, gồm exact system + prompt, nested model, key header, timeout và không redirect. Hai REST calls PASS, 105 input tokens/model. Giữ cả failure và correction để không nhầm hai SDK invocations với hai HTTP requests.

## Kết quả và lỗi có trace

| Phép kiểm | Kết quả |
|---|---|
| Targeted đầu | 59 PASS / 2 FAIL: mock SDK lambda thiếu self, không network |
| Targeted sau sửa mock | 61 PASS / 0,89s |
| Full suite cuối | **487 PASS / 3,80s**, 18 test mới |
| Metadata | 2/2 PASS; catalog trước đó có cả hai replacement |
| SDK count đầu | 2 FAIL trước HTTP; 0 HTTP count; đã lưu correction |
| REST count sau sửa | 2/2 PASS, 105 input tokens/model; 0 generation |
| CLI dry-run | 3/3 tầng cùng 30 train IDs/seed42/nguồn8/8/7/7; response root chưa tạo |
| Candidate contract | Dataset/version/manifest và ba model/config fingerprints PASS |
| Notebook15 đầu | FAIL import src vì nested runner thiếu project ROOT trong sys.path; chưa lưu output PASS |
| Notebook15 cuối | Process Python sạch/in-process IPython: 5 code cells, 0 lỗi, 0,487s; 5 bảng HTML; network blocked |
| Gemini generation / pilot responses / labels mới | 0 / 0 / 0; accuracy/cost/latency model unknown |

[Tests](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/tests-full.json) · [Metadata/SDK failure](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/gemini-preflight.json) · [Correction](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/count-sdk-failure-correction.json) · [REST counts](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/count-rest-preflight.json) · [Contract](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/response-contract.candidate.json) · [Dry-runs](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/dry-run-three-tiers.json) · [Notebook execution](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/notebook15-execution.json).

[Notebook15](../../../notebooks/15_gemini_migration_readiness.ipynb) là giao diện offline dùng logic shared. Run All không gọi API hoặc ghi response/labels. Mẫu hiển thị mặc định not_reviewed, không ghi đè review metadata của dữ liệu. Đã đọc lại output và cấu trúc năm bảng HTML; không gọi đây là screenshot visual QA hoặc external Jupyter kernel.

## Dữ liệu và giới hạn

V2 giữ **2.995 dòng/MATH900**, train/val/test **2008/493/494**. Dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Không sửa ID/gold/question/ký hiệu toán/registry/split/quarantine. Human review đã xác nhận từ trước, không yêu cầu review lại toàn bộ.

Counting PASS chỉ xác minh tokenizer API, chưa chứng minh generation/quota/billing/chất lượng. Pre-count có thể khác lượng input tính phí. Guard không bảo đảm hóa đơn hoặc hủy request. `rpm:2` là dispatch setting. Candidate pro-role dùng Flash3.8, chưa chốt thí nghiệm cuối cùng; default2.5 vẫn bị chặn. Không đổi key/provider hoặc lấy token đăng nhập.

Đã chuẩn bị năm lệnh smoke/pilot với tổng invocation caps **1,86 USD**, trong trần đề xuất **2 USD**; **chưa chốt và chưa chạy**. Không suy chi phí model bằng0; chưa xem bill/quota account. [Run plan](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/bounded-run-plan.json) chứa lệnh review được; công việc tiếp theo nằm trong templates.

## Templates, file và Git

Đã cập nhật templates ngay sau catalog, API changes, test FAIL/PASS, SDK failure/full suite/REST counts, contract/dry-run và Notebook FAIL/PASS. Dashboard/progress/task/model-pilot/tuần1–2 và migration plan trỏ report này. Preparation DONE không biến model/pilot/labels hoặc tuần thành DONE.

Code đổi: `src/config.py`, `src/llm_client.py`, `scripts/run_models.py`. File mới: candidate config, `tests/test_gemini_migration.py`, Notebook15 và `docs/templates/gemini-migration.md`. Cập nhật tracking/root README/day README/docs index/report. Workspace dirty có sẵn được giữ; branch `data/math-gold-batch02`, không stage/commit/push/merge.

Kiểm bàn giao read-back/hash/link/`git diff --check` lưu tại [handoff-checks.json](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/handoff-checks.json). Chỉ kết luận theo trạng thái thực của artifact; không test lại chỉ vì prose.


**Kiểm bàn giao PASS:** 51/51 file baseline được bảo vệ giữ hash; default config, dataset/manifest và notebook cũ không đổi. 250 liên kết local/0 broken; source hashes và Notebook15 execution hash khớp; `git diff --check` PASS. Không tạo response root mới, không stage/commit/push/merge.
