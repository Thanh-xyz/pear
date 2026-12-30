# Báo cáo: Ghi chú phương pháp R4–R7

- Ngày địa phương/UTC/run-id: 2026-12-27 / AP12002
- Task ID/tuần và phạm vi thực chạy: AP12002 / week04; đọc mã nguồn R4–R7 và artifact đã có, tổng hợp bản nháp phương pháp. Không chạy lại model, audit, test hoặc notebook.
- Trạng thái theo bằng chứng: WARN (đã mô tả cơ chế; bằng chứng thực nghiệm R4 được cung cấp một phần, R5–R7 chưa có bảng đánh giá đầy đủ)
- Theo dõi chung: coordinator cập nhật `docs/templates/progress.md` và `docs/templates/next-steps.md`.

## Việc đã thực hiện và artifact

Đã đọc và đối chiếu:

- `src/routers/phobert.py` (SHA-256 `293b52e1e545bbed778191a68e522b37981ef9dd343bd0dc333c738529af88bf`)
- `src/routers/phobert_checkpoint.py` (SHA-256 `f9137083c9c302a293b27c257073516c8acf6b0f6ae780b144af3e3b3bfd0e03`)
- `src/routers/llm_router.py` (SHA-256 `237c78670e958a997c8df40f5911e4c48c98a06c01acc778f4f27131af9c5b26`)
- `src/routers/cascade.py` (SHA-256 `20c6b299af90972cbbbe005f76d1af57a5dfb9ad174a05531c43270112ad85`)
- `src/routers/hybrid_cascade.py` (SHA-256 `bd3481cc8eb44d62186875e72e379dae0cfd99503d034019a8b4380afb4c14ad`)
- `data/processed/autopilot/20261222-sol2/artifacts/AP033/metadata.json`, `phobert.csv` (fixture synthetic, `seed=33`, `n_phobert=4`, review status `not_reviewed`)
- `docs/2026-12-27/reports/AP12001.md` (phân tích val không đơn điệu; Pro chỉ có 23 cặp hợp lệ trong phép so sánh đó).

Lệnh đã chạy để kiểm tra phạm vi và bằng chứng: `rg -n ... src/routers/...` để định vị class/hàm; `sed -n ...` để đọc các đoạn triển khai; `sha256sum src/routers/...`; `cat .../AP033/{metadata.json,phobert.csv}`; `rg -n 'AUC|PhoBERT|checkpoint|label' ...`. Không có lệnh gọi API/model hay lệnh đánh giá mới.

## Kết quả và kiểm chứng

### R4 — PhoBERT

- **Cơ chế / đầu vào / đầu ra:** nhận chuỗi `question`; tùy cấu hình có tách từ tiếng Việt, giữ các đoạn toán được nhận diện; tokenizer padding/truncation với `max_length` mặc định 256, xử lý theo batch. Checkpoint cục bộ được nạp lười bằng PyTorch, PyTorch int8 hoặc ONNX CPU. Ba logit độc lập theo thứ tự `local`, `flash`, `pro` được biến đổi thành `p_t = sigmoid(logit_t / temperature)`. Đây không phải softmax; tổng ba điểm không bị ép bằng 1. Chính sách chọn tầng là tầng rẻ nhất có điểm đạt ngưỡng; nếu không có tầng đạt thì Pro.
- **Huấn luyện / nhãn:** việc huấn luyện nằm ngoài router, trong notebook Kaggle dùng `vinai/phobert-base-v2`, ba đầu BCE độc lập với các cột `correct_local`, `correct_flash`, `correct_pro`; nhãn thiếu/skipped được mask, không đổi thành 0. Notebook có kiểm tra tách `group_id`, không overlap train–val, cấm final training khi thiếu val hoặc có nhãn test. `phobert_checkpoint.py` yêu cầu manifest, backbone/tokenizer cục bộ, `label_order` đúng và kiểm finite state.
- **Bằng chứng:** theo kết quả coordinator cung cấp: AUC val local **0,7053**, Flash **0,6577**, Pro **0,5923**. Pro chỉ có **23 mẫu hợp lệ** trong phép đo được nêu. Checkpoint được chọn theo chính val nên các AUC này có nguy cơ lạc quan; chưa có bằng chứng độc lập trên test trong task này. Artifact AP033 chỉ là **4 mẫu synthetic**, không phải latency/checkpoint/val thực; không dùng để chứng nhận chất lượng. Trạng thái: **ĐÃ ĐO** cho AUC val được coordinator cung cấp; **CHƯA XÁC MINH ĐỘC LẬP** trong artifact task cho từng con số.
- **Rò rỉ có thể có:** chọn checkpoint/siêu tham số theo val làm AUC val bị dùng để chọn mô hình và có thể lạc quan. Group-safe split và cấm test trong notebook giảm rò rỉ ID/group, nhưng provenance/hash của bundle Kaggle và chi tiết số mẫu theo từng head chưa được kiểm lại trong report này. Nếu tách từ/tiền xử lý hoặc bundle không khớp lúc huấn luyện–suy luận, có thể gây lệch phân phối.
- **Giới hạn:** Pro có mẫu số 23 nên AUC không ổn định; chưa có latency CPU thực, calibration/threshold tối ưu độc lập, chi phí hoặc bảng đầy đủ R4 trên val/test. `benchmark_latency_ms` chỉ là công cụ đo. Không suy rộng AUC Pro từ 23 mẫu ra toàn bộ val.

