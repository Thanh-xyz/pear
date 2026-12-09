# LABEL-01 toàn bộ dataset — PARTIAL/BLOCKED

Run `141759-054742-full-dataset-labels`, ngày07/12/2026, Asia/Ho_Chi_Minh; tạo bằng `src.reporting.new_report_run`. Yêu cầu: “gắn label cho toàn bộ trước đi”. Đã ưu tiên LABEL toàn bộ trước router trong [next-steps](../../templates/next-steps.md) và [progress](../../templates/progress.md).

**Mục tiêu gán nhãn thực cho2995IDs chưa hoàn tất.** Bảng đủ2995rows đã xuất, nhưng70assigned/2925null. Xuất bảng không được coi là gắn xong toàn bộ nhãn. Không giả nhãn độkhó hoặc coi thiếu response là sai/label3.

## Thực chạy và artifact

Dùng CLI `scripts.make_labels` với pinned dataset/contract/response manifest, explicit source reviews và `--allow-incomplete`; bỏ scope-selection train70 để bao phủ toàn bộ dataset. CLI trả **exit2/INCOMPLETE** đúng dự kiến; không sửa runtime. Socket/requests bị chặn trong export và notebook parity.

[labels-all.jsonl](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/labels-all.jsonl) có **2995IDs/2932groups**, split2008train/493val/494test; SHA256 `2193ce577ac5572941440d0b12038132675b118b3195b177af8edaf678d6c2eb`. ID/gold chuỗi đã kiểm đủ2995rows; không cross-split groups. Toàn bộ70nhãn/fieldprovenance cũ khớp bảntrain70; distribution35/34/1/0, mọiunknown giữnull/need_strongnull. Giữ21inheritedfindings/17IDs, không semantic review mới hoặc chứng nhận human/independent review.

Inventory toàn bộ13rawresponseJSONL: **270physicalrows**, trong đó210khớp current model/config contract; không có current-contract ID ngoài70. Các response V1 khác fingerprint không dùng lấpnhãn. [Physical inventory](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/physical-response-inventory.json).

[Missing response queue](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/missing-response-slots.csv) chứa **8775slots** (2925/tier): ID/source/split/group/questionhash/model/config/status, không có gold trong queue hoặc nhãn đoán.2925IDs thiếu gồm1938train/493val/494test. [Coverage](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/coverage-source-split.csv) · [Verification](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/coverage-verification.json).

## Vì sao chưa dispatch

Provider nativeinput/framing và dailyremaining/reset/pool/concurrentusage vẫn thiếu evidence theo [protocol hiện hành](../../templates/plans/provider-evidence-probe.md). Không dùng lại metadata/tokenizer cũ làmproof hoặc resetspent để launch. Packet32 chưa dùng và caps giữ nguyên; queue2995không phải live admission hoặc authorization164+extras. Có8775slots chưa thực hiện; không có generation/API mới trong run này.

Fullscope labeling bao gồm val/test với model/prompt/config đóngbăng; không tune từ heldout. Chưa gọi model trên heldout hoặc báo heldoutmetrics. Sau admission mới có thể thu/chấm missingresponses rồi export lại version mới; bước tiếp nằm trong taskboard chung. Không báo đầyđủ2995labels từ70labels sẵn có.

## Kiểm chứng

[Notebook43](../../../notebooks/43_full_dataset_label_coverage.ipynb) clean Run All **4code/0errors/4tables/2,243s**, CLI byte/summary parity khớp với expectedexit2 dưới networkdeny, kernel shutdown đạt. Đã xem render toàn bộ4tables/source-split12rows/split-tier9rows và9previews `not_reviewed`; không clipping. [Execution](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/notebook-execution.json) · [Visual](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/visual-review.json).

**3285 pre-existing protected files giữhash;105testedsourcepins/0drift**. Dùng lại fullsuite1287PASS/14,01s của đợt R1-tree, không rerun runtime tests do không đổi source/config/tests. [Protected check](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/protected-check.json). Final documentation/link/diff/hash/readback ở [verification](../../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/verification.json).

## Tracking và Git

Đã cập nhật templates README/progress/next-steps/week02/week03, planmetrics-labels và docs/day index; thêm Notebook43. Data/output/queue mới trong ignored run folder. Giữ code, dữ liệu, notebook và thay đổi trước phiên. Git main=origin/main5010090; không stage/commit/push/merge. LABEL-01/FULL-DATASET vẫn PARTIAL/BLOCKED_MISSING_RESPONSES; ưu tiên này giữ trước R2/R3.

Final documentation/navigation: **17PASS/0,19s**. Không lặp kernel hoặc runtime tests sau prose.
