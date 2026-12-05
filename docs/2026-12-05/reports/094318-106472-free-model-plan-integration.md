# Model free: kiểm tài khoản và tích hợp cấu hình đang dùng

- Run `094318-106472-free-model-plan-integration`, ngày05/12/2026, Asia/Ho_Chi_Minh; task `MODEL-01-FREE-INTEGRATION`, tuần01/02.
- **DONE trong phạm vi thay cấu hình, client, kiểm chứng operational và kế hoạch**. Dataset pilot/labels/benchmark chưa chạy. GPT key hợp lệ nhưng provider chặn script/SDK.
- [Plan](../../templates/plans/free-model-integration.md) · [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Notebook22](../../../notebooks/22_free_provider_readiness.ipynb).
- Bằng chứng ở `data/processed/audits/2026-12-05/094318-106472-free-model-plan-integration`; các tên JSON dưới đây tương đối với thư mục này.

## Yêu cầu và quyết định đã thực hiện

Người dùng yêu cầu chọn key free để tiếp tục, kiểm GPT key đã có và thay model trong kế hoạch. Sau đó người dùng dán cấu hình GPT vào`.env.example`, đề nghị key riêng; kiểm thấy giá trị trùng key reference đang có, đã báo và tạm giữ. **Người dùng xác nhận key đó đúng, không cần thay**: kết luận trùng/đợi key mới đã superseded bằng `gpt-user-confirmation.json`; không tạo/chuyển key khác. Giữ nguyên key cũ trong`.env`, dùng đúng endpoint do người dùng cấu hình; header phụ cũng lấy duy nhất từ cấu hình người dùng vừa cung cấp. Không đọc token/runtime auth Codex/ChatGPT.

Đọc AGENTS/WORKFLOW/docs index/templates/tuần01–02/plan tổng thể và bàn giao audit trước; bảo toàn workspace dirty. Raw local6+24, review ledger, datasetV2 và prior report giữ nguyên. Không stage/commit/push/merge.

## Free/credit và khả năng dùng thực tế

