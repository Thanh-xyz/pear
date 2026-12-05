# BASELINE-01-PREP — baseline offline và readiness

- Ngày **03/12/2026**, Asia/Ho_Chi_Minh; run `092427-062762-baseline-offline-preparation`, tạo bằng `src.reporting.new_report_run("baseline-offline-preparation")`.
- **DONE phạm vi code/fixture/offline; tuần02 vẫn PARTIAL.** Chỉ offline theo quyết định người dùng, không delegate/model/API call.
- [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Plan](../../templates/plans/baseline-preparation.md).

## Công việc thực chạy

Đọc AGENTS/WORKFLOW/docs index, dashboard/progress/next-steps, tuần02 và report EDA cuối; kiểm Git trước sửa, bảo toàn workspace dirty trên branch `data/math-gold-batch02`. Tiếp tục đúng BASELINE-01-PREP, không chạy lại EDA cấu trúc hoặc migration preparation.

Tạo [shared evaluator](../../../src/baselines.py), [fixture tổng hợp](../../../src/baseline_examples.py), [CLI](../../../scripts/run_baselines.py), [33 tests](../../../tests/test_baselines.py) và [Notebook16](../../../notebooks/16_baseline_offline_readiness.ipynb). Không sửa code label/metric/grader cũ. CLI từ chối overwrite; không ghi labels hoặc gọi provider.

Evaluator gọi shared `build_labels` để kiểm dataset/version/content/model/config hash và regrade trước metric. Một response thiếu/lỗi/truncated/grading mismatch sẽ giữ unknown, block full-scope comparison; không lọc complete cases. Cost/latency thiếu giữ null, báo coverage và known subtotal riêng.

B0/B1/B2 luôn local/flash/pro. B3 local→pro dùng SHA256(seed,ID), nested theo p và không phụ thuộc thứ tự input; tách realization khỏi kỳ vọng. Realized curve dedup theo số lượt Pro vì nested assignments trùng là giống hệt. Không nội suy quantile cho kỳ vọng; APGR/CPT hai curve tách riêng.

Tier-order Oracle giữ định nghĩa nhãn hiện hành. Min observed-USD Oracle chọn cost nhỏ nhất trong các tầng đúng; thiếu cost của bất kỳ tầng đúng nào thì block Oracle USD, tie theo tier order. Cả ba sai đều fallback local, tính cost/latency đã log, không bỏ câu hoặc cho chi phí0. Oracle dùng hindsight; latency chỉ selected-model replay, chưa đo overhead router/oracle.

## Kết quả synthetic — không phải benchmark model

Fixture **8 dòng**, val4/test4, seed42, source/model đều ghi synthetic. Synthetic dataset SHA `6a60cbd882104747104ac42471a9a9e8de7aadd6a9b6bb820e2956595deb20ea`; manifest hash trong fixture chỉ là descriptor in-memory, không phải manifest release thật.

| Policy | Synthetic accuracy | Synthetic cost total USD / 4 câu |
|---|---:|---:|
| B0 local |0.25|0.043|
| B1 flash |0.50|0.032|
| B2 pro |0.50|0.200|
| B* tier-order |0.75|0.101|
| B* min observed USD |0.75|0.063|

Hai split synthetic có cùng truth pattern được thiết kế để tính tay, không phải hai tập model observations độc lập. Nhãn toy0/2/1/3; có non-monotonic correctness và counterexample flash rẻ hơn local trên một câu cùng đúng. Oracle PGR2, không clip về1. APGR realization của seed42 là-0.125 trong fixture nhỏ này; analytic expectation0.5, thể hiện không được đánh đồng hai đường. Các số trên không dùng để kết luận về model/provider thật.

[Fixture](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/synthetic-fixture.json) · [Synthetic val](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/synthetic-val.json) · [Synthetic test](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/synthetic-test.json).

## Readiness thực, chỉ đọc

CLI check-only dùng đúng **30 train IDs/seed42 đã pin**, candidate response contract và V2 hiện hành. Kết quả **exit2=INCOMPLETE**, assigned0/unknown30, missing30/tier, response findings0 records/0IDs vì log0, baseline results0. Không đọc nội dung val/test để tính benchmark. Không tạo response namespace hoặc labels.

V2 **2.995 câu**, train/val/test2.008/493/494. Dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Selection/contract/scope-ID hashes được ghi vào receipt. Accuracy/cost/latency baseline thực vẫn unknown, không phải0.

[Readiness](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/real-pilot-readiness.json) · [CLI receipt](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/readiness-cli-execution.json).

## Kiểm chứng

- Targeted đầu **28PASS/1,90s**; sau đó thêm5cases kiểm contract thiếu và selection invalid. Full suite cuối **537PASS/5,71s**, không warning. [Targeted](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/tests-targeted.json) · [Full](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/tests-full.json).
- Notebook16 external clean ipykernel/nbclient: **7code cells/0errors/7HTMLtables/1embeddedPNG/2.488s**. Runtime socket probe PASS, source/fixture/report hashes khớp; output đã lưu. Kernel có cảnh báo localTCP không encryption, không lỗi execution. Guard không phải network-namespace sandbox. [Execution](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/notebook-execution.json).
- Đã xem PNG gốc: synthetic title, legend hai curve/hai Oracle, axes từ0/percent và chú thích fallback/overhead đều đọc được; không clipping/overlap. PNG embedded khớp byte-hash. Đã đọc output7bảng; không gọi đây là screenshot toàn Jupyter. [VisualQA](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/visual-qa.json).

## Giới hạn, templates và Git

Đây chỉ là code/fixture preparation. Chưa có benchmark/labels thật, chưa chạy API/model, chưa kiểm grader toàn nguồn hoặc đo router overhead. Tuần02 giữPARTIAL; smoke1/3 là mốc local cũ, pilot0/90. Không tự biến code/test PASS thành nghiệm thu model.

Đã cập nhật dashboard/progress/next-steps/week02 ngay sau từng kết quả targeted, synthetic/readiness, notebook, fulltests vàvisual. Week01 không đổi; task grader-prep tiếp theo mới TODO, chưa triển khai. File mới là ba module/CLI, test, notebook, plan, report; cập nhật README và chỉ mục ngày. Dataset/registry/config/oldnotebooks giữ nguyên.

Bàn giao hash/link/diff/read-back theo [handoff-checks.json](../../../data/processed/audits/2026-12-03/092427-062762-baseline-offline-preparation/handoff-checks.json); chỉ kết luận theo artifact cuối. Không stage/commit/push/merge. Backlog chỉ ở next-steps dùng chung.

**Bàn giao PASS:** giữ hash 207/207 tệp được bảo vệ; source hashes khớp. 1.057 liên kết local/0broken, diff/whitespace PASS. Đã đọc lại output/notebook/report/templates, số liệu khớp. Giữ branch `data/math-gold-batch02`, không stage/commit/push/merge.