### R5 — LLM-as-router

- **Cơ chế / đầu vào / đầu ra:** nhận `question`, gửi prompt yêu cầu **đánh giá độ khó chứ không giải bài**, trả JSON `difficulty` nguyên từ 1 đến 5 và `reason`. Parser fail-closed với khóa trùng, JSON không chuẩn, cấu trúc mơ hồ hoặc rating không hợp lệ. Mapping heuristic cho điểm tầng là cố định, chưa calibration thực nghiệm; ở ngưỡng 0,5, difficulty 1–2 → Local, 3 → Flash, 4–5 → Pro. Lỗi client hoặc parse luôn fallback về Pro. Telemetry ghi token/cost/latency; thiếu usage/cost giữ `None`.
- **Huấn luyện / nhãn:** không huấn luyện trong `LLMRouter`. Prompt mặc định dùng 6 ví dụ few-shot có `question`, `difficulty`, `reason`, được khai báo từ train release `150506-226498-data-registry-v2`; các trường thừa (như đáp án) không render. Nhãn là difficulty 1–5, không phải nhãn `correct_<tier>` và không trực tiếp chấm đáp án toán.
- **Bằng chứng:** chưa có đánh giá R5 trực tiếp trên val, chưa có AUC/accuracy/cost/latency đại diện. AP033 chỉ inject **8** lời gọi synthetic để kiểm tra runner (1 parse error, 1 client error; cost tổng `null` do có usage unknown), không phải kết quả model. Trạng thái: **CHƯA CHẠY** cho đánh giá R5 thực.
- **Rò rỉ có thể có:** cần xác minh độc lập 6 ví dụ thật sự chỉ thuộc train và không trùng ID/group với val/test; code constructor không tự chứng minh provenance. `reason`/difficulty có thể mang bias chủ quan hoặc dấu hiệu độ khó theo nguồn. LLM thấy câu hỏi nguyên bản, nên mọi thông tin ngoài nhãn difficulty vẫn có thể ảnh hưởng rating; không có leakage test được chứng minh từ code alone.
- **Giới hạn:** heuristic `difficulty_to_proba` không phải xác suất hiệu chỉnh; thay đổi ngưỡng có thể làm mapping dễ/vừa/khó khác dự kiến. Mỗi lần route lại gọi model, không memoization. Fallback Pro an toàn về chất lượng chi phí nhưng có thể tăng cost; cost unknown không được ghi thành 0.

### R6 — Cascade / self-consistency / self-verify

- **Cơ chế / đầu vào / đầu ra:** cascade nhận `prompt` và callback sinh đáp án theo tier. Replay log có thể dùng `p_local`, `p_flash`, ngưỡng accept local/flash mặc định 0,5 và `tau_skip_local` mặc định 0. Nếu đáp án không rỗng và đạt ngưỡng thì dừng; nếu không, leo Flash rồi Pro. `correct_*` chỉ dùng **sau quyết định** để tính accuracy replay, không phải tín hiệu chấp nhận. Cost/latency cộng theo mọi call thực tế; thiếu telemetry là unknown, cost replay được ghi là modeled non-billed.
- **Self-consistency:** lấy `k` mẫu mỗi tier (mặc định `k=3`, `min_votes=2`, temperature 0,7), chuẩn hóa đáp án và dừng khi đủ đa số; lỗi/đáp án không trích xuất được không được bỏ phiếu. Nếu hết tầng, dùng đáp án Pro không lỗi cuối cùng nếu có.
- **Self-verify:** sinh đáp án rồi gửi prompt xác minh riêng cho Local/Flash; chỉ verdict `CÓ` hợp lệ và đáp án không rỗng mới cho phép dừng. Pro là tầng cuối. Cả generation và verification call đều nằm trong trace và kế toán cost/latency.
- **Huấn luyện / nhãn:** không huấn luyện trong `cascade.py`; không cần nhãn để thực thi. Nhãn `correct_local/flash/pro` chỉ cần cho replay/evaluation. Self-consistency/verify tạo tín hiệu đồng thuận/verdict từ model, không phải gold label.
- **Bằng chứng:** chưa có bảng R6 thực nghiệm riêng trong artifact được giao. AP033 có **4** kịch bản cascade synthetic, tổng **24** model-call giả lập; `review_status=not_reviewed`, nên chỉ xác nhận đường đi/telemetry của fixture. Trạng thái: **CHƯA CHẠY** cho R6 trên val/test; các số accuracy/cost/latency đại diện là `unknown`.
- **Rò rỉ có thể có:** nếu dùng nhãn val để chọn ngưỡng/cascade rồi báo lại cùng val, kết quả sẽ lạc quan; việc cascade bỏ qua tầng làm correctness quan sát có điều kiện và gây mẫu số lệch. AP12001 ghi nhận các cặp với Pro chỉ có 23 mẫu hợp lệ; không được coi đó là bằng chứng đơn điệu toàn bộ dữ liệu. Verification tự chấm có thể đồng thuận sai, không thay thế adjudication/gold.
- **Giới hạn:** nhiều call làm tăng cost/latency; majority vote không đảm bảo đúng nếu các mẫu cùng sai. Parser/answer extraction, response error và telemetry missing có thể làm kết quả null. Replay là modeled, không phải bill thực; chưa có phép đo R6 độc lập.

