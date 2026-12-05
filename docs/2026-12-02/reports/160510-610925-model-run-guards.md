# MODEL-01-GUARDS và local smoke — bàn giao local

- Ngày 2026-12-02, `Asia/Ho_Chi_Minh`; run `160510-610925-model-run-guards`, ID đã sinh bằng `src.reporting.new_report_run("model-run-guards")` lúc bắt đầu đợt.
- Theo xác nhận người dùng: tiếp tục guard/telemetry, smoke, rồi pilot/labels theo điều kiện của từng bước. Không delegate.
- **MODEL-01-GUARDS DONE phạm vi local kỹ thuật. MODEL-01 PARTIAL: local smoke1/3 PASS. Gemini paid smoke/pilot BLOCKED chờ model ID thật và USD cap.**
- Tracking: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [hợp đồng model/pilot](../../templates/plans/model-pilot.md).

## Đã thực hiện

Đọc AGENTS/WORKFLOW/docs index, templates/tuần1–2/kế hoạch model-pilot và handoff mới nhất. Kiểm Git trước ghi; giữ các thay đổi có sẵn trên `data/math-gold-batch02`. Không rebuild/review lại data. V2 và danh sách30trainIDs dùng từ đợt trước.

Triển khai `src/run_limits.py` và tích hợp client/runner/setup:

- Admission limits cho request (generation và native token-count, gồm retry), tổng output-token reservations và USD reservations; fail closed khi giá/đếm token chưa đủ.
- Deadline kiểm trước attempt/backoff/rate wait, giảm timeout theo thời gian còn lại; giữ reservation khi lỗi/usage không biết. Deadline không hủy chắc chắn request đã tới provider, không bảo đảm hóa đơn.
- Latency toàn logical generation gồm rate-limit/token-count/prior attempts/backoff; tách attempt cuối. Khi retry có attempt lỗi, tổng cost giữnull dù attempt cuối có usage.
- Gemini SDK đặt1 attempt, tắt redirect; project retry được đếm trong guard. Đọc SDK đang cài và kiểm cấu hình bằng mock, không suy paid inference đã đạt.
- Fingerprint model/prompt/output/thinking config cùng dataset/version/question hash trước resume; đổi cấu hình không tự reuse log. Bounded runner dispatch tuần tự `workers=1`, run receipt riêng mỗi invocation; không ghi error rows giả cho mẫu chưa dispatch.
- Setup xuất JSON không ghi đè. Hai alias Gemini đã đổi đích bị chặn trước network. Không đổi `configs/models.yaml`, không dùng reference/translator để thay tầng.

## Lifecycle mới đã xác minh từ nguồn sơ cấp

