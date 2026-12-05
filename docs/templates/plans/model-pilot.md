# MODEL-01 / PILOT-01 — trạng thái và hợp đồng chạy

<!-- FREE-PROFILE-POINTER -->
**V2 hiện hành:** pilot30valid/tier DONE;defaultcaps3072/6144/1RPM đã áp dụng. Xem [Notebook25](../../../notebooks/25_groq_v2_qualification.ipynb) và checkpoint mới trong [progress](../progress.md); các mốc V1/calibration bên dưới là lịch sử.

**Pilot hiện hành05/12:** V1 thu30/tier,Flash7/Pro3incomplete; reviewed audit23assigned/7unknown. Calibrationcaps3072/6144 có6/6complete,4correct2wrong, chưaqualification30V2. [PlanGroq](groq-pilot.md) · [Notebook24](../../../notebooks/24_groq_pilot_and_output_budget.ipynb). Remaining27/tier packetđãpin,executionTODO;khôngrerun3V2đãxong hoặcgộpV1/V2.

**Cấu hình hiện hành05/12/2026:** xem [free-model-integration](free-model-integration.md). Default đã đổi GroqFree20B/120B; phần Gemini/caps bên dưới là preparation lịch sử, không chạy lại nguyên lệnh với default mới. Dùng contract/namespace/caps mới, không trộn logs.

> **Mốc lịch sử 02/12/2026:** MODEL-01-MIGRATE preparation DONE; candidate profile và lỗi counting đã sửa/kiểm. Modelsmoke vẫn1/3. Xem [migration plan](gemini-migration.md), [Notebook15](../../../notebooks/15_gemini_migration_readiness.ipynb) và [report mới](../../2026-12-02/reports/194328-259319-gemini-migration-preparation.md). Chỉ còn chốt profile+USDcap trước live.

## Hồ sơ guard/smoke trước migration


- Task **MODEL-01-GUARDS DONE phạm vi local**; **MODEL-01 PARTIAL (local smoke 1/3)**; Gemini/pilot đang BLOCKED chờ model + ngân sách.
- Đợt `160510-610925-model-run-guards`, ngày 2026-12-02, tiếp tục theo xác nhận của người dùng.
- [Progress](../progress.md) · [Next steps](../next-steps.md) · [Report](../../2026-12-02/reports/160510-610925-model-run-guards.md) · [Notebook13](../../../notebooks/13_model_preflight_and_smoke.ipynb).

## Đã thực hiện

| Hạng mục | Kết quả đã đo/kiểm |
|---|---|
| Guard/client/runner | Request/retry/output-token/USD reservation; admission deadline; latency end-to-end; run receipt |
| Resume identity | Dataset/version/hash/câu hỏi và fingerprint model/prompt/output/thinking config; không tự reuse khi đổi cấu hình |
| Tests | Full suite 410 PASS/3,36s; 31 test mới; network model được mock trong tests |
| Local smoke | `qwen2.5:3b` trả lời39 đúng;128 input/77 output tokens;11,70s;1 generation attempt;retry0 |
| Local API fee | 0USD; không bao gồm điện/phần cứng, chưa đo chi phí vận hành local |
| Notebook13 | Clean Python process/in-process IPython:4 code cells,0 lỗi,0,927s; hình đã kiểm không clipping/overlap |
| Gemini generation / dataset pilot / labels | 0 / 0 / 0; chưa có benchmark hoặc accuracy từ pilot |

## Lifecycle đã xác minh — cần quyết định model trước paid smoke