| Provider | Bằng chứng xác minh đợt này | Kết luận |
|---|---|---|
| Groq |Trang Billing đăng nhập: **Free — $0 — Current Plan**; `groq-free-plan.json`; tab đã đóng, không đổi gói |Chọn làm cloud mặc định; đã xác minh Free bằng UI, không còn suy từ quota |
| OpenRouter |`openrouter-credit-after.json`: total_credits0/usage0; key cap100USD; free used4/limit50/**remaining46** lúc09:58VN |Chỉ dùng slug`:free` và trần giá0; không có100USD credit |
| GPT riêng /Xingchi |GET`/v1/models`200,`/v1/usage`200/isValidtrue; credit cuối **2032.1078353 USD theo đơn vị provider** |Key đúng/hợp lệ; số dư không chứng nhận giá0 hoặc OpenAI billing |
| GPT generation |Hai phép thử synthetic bị403; lần sau dùng đầy đủ header do người dùng dán. `provider_error.code=client_not_allowed` |Provider chỉ cho coding clients, không cho script/SDK direct; không dùng làm tier benchmark, không giả danh client để vượt hạn chế |
| Gemini |Không gọi generation mới trong đợt này; audit trước đã có Flash-Lite3.5PASS và3.8demand503/timeout |Giữ candidate opt-in, không cần chờ Gemini để triển khai Groq |

Trang Groq được kiểm read-only qua Browser MCP rồi đóng tab. GPT quota endpoint được phát hiện từ JavaScript **KeyUsage công khai của chính provider**, không dò private/admin hay lấy session token. Chỉ ghi fields quota/đơn vị/trạng thái, không lưu token. `provider-public-index.html`, `provider-public-app.js` và public KeyUsage asset là tài liệu công khai. Balance GPT giảm giữa hai thời điểm nhưng report không quy chênh lệch đó cho hai request bị403; có thể có usage đồng thời, bill của đợt=`null`.

## Model đã thay

| Vai trò | Default `configs/models.yaml` | Output cap |
|---|---|---:|
| local /label0 |Ollama `qwen2.5:3b`, giữ nguyên |1024|
| flash /label1 |Groq `openai/gpt-oss-20b` |1024|
| pro /label2 |Groq `openai/gpt-oss-120b` |2048|
| translator |Groq `openai/gpt-oss-20b` |2048|
| reference optional |`gpt-6.1-sol` /provider riêng, key đúng người dùng xác nhận |2048; đang bị policy403 |

`configs/models.openrouter-free.yaml` là lựa chọn tường minh: flash=`nvidia/nemotron-3.5-lightning:free`, pro=`nvidia/nemotron-3-ultra-550b-a55b:free`. Chọn profile mới cho thí nghiệm riêng, không auto tráo model trong cùng tier khi gặp429. Gemini candidate3.x giữ nguyên; `configs/models.gemini25-legacy.yaml` lưu nội dung profile cũ để đối soát contract, alias2.5 vẫn bị chặn.

Flash/pro nay là **tên vai trò**, không còn tên sản phẩm Gemini. Chưa chứng minh120B chính xác hơn20B trên bộ toán; cần pilot. Pipeline giữ label0/1/2/3, response lỗi/thiếu/truncated giữ unknown. Profile cloud hiện không gửi temperature (`supports_temperature:false`), fingerprint ghi`temperature:null`; không nhận là temperature0. Local giữ temperature0. Điều này đã ghi rõ trong kế hoạch.

## Thay đổi client và an toàn ngân sách

- `GroqClient` dùng fixed endpoint/key`GROQ_API_KEY`, không kế thừa env model của GPT reference. GETcatalog kiểm model/active/context; dự trữ toàn context131072 như **upper bound**, không giả native token count. Native usage thật vẫn ghi nguyên và reasoning không cộng hai lần. Một metadataGET+một generationPOST tiêu2slots; metadata không bị tính thêm khoảng đợi generationRPM.
- Public list prices0.17/0.36 và0.33/0.71USD/Mtokens dùng cho USD admission/reservation và **modeled cost**, không là hóa đơn GroqFree. API chưa có billed-cost nên`extra.billed_cost_usd=null`, `cost_basis=public_list_price_estimate_not_billed`. Giữ request/output/time/USD caps; unknown price vẫn fail-closed. Profile mặc định retry0/timeout45s, một worker/tier.
- `OpenRouterFreeClient` yêu cầu model`:free`, giáconfig0 và catalog live0, context hợp lệ; request gửi`provider.max_price` prompt/completion/request=0. Endpoint pinned, không redirect và không paid/model fallback.
- Responses reference hỗ trợ header phụ qua`OPENAI_COMPATIBLE_HEADERS_JSON` do người dùng cung cấp; không cho override Authorization/Cookie/Host/X-API-Key hoặc chèn CRLF. Giáreference chưa rõ vẫnnull, không vô tình coi là miễn phí.
- Key và cấu hình riêng tư dán trong`.env.example` đã chuyển sang`.env` ignored/mode0600. File mẫu chỉ giữ placeholder, không ghi key/header value vào YAML/notebook/report/log.

## Phép thử thực chạy

**7 generation attempts**:5native setup (4PASS39/1incomplete) và2GPT synthetic bị403. Retry tự động0; một follow-up OpenRouter tường minh, giữ lần incomplete cũ. Không có generation dataset. Launcher đầu fail import trước network, không tính thành request.

| Model/native setup | Input | Visible | Reasoning | Kết quả |
|---|---:|---:|---:|---|
| Groq20B |192|86|111|completed, pred39/correcttrue, native0.84s|
| Groq120B |192|105|94|completed, pred39/correcttrue, native1.06s|
| OpenRouterLightning, cap512 ban đầu |143|0|512|incomplete, pred/correctnull; không phải modelwrong|
| OpenRouterUltra, cap512 |143|104|103|completed, pred39/correcttrue, native4.54s|
| OpenRouterLightning, followupcap1024 đúng profile |143|77|450|completed, pred39/correcttrue, native4.04s|

Đây là một bài setup, không là latency/accuracy benchmark. File `*-native-smoke*.json` và execution logs giữ telemetry/caps. GPT `gpt-key-probe.json` và `gpt-confirmed-headers-probe.json` giữ hai thất bại permission riêng. Không rerun local probe39 đã đạt: `pilot-readiness.json` xác minh local generation fingerprint hiện hành khớp legacy, bằng chứng local cũ được tham chiếu thay vì nhận là phép thử mới.

**Dry-run train30**: cả3tier cùng IDs/seed42 và nguồn8MATH/8ViGSM/7ViMath/7VNH. Đã pin`scope-{local,flash,pro}-train30.json` và`groq-contract.json`, datasetV2sha`4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`. Namespace mới chưa tạo; fresh dry-run pending30/tier không phủ nhận rawlocal30 ở2namespace cũ. Local24 review vẫn đang dở, labels mới0; chưa chạy toàn2995câu.

## Tests, notebook và lỗi đã giữ

- Targeted ban đầu80PASS/0.90s; full lần đầu751PASS/5.95s; sau test key riêng752PASS/6.01s; người dùng xác nhận key cũ nên test được đổi sang tách key provider với runtime OpenAI; thêm header tests. **Full cuối759PASS/6.06s**, `tests-full-final.txt`; targeted headers39PASS/0.42s. Không gọi test cũ là kết quả mới.
- `Notebook22`: external clean kernel đúng`.venv`,6code/0errors/6HTMLtables/1.045s, seed42/config+dataset+contract hashes, runtime socket guardPASS; không đọc credential, không modelcall. RenderHTML bằng stdlib do môi trường thiếu`nbconvert`; giữ initial importFAIL trong`notebook-preparation-initial-failure.json`, không cài package. ScreenshotChrome1600×3200 đã xem đủ6bảng, không clipping/overlap, `visual-qa.json`.
- Launcher đầu resolve symlink`.venv/bin/python` thànhPython hệ thống,5process thiếudotenv/pytest trướcHTTP. Đã lưu5`*-launcher-initial-failure.json`, nativeoutputs ban đầu chưa tạo, recovery dùng absolutevenvpath và giữ caps; `launcher-recovery.json`.
- Kiểm duplicateGPT ban đầu tạmBLOCKED, đã superseded bằng xác nhận người dùng; không yêu cầu đổi key lại.

## Tài liệu, checkpoint và bàn giao

Đã cập nhật cấu hình/client/tests, README vận hành, project plan, planfree, progress/tasks/dashboard, tuần01–02, dayindex và docs index. `MODEL-01-FREE-INTEGRATION` DONE technicalscope; MODEL-01 có local evidence cũ+2cloudsetup mới, chưa pilot. Tuần01/02 vẫnPARTIAL vì data followup/review/response/labels chưa xong. Nhiệm vụ tiếp nằm ở next-steps, không duy trì backlog riêng tại report.

Nguồn chính thức đã đối chiếu05/12/2026: [Groq model catalog/prices](https://console.groq.com/docs/models), [rate limits/headers](https://console.groq.com/docs/rate-limits), [Billing FAQs](https://console.groq.com/docs/billing-faqs), [Responses API](https://console.groq.com/docs/responses-api), [OpenRouter provider price ceilings](https://openrouter.ai/docs/guides/routing/provider-selection), [OpenRouter limits](https://openrouter.ai/docs/api_reference/limits). Freeplan/credit cụ thể theo artifact account được kiểm, không suy từ mô tả chung.

Read-back/hash/link/secret/diff checks cuối lưu`verification.json`. Git chỉ local, giữ thay đổi có sẵn; không stage/commit/push/merge.

**Kiểm cuối PASS:** 1846/1851 protected files giữ hash; 5 source/config/test file thay đổi đúng allowlist,0unexpected. Dataset/rawresponses/notebookcũ giữhash. 314 local links/0broken; secret scan72files/0findings; sampleplaceholders-only/envignored0600; whitespace/diffcheckPASS. Liveviews vànotebookhash đọc lại khớp. Gitgiữnguyên các thay đổi có sẵn,khôngstage/commit/push/merge.
