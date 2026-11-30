# Báo cáo: tiếp nối và hoàn thiện bộ agent/subagent

- Ngày địa phương: **29/11/2026**, Asia/Ho_Chi_Minh; UTC ghi bàn giao: `2026-11-29T13:47:57.282304+00:00`.
- Run-id: `204336-147846-agent-team-handoff`, tạo bằng `src.reporting.new_report_run`; report mới, không ghi đè lịch sử.
- Mục tiêu: hoàn tất đợt cấu hình bị dừng ở phiên trước. **PASS** cho cấu hình/validator và kiểm runtime giới hạn; chưa thực hiện workload dữ liệu/model của cả tám role.
- Kế hoạch: [specialized-agents.md](../../templates/history/specialized-agents.md); quy chuẩn [WORKFLOW](../../WORKFLOW.md), hướng dẫn [AGENT_TEAM](../../AGENT_TEAM.md).
- Code/config chưa commit trên nhánh `docs/data-pipeline-plan`. Bảo toàn toàn bộ thay đổi local có sẵn; không stage/commit/push/merge.

## Đã làm và artifact

Phiên trước đã để lại registry, tám role TOML, validator/test và tài liệu ở trạng thái dở. Phiên này đọc lại plan/handoff, giữ nguyên thiết kế coordinator + 8 chuyên môn, hoàn thiện kiểm chứng và bàn giao.

1. Hoàn tất `.codex/config.toml` và tám role đã có: `source_curator`, `data_engineer`, `math_reviewer`, `notebook_analyst`, `model_engineer`, `qa_reviewer`, `research_reader`, `report_writer`. Giữ model/effort/provider/quyền kế thừa parent; tối đa ba subagent ngoài coordinator và không tự spawn thêm tầng con.
2. Sửa `scripts/check_agents.py`: đối chiếu từng registration với đúng filename; depth phải đúng kiểu integer; che credential-like literal ở metadata/output và không echo control sai kiểu; xử lý NUL path, file/directory symlink và symlink vòng bằng findings thay vì traceback. Không đọc target cấu hình symlink.
3. Bổ sung 21 trường hợp test so với bản dở: registration tráo role, depth boolean/string/float, redaction ở registry/filename/name/control cho output text/JSON, path NUL, symlink ra ngoài và symlink vòng. Validator vẫn chỉ xác nhận kiểm tĩnh, luôn giữ `runtime_verified=false`.
4. Native `qa_reviewer` chạy review chỉ đọc, trả findings rồi read-back sau sửa. Coordinator giữ ownership sửa code/test và chạy suite. Reviewer không sửa repo, không chạy project API hoặc full suite.
5. Bổ sung điểm vào AGENTS/README, giới hạn delegation, mẫu task có phạm vi network/API, cập nhật plan/index/progress/next steps. Quyền read-only của reviewer là chỉ dẫn hành vi; không tuyên bố có sandbox độc lập.

Artifact [evidence.json](../../../data/processed/audits/2026-11-29/204336-147846-agent-team-handoff/evidence.json) lưu hash file cấu hình/code/test, kết quả kiểm tĩnh, CLI/runtime, suite, review và hash dataset. Đây là artifact local bị Git ignore.

## Số liệu và các mức kiểm chứng

| Mốc | Kết quả đã đo | Giới hạn |
|---|---|---|
| Cấu hình team | 8 custom role; concurrency cấu hình 3; depth V1 là 1 | Không kiểm tải đồng thời hoặc mọi backend enforcement |
| Kiểm tĩnh | `python -m scripts.check_agents --json`: PASS, 0 findings | Không tự chứng nhận runtime |
| Test agent | 37 test pass trong suite | Kiểm cấu trúc/policy và lỗi validator |
| Toàn bộ test | **147 passed in 0.77s** | Không chứng nhận chất lượng dataset/model |
| Review cuối | 6 reproducer offline đều chặn đúng; PASS theo phạm vi read-back | Không thay suite hoặc stress test |
| Dataset | 2.096 câu, input hash trước/sau giống nhau | Không sửa/loại/quarantine dòng; không tạo nhãn |