### R7 — Hybrid cascade

- **Cơ chế / đầu vào / đầu ra:** `run_hybrid_cascade` nhận một router, `prompt`, threshold và hai callback. Router trả một tier 0/1/2. Chỉ dự đoán Pro (2) mới đi thẳng Pro; dự đoán Local hoặc Flash đều giao cho cascade callback. Kết quả trả answer, final tier, predictive tier, branch, trace, số call, cost và latency; latency router được đo riêng rồi cộng với latency model khi telemetry đầy đủ.
- **Huấn luyện / nhãn:** R7 không tự huấn luyện và không tạo nhãn. Nó tiêu thụ điểm/quyết định từ router (R4/R5 hoặc router khác) và trace từ cascade/self-consistency/self-verify. Nhãn correctness chỉ dùng ở lớp đánh giá bên ngoài. Không có policy/threshold được chọn trong file này; caller chịu trách nhiệm cung cấp threshold.
- **Bằng chứng:** chưa có benchmark R7 thực với router/checkpoint/callback thật trong artifact task. AP033 chỉ có fixture synthetic cho các thành phần, không phải kết quả hybrid val. Trạng thái: **CHƯA CHẠY**; accuracy, cost, latency, tỷ lệ direct-Pro và cascade là `unknown`.
- **Rò rỉ có thể có:** nếu threshold hoặc router được chọn trên cùng val rồi báo lại trên val, kết quả lạc quan. Nhánh cascade có correctness/coverage phụ thuộc các tầng đã được gọi; direct-Pro và cascade không có cùng mẫu quan sát nếu nhãn tầng bị skipped. Callback có thể đã gọi model trước khi phát sinh exception; code không tự retry hay dựng telemetry.
- **Giới hạn:** R7 chỉ là adapter điều phối, không chứng minh router tốt hay cascade đúng. Dự đoán tier 0/1 không chọn trực tiếp tier đó mà luôn chạy cascade; vì vậy diễn giải phải dùng branch/trace, không chỉ cột predictive tier. Cost/latency thiếu ở bất kỳ bước nào trở thành unknown; direct-Pro có error thì answer bị vô hiệu hóa, không fallback cascade.

## Lỗi, giới hạn và tác động đã quan sát

- Chưa có artifact chứa manifest/checkpoint Kaggle và bảng gốc để tự xác minh ba AUC được coordinator cung cấp; các số đó được ghi nguyên trạng, không bổ sung số mới.
- AP033 là fixture `SYNTHETIC`, `review_status=not_reviewed`; không được dùng làm bằng chứng chất lượng mô hình, chi phí thật hoặc latency thật.
- Chưa có bảng tổng hợp R1–R7 đầy đủ; R5–R7 chưa có kết quả val độc lập. R4 có nguy cơ optimistic selection do chọn checkpoint theo chính val và mẫu Pro chỉ 23.
- Không sửa code, templates, index hoặc tracking; report này là bản nháp để coordinator chuyển nội dung phù hợp vào `docs/templates/notes/methods.md`.

## Checkpoint templates và Git

Coordinator cần cập nhật week04/notes theo ownership của coordinator: trạng thái trước là “thiếu ghi chú phương pháp R4–R7”; sau là “có bản nháp AP12002, nhưng R5–R7 và latency/cost đầy đủ còn chưa chạy”. Report bằng chứng: `docs/2026-12-27/reports/AP12002-methods-r4-r7.md`; code hashes được liệt kê ở trên; AP033 fixture hash `3f88e7ccc0929505dad66b890765f29e0056e59451f60b94735ab3ad2c3bf202`. Chưa chạy `git diff --check` theo brief (autopilot sẽ chạy sau), chưa stage/commit/push. File thay đổi bởi task này: chỉ report này.

