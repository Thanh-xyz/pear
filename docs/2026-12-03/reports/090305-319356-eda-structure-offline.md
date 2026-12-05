# EDA-01-STRUCTURE — hoàn thành EDA cấu trúc offline

- Ngày **03/12/2026**, Asia/Ho_Chi_Minh; run `090305-319356-eda-structure-offline`, sinh bằng `src.reporting.new_report_run("eda-structure-offline")`.
- **DONE phạm vi EDA cấu trúc; tuần 02 vẫn PARTIAL.** Người dùng chọn **chỉ làm offline, chưa gọi API trả phí**. Không delegate; chỉ làm local.
- [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Plan](../../templates/plans/eda-structure.md).

## Việc thực chạy

Đã đọc AGENTS, WORKFLOW, docs index, templates, tuần 1–2 và report bàn giao cuối; kiểm Git trước sửa. Giữ workspace dirty có sẵn trên branch `data/math-gold-batch02`. DATA V2, metric, label-prep và migration preparation đã xong phần kỹ thuật nên không làm lại. Đã hỏi quyết định về smoke/pilot và nhận chỉ làm offline, vì vậy tiếp tục EDA không phụ thuộc response.

Tạo [shared pandas EDA](../../../src/eda.py), [CLI](../../../scripts/eda_dataset.py), [17 tests](../../../tests/test_eda.py) và [Notebook01](../../../notebooks/01_eda.ipynb). Dùng chung version loader/manifest hash; không sửa ID, gold, question, split, registry hoặc provenance. CLI chỉ đọc, trừ khi chỉ định output-dir mới; từ chối ghi đè. Notebook không ghi data/response/label hoặc gọi model/API.

Input V2 `150506-226498-data-registry-v2`. Dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.

## Số liệu đã đo

| Nguồn | Train | Val | Test | Tổng |
|---|---:|---:|---:|---:|
| MATH | 604 | 148 | 148 | 900 |
| ViGSM8K | 670 | 165 | 165 | 1000 |
| ViMathQA | 603 | 148 | 149 | 900 |
| VNHSGE | 131 | 32 | 32 | 195 |
| Tổng | 2008 | 493 | 494 | 2995 |

Có **2.995 unique IDs / 2.932 nhóm**. Structural findings **0 records / 0 affected IDs**, nhóm xuyên split **0**. Đây chỉ là kiểm ID/group/split, không kiểm semantic quality/gold. MATH level 2–5 có 225 câu mỗi level. VNHSGE có 195 câu đủ điều kiện, target=null.

Độ dài chỉ tính trên **2.008 train rows**. Median Unicode code points theo MATH/ViGSM8K/ViMathQA/VNHSGE là **122/222/122/154**; p95 tương ứng **339,55/409,55/274,80/343,50**. Whitespace units không phải từ tiếng Việt hoặc model tokens. Val/test chỉ có thống kê cấu trúc gộp; không xem câu hỏi/gold để chọn prompt/feature. Mẫu seed 42 gồm 2 câu mỗi nguồn, tổng 8 train rows, mặc định `not_reviewed`; không nhận đã semantic review hoặc suy human coverage từ metadata.

[Summary](../../../data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/eda/summary.json) · [CLI receipt](../../../data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/cli-execution.json).

## Kiểm chứng và trace

- Targeted đầu **17 PASS / 1 warning** do Matplotlib `vert`; đã chuyển sang `orientation="horizontal"`. Receipt ban đầu được giữ.
- Full suite cuối **504 PASS / 4,15s**, không warning; thêm 17 tests so với 487 ở đợt trước. [Receipt](../../../data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/tests-full.json).
- Notebook01 chạy bằng **external clean ipykernel/nbclient: 7 code cells / 0 lỗi / 2,329s**, có **8 bảng HTML / 3 embedded PNG**. Seed 42 và data/manifest/source hashes khớp CLI. Lượt đầu 2,708s PASS; sau đó thêm runtime probe để xác minh socket guard và chạy lại. Lượt đầu chỉ xác nhận guard được cấu hình, chưa runtime-verify. [Execution cuối](../../../data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/notebook-execution.json) · [Lượt đầu](../../../data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/notebook-execution-initial.json).
- Đã xem trực tiếp contact sheet của cả 3 PNG: title/axis/legend đọc được, không clipping/overlap; trục số dòng bắt đầu từ 0, boxplot giữ outliers. Embedded PNG khớp byte-hash với CLI PNG. Đã đọc output 8 bảng; không gọi đây là screenshot toàn giao diện Jupyter. [Visual QA](../../../data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/visual-qa.json).
- Kernel phát cảnh báo local TCP không encryption khi khởi chạy; execution không lỗi. Guard chặn Python sockets, runtime probe xác nhận trước khi mở kết nối. Không coi guard này là network namespace sandbox.

## Giới hạn và mốc không đổi

Không có model/API calls mới, không đụng key/env/provider. Dataset responses vẫn **0/90**, labels **0 assigned / 30 unknown**. Smoke 1/3 là mốc local cũ. Accuracy/cost/latency/phân bố nhãn model giữ null/unknown; không coi response thiếu/lỗi là sai hoặc nhãn 3. EDA routing và baseline thực chưa hoàn tất; không chứng nhận chất lượng toàn bộ từ structural checks.

## File, templates và Git

File mới: `src/eda.py`, `scripts/eda_dataset.py`, `tests/test_eda.py`, `notebooks/01_eda.ipynb`, `docs/templates/eda-structure.md`, report và chỉ mục ngày. Cập nhật root README, docs index, dashboard, progress, next-steps và week02 ngay sau kết quả CLI/notebook/tests/visual và quyết định offline. Week01 không đổi. BASELINE-01-PREP mới ghi TODO, chưa nhận đã triển khai; công việc tiếp theo chỉ duy trì tại [next-steps](../../templates/next-steps.md).

**Bàn giao PASS:** 201/201 tệp được bảo vệ giữ hash, gồm dataset/manifest, default/candidate config và các notebook cũ; source hashes khớp. Kiểm **1.024 liên kết local / 0 broken**, `git diff --check` PASS, whitespace các file mới PASS. Response root candidate vẫn chưa tạo. Đã đọc lại report/templates/notebook output và đối chiếu số liệu. [Handoff checks](../../../data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/handoff-checks.json).

Giữ branch `data/math-gold-batch02` và các thay đổi cũ. Không stage/commit/push/merge.