Từ **01/12/2026**, theo [Google release notes](https://aistudio.google.com/docs/changelog#12-01-2026) và [deprecations](https://aistudio.google.com/docs/deprecations):

- `gemini-2.5-pro` tự route sang `gemini-3.8-flash`, tính giá model thay thế.
- `gemini-2.5-flash` tự route sang `gemini-3.5-flash-lite`, tính giá model thay thế.

Code chặn hai alias này trước network; không tự đổi model hoặc định nghĩa tầng. Cần người dùng chọn **model ID thật cho Flash và Pro**, cùng **ngân sách USD tối đa cho smoke/pilot**. Sau đó kiểm API/giá/quota và tham số cho chính model được chọn. Không suy khả năng tương thích của model mới từ tests mock hoặc catalog cũ.

## Input và 30 ID đã pin

| Hạng mục | Giá trị |
|---|---|
| Dataset | `data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl` |
| Dataset SHA-256 | `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128` |
| Manifest SHA-256 | `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359` |
| Release | 2.995 dòng; train/val/test = 2.008/493/494 |
| Pilot selection | 30 train IDs,seed42;MATH8/ViGSM8K8/ViMathQA7/VNHSGE7;Notebook13 tái kiểm cùngID/thứ tự |
| Human review | Người dùng xác nhận; không tự gán coverage hoặc sửa metadata từng dòng |

[Pilot selection](../../../data/processed/audits/2026-12-02/154927-811294-related-work-review/pilot-selection.json) giữ nguyên. Không dùng test để chỉnh prompt hoặc lựa chọn model.

## CLI guard và giới hạn thực tế

Live `check_setup` và `run_models` yêu cầu đủ:

- `--max-requests`: tổng admission cho generation/token-count HTTP attempts, gồm retry; SDK retry đặt1 attempt.
- `--deadline-seconds`: dừng nhận attempt mới và giảm request timeout theo thời gian còn lại. Request đã tới provider có thể kết thúc muộn hơn; không cam kết hủy hoặc hoàn phí.
- `--max-total-output-tokens`: tổng output caps được dành cho mọi generation attempt, kể cả attempt lỗi; `--max-output-tokens` là cap mỗi generation.
- `--max-cost-usd`: reservation USD. Giá phải được cung cấp rõ bằng `--price-in`, `--price-out`, `--price-source` cho paid model; client dùng native input-token count để reserve. Không tự suy giá đã xác minh từ config cũ.
- `--max-retries` mặc định0; `--request-timeout-seconds` là timeout vận chuyển mỗi request. Thời gian retry/rate-limit/token counting được tính trong `latency_s`; `extra.attempt_latency_s` tách attempt cuối.

Reservations không được hoàn lại khi usage/lỗi chưa rõ. Chi phí cả logical call có attempt lỗi trước giữ `null`, tách chi phí attempt thành công trong metadata; không cộng chi phí không biết như0. Guard là mỗi process invocation, không phải ledger dùng chung nhiều process/restart hoặc cam kết hóa đơn provider. Nếu provider vượt reservation thì dừng attempt tiếp theo và giữ dấu vết.

Runner hiện nhận `--workers 1` để dispatch tuần tự. Mỗi lần chạy live có `*.run.json` riêng, chứa status/limits/pending IDs và identity; thay model/prompt/cap cần namespace response riêng hoặc xử lý resume một cách tường minh. Reference provider chưa có native counting cho USD-bounded inference nên guard từ chối; reference không thuộc ba tầng routing.

## Lệnh local smoke đã thực chạy một lần

```bash
.venv/bin/python -m scripts.check_setup --tiers local \
  --max-requests 1 --deadline-seconds 75 \
  --max-total-output-tokens 256 --max-cost-usd 0 \
  --max-retries 0 --max-output-tokens 256 \
  --request-timeout-seconds 60 \
  --json-output data/processed/audits/2026-12-02/160510-610925-model-run-guards/smoke-local.json
```

JSON output không được ghi đè. Không chạy lại smoke đã hoàn tất chỉ để đổi prose. Probe được chạy trước bổ sung metadata cost sau retry cuối cùng; probe có1 attempt nên số đo không đổi. Notebook Run All chỉ đọc kết quả này, không gọi lại model.

## Phần tiếp theo

1. Chốt model thật của hai tầng Gemini và ngân sách USD. Kiểm migration/API/giá/quota theo lựa chọn đó, cập nhật config có trace.
2. Bounded smoke từng tầng Gemini với giá đúng cho model đó; chỉ ghi MODEL-01 DONE khi3/3 tier đạt.
3. Pilot30ID×3tầng sau smoke, với tổng limits được phân bổ rõ qua các invocation. Giữ lỗi/thiếu làunknown; rà trích đáp án và bộ chấm.
4. Tạo nhãn chỉ với response hợp lệ đủ phạm vi; rồi metrics/EDA/baseline. Không biến probe local1câu thành pilot hoặc benchmark.

## MODEL-01-MIGRATE — đang chuẩn bị (194328-259319-gemini-migration-preparation)

Người dùng yêu cầu kiểm tiến độ và tìm cách giải quyết Gemini cũ không còn hỗ trợ. Đã đọc workflow/templates/tuần1–2 và bàn giao cuối; giữ workspace dirty. Catalog read-only bằng API key hiện hành exit0, có `gemini-3.5-flash-lite` và `gemini-3.8-flash`; không inference, không kết luận quota/khả năng generation. Nguồn Google xác nhận alias2.5 tự route từ01/12/2026.

Phạm vi tiếp: profile migration opt-in riêng (không sửa default), cấu hình thinking/giá có nguồn và thời hạn, hỗ trợ chọn profile nhất quán CLI/notebook, tests/mock và kiểm metadata/counting không generation nếu API cho phép. Paid smoke/pilot chờ trầnUSD; không tự thay định nghĩa nhãn. Artifact: `data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/session.json`.


### Migration API đã xác minh từ Google
Nguồn mới yêu cầu bỏ sampling `temperature` và thay `thinking_budget` bằng `thinking_level`;3.8 không hỗ trợ minimal. Đã thêm profile candidate Flash-Lite3.5/minimal vàFlash3.8/medium, cùng chọn profile opt-in bằngNLP_MODELS_CONFIG;default2.5 vẫn bịchặn. Đang test serialization bằng SDK thật/mocknetwork, chưa generation. Profile dùngpublic Standard price0.30/2.50 và0.75/3.75USD/Mtokens;3.8 tănggiá01/01/2027,không phảiaccount-effectiveprice.


### MODEL-01-MIGRATE test checkpoint — 59 PASS / 2 FAIL
Lượt targeted đầu có2testpayload lỗi do mock SDK trên class dùnglambda thiếu self;không network/generation. Đã đọc lạiclient vàthửserializationThinkingConfig trongSDKthật:minimal/medium đều được hỗ trợ. Đang sửatestmock,không sửa kếtquả thực thànhPASS. Evidence:`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/tests-targeted.json`.


### MODEL-01-MIGRATE checkpoint — targeted61PASS, metadata/counting
SDKserializationtest đã sửa mock và61/61targetedPASS/0,89s. Read-only metadata2 +nativecountTokens2,khônggeneration. Kết quả từngmodel lưu trong`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/gemini-preflight.json`;chỉ metadata/counting,không chứng minh inference/quota. Đang hoàn thiệnNotebook15/contract/lệnh smoke-pilot vàfullsuite;defaultconfig/dataset không đổi.


### MODEL-01-MIGRATE phát hiện lỗi counting — đã sửa code, đang kiểm
Metadata2/2PASS. Hai lầnSDKcountTokens đều FAIL trướcHTTP vì`CountTokensConfig.system_instruction` chỉ hỗ trợVertex/Enterprise;artifact cũ cófieldtoken_count_requests=2là2lần gọiSDK,thực tế0HTTPcount. Đã kiểmsourceSDK2.33.0vàGoogleAPIproto;clientchuyểnREST`generateContentRequest`bao gồmexactsystem+prompt,keyheader,timeout vàkhôngredirect. Thêmregressiontest;chưa generation.


### MODEL-01-MIGRATE — full suite và REST count PASS

Full suite **487 PASS / 3,80s**. REST count của `gemini-3.5-flash-lite` và `gemini-3.8-flash` đều PASS,105 input tokens/model; không generation. Bằng chứng ở `data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/tests-full.json` và `count-rest-preflight.json`. Live vẫn chờ chốt profile và USD cap.

### MODEL-01-MIGRATE checkpoint contract/dry-run vàNotebook
Contract candidate đãpin vàdry-run3tầng cùng30trainIDsPASS;response rootchưa tạo,inference0. LượtNotebook15đầuFAIL vìnestedrunner thiếuprojectROOT trongsys.path;không ghioutputPASS. Đã lưufailure,đang sửa đườngimport trongnotebookvàrunchạy sạch. Full487PASS không đổi. Evidence:`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/notebook15-first-execution-failure.json`.


### MODEL-01-MIGRATE Notebook15 PASS
Clean Python process/in-processIPython RunAll5code/0errors/0,487s;5HTMLtables,network bịblock trongexecution,inference0. Contract/dry-run3tầng cùng30IDsPASS;response root chưa tạo. Bước còn lại trong scope preparation: đồngbộdashboard/plan/report/link/hash/diff/read-back. Live vẫnchờprofile+USDcap. Evidence:`data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/notebook15-execution.json`.