[Google deprecations](https://aistudio.google.com/docs/deprecations) và [release notes01/12/2026](https://aistudio.google.com/docs/changelog#12-01-2026) xác nhận từ **01/12/2026**:

| Alias trong config | Model thực được tự route đến |
|---|---|
| `gemini-2.5-pro` | `gemini-3.8-flash` |
| `gemini-2.5-flash` | `gemini-3.5-flash-lite` |

Giá theo model thay thế. Gọi tên cũ sẽ đổi cặp model/điều kiện thí nghiệm, nên không tự chạy hoặc tự chọn model thay người dùng. Đã hỏi người dùng model ID cho hai tầng và ngân sách USD để tiếp tục; không hỏi lại việc local đã được xác nhận. [Lifecycle evidence](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/model-lifecycle-check.json).

## Kết quả thực chạy và kiểm chứng

| Phép kiểm | Kết quả |
|---|---|
| Targeted tests ban đầu |47PASS/1,10s |
| Full suite trước smoke |410PASS/3,79s |
| Full suite cuối |**410PASS/3,36s**,31 test mới; tăng assertion cho chi phí unknown sau retry lỗi |
| Local setup smoke |**PASS**, đáp án39, `qwen2.5:3b` |
| Local usage |128 input /77 output /0 thinking tokens;1 generation attempt,retry0 |
| Local latency |**11,70s**, end-to-end logical generation |
| Local API fee |0USD; chưa đo điện/phần cứng, không báo local vận hành miễn phí |
| Guard cho local smoke |maxrequests1,output256,deadline75s,requesttimeout60s,maxretries0,maxcost0USD |
| Notebook13 |Clean process/in-process IPython RunAll4code cells,0errors,0,927s;1embeddedPNG,visualQA PASS |
| Gemini paid generation |0 |
| Dataset pilot responses / labels mới |0 /0;local probe không phải pilot |

[Tests cuối](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/tests-full-final.json) · [Smoke JSON gốc](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/smoke-local.json) · [Smoke accounting](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/smoke-local-accounting.json) · [SDK audit](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/sdk-retry-audit.json).

Full suite được lặp có lý do: bổ sung bảo toàn chi phí unknown sau retry lỗi; không chạy lại chỉ vì prose. Smoke1attempt chạy trước bổ sung metadata cost sau retry cuối cùng; nhánh single-attempt không thay số đo, không gọi lại để tạo kết quả mới. Giá/SDK/model migration paid vẫn chưa được xác minh bằng inference thật.

[Notebook13](../../../notebooks/13_model_preflight_and_smoke.ipynb) là giao diện offline: kiểm hash source/input, dùng chung `select_pilot` và `RunLimits`, xác nhận30ID/seed42/nguồn8/8/7/7 và hiển thị smoke. Mẫu hiển thị mặc địnhnot_reviewed. RunAll không gọi model, chỉ đọc smoke đã lưu. Cách thực thi là IPython trong process sạch, không giả là một lượt external Jupyter kernel. [Execution](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/notebook13-execution.json) · [VisualQA](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/notebook13-visual-qa.json).

## Dữ liệu và giới hạn

V2 `150506-226498-data-registry-v2`:2.995rows,train/val/test2008/493/494. Dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`;manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. Không có sửa/loại/quarantine/gold/group/split mới. Những case chưa có evidence vẫn giữ ngoài/riêng như trước; không suy test/guard pass thành chất lượng toán toànnguồn.

Guard dùng reservation theo giá cung cấp và native input-token count; chưa có paid smoke/migration nên không chứng nhận tương thích client với model mới hoặc hóa đơn. Giới hạn theo process invocation, chưa là ngân sách dùng chung nhiều process/restart. In-flight có thể kết thúc sau admission deadline. Reference provider thiếu native counting cho bounded paid inference nên bị từ chối, không tham gia thí nghiệm ba tầng. Không chạy toàn dataset hoặc tạo nhãn khi chưa đủ response hợp lệ.

## File và templates

Code: `src/run_limits.py` (mới), `src/llm_client.py`, `scripts/run_models.py`, `scripts/check_setup.py`; tests: `tests/test_run_limits.py` (mới,31 cases). Notebook: `notebooks/13_model_preflight_and_smoke.ipynb` (mới,output đã kiểm). Documentation: root README,docs index,templates README/progress/next-steps/data-completion/model-pilot,weeks1–2 và day index/report này. Artifact local ở thư mục run.

Đã cập nhật templates sau kết quả47tests,410tests,lifecycle,localsmoke vàNotebook; snapshot tracking trung gian giữ trong audit trước hợp nhất. Bảng hiện hành phân biệt guardsDONE với modelsmokePARTIAL và paid/pilotBLOCKED; không ghi full tuần1/tuần2 xong. [Tracking snapshot](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/tracking-before-final.json).

Kiểm bàn giao cuối: [handoff-checks.json](../../../data/processed/audits/2026-12-02/160510-610925-model-run-guards/handoff-checks.json) ghi read-only hashes,local links,source/notebook read-back và `git diff --check`. Chỉ kết luận theo kết quả thực của artifact này. Không stage/commit/push/merge; giữ workspace dirty có sẵn.

Kết quả bàn giao thực chạy: **PASS**, 26/26 protected data/registry/notebooks giữhash;baseline62 chỉ3source đổi đúngphạmvi;224local links/0broken;`git diff --check`exit0. Source snapshot cuối khớp,Notebook13/code/tests/visual evidence hiện diện.