Dataset SHA-256 trước/sau: `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.
Validator SHA-256 được reviewer chốt: `53ee6339a7c20ad7761fce3858fd7a5795afec65d1e746e939e6850755f5d1b8`.
Hash riêng từng role/test nằm trong artifact; tám role không bị đổi instructions trong phiên tiếp nối.

## CLI và runtime thực tế

- Phiên bản cài trên máy: `codex-cli 0.171.0`.
- `codex app-server --print-startup-config`: exit 0. Đầu ra được capture và chỉ đọc summary cần thiết; không dump config/provider/key.
- App-server JSON-RPC `initialize` rồi `config/read` với cwd của project và `includeLayers=true`: thành công; project layer tồn tại, không có disabled reason, đủ tám registration trong cả layer và effective config; concurrency 3, max_depth 1. Probe hữu hạn, terminate process khi xong, không tạo inference turn hoặc scheduler/daemon.
- Runtime hiện tại cung cấp đủ tám custom role. Đã spawn native `qa_reviewer`, task `/root/review_agent_team`, thu review/read-back hoàn tất. Đây là một role đã chạy thật; chưa chạy công việc chuyên môn của bảy role còn lại. Lời gọi model của runtime Codex nằm trong nhiệm vụ điều phối, tách khỏi API model của project.
- `--strict-config` trả exit 1, `configLoad` tại dòng 5 của file ngoài project. Không sửa hoặc in global config/trust; không coi kiểm strict là PASS. Startup mặc định và `config/read` được ghi riêng, đã thành công.

## Kiểm chứng và review

Lệnh kiểm cuối: `.venv/bin/python -m pytest -q -p no:cacheprovider`, `.venv/bin/python -m scripts.check_agents --json`, `git diff --check`. Toàn suite chạy lại sau thay đổi logic; không chạy lại suite khi chỉ cập nhật prose.

Reviewer ban đầu phát hiện registration có thể trỏ nhầm role, depth boolean được coi bằng 1, credential giả ở tên registry có thể lọt output; read-back tiếp theo phát hiện symlink vòng gây traceback. Parent sửa và thêm hồi quy. Reviewer cuối tự chạy sáu reproducer trên bản sao tạm: swap, boolean depth, redaction registry và ba loại cycle directory/config/role đều bị chặn. Hash reviewer khớp validator cuối.

Kiểm link local, pattern credential ở phạm vi file team/thay đổi và hash dữ liệu read-only được ghi trong artifact khi chốt. Pattern scan không đại diện cho mọi kiểu secret. Notebook/audit dataset không chạy lại vì đợt này chỉ thay cấu hình/validator/tài liệu, không đổi logic hoặc dữ liệu notebook.

## Lỗi, giới hạn và tác động

Không còn finding chặn đã biết trong review bộ agent này. Strict global config nêu trên còn WARN, không cản startup mặc định hiện được kiểm. Chưa kiểm từng role với workload thực, quota/cost của runtime hay stress concurrency; chi phí chưa đo là **unknown**, không ghi bằng 0. Bộ agent là các job hữu hạn trong runtime, chưa cài tiến trình chạy 24/7.

Chất lượng dữ liệu vẫn theo audit trước: 11 nhóm trùng, 5 nhóm xuyên split và 1 nhóm gold mâu thuẫn. Các con số này được trích từ bàn giao trước, **không đo lại trong phiên này**; chưa được dùng để chốt benchmark hoặc nhãn routing.

## File, bước tiếp theo và Git

File hoàn thiện chính: `scripts/check_agents.py`, `tests/test_agent_config.py`, `AGENTS.md`, `README.md`, `docs/AGENT_TEAM.md`, `docs/templates/agent-task.md`; cập nhật `docs/README.md`, daily README/progress, `plans/specialized-agents.md`, `plans/next-steps.md` và report mới. Giữ tám role/registry, dependency `tomli` và `agent-result.md` từ bản dở; tất cả vẫn local.

Bước project kế tiếp: snapshot nguồn có revision/license/provenance, sau đó quyết định correction và grouped split. Khi được giao dùng subagent, cấp hợp đồng cụ thể cho `source_curator`, rồi reviewer độc lập đối chiếu manifest/hash/license; không tự khởi chạy đợt dữ liệu trong yêu cầu hoàn thiện team này.

Git: nhánh `docs/data-pipeline-plan`, nhiều thay đổi tracked/untracked đã có từ phiên trước và phần hoàn thiện hiện tại. Không reset/revert/clean, stage/commit/push/merge. Không gọi API catalog/inference/benchmark của project trong đợt này.

## Nguồn đối chiếu cấu hình

Manual chính thức được lấy mới bằng helper của skill `openai-docs`; phần [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) xác nhận standalone role TOML, kế thừa settings và giới hạn concurrency. Kết quả `max_depth`/registry legacy ghi theo CLI 0.171.0 thực đo, không giả định mọi backend dùng giống nhau. [App-server](https://learn.chatgpt.com/docs/app-server) là tài liệu cho RPC kiểm cấu hình.
