# Kiểm key, credit và model thay thế Gemini

- Ngày: **2026-12-05**, Asia/Ho_Chi_Minh; run `092923-998071-provider-key-credit-audit`.
- Task: `MODEL-01-PROVIDER-AUDIT`, tuần01/02; **DONE trong phạm vi kiểm API, credit có thể truy xuất và đề xuất**. Số dư USD Groq/Gemini vẫn **unknown**, không nhận đã xem Billing account.
- Yêu cầu mới cho phép kiểm trực tiếp provider và bounded generation; không mở benchmark/pilot dữ liệu hoặc thay model mặc định.
- [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md).
- Artifact: `data/processed/audits/2026-12-05/092923-998071-provider-key-credit-audit`; các tên dưới đây là tệp trong thư mục này.

## Thực chạy và credentials

Đọc WORKFLOW, docs index, templates/progress/task/week01–02, bàn giao `142527-539819-local30-review-and-multisource`; giữ mọi thay đổi có sẵn. Hai key mới ở `.env.example` dưới tên `openrouter`/`groq`, chưa được project load. Đã chuyển sang `.env` với `OPENROUTER_API_KEY`/`GROQ_API_KEY`, giữ credentials/config có trước; chuyển một entry riêng tư không theo định dạng assignment sang comment trong `.env`, không suy thành một key đã kiểm. File `.env` mode0600/được Git ignore. File mẫu chỉ còn placeholders; không ghi secret/fingerprint key vào report/artifact.

**7 HTTP GET**: catalog3, OpenRouter key2/credits2. **8 generation attempts**, 6 model IDs khác nhau: 4 completed/STOP có text, 4 thất bại. Mỗi request output cap256, request timeout35s, retry tự động0; hai follow-up tường minh sau 503/429, lưu riêng. Chỉ một prompt synthetic `1+1` tiếng Việt, không dùng dữ liệu benchmark, không đo accuracy/độ mạnh model. Timeout không chứng minh không phát sinh phí.

## Kết quả key và credit

| Provider | Xác thực/catalog | Credit/hạn mức xác minh | Generation |
|---|---|---|---|
| Gemini | GET200, 67 models; không có next page | Số dư USD, billing tier và quota còn lại unknown qua key hiện có | Flash-Lite3.5 PASS; Flash3.8: 503 high demand rồi ReadTimeout |
| OpenRouter | `/key`200; catalog432 models | `/credits`: total_credits0, total_usage0 ⇒ **balance0USD**; key limit100/remaining100 là trần, không phải credit. Sau smoke used1/limit50/remaining49 free requests/day | Nemotron Ultra free PASS; Gemma4 31B free429 hai lần |
| Groq | GET200, 11models; GPT-OSS20B/120B active | Cả hai response: request limit1000/ngày, remaining999; token limit8000/phút, remaining7644/7642 lúc trả response. **USD balance/tier unknown** | GPT-OSS20B và120B đều200/completed, text `2` |

Groq headers có phạm vi và thời điểm của từng response; không cộng 999+999 thành pool1998 được đảm bảo. RPM30/TPD200000 là bảng mặc định công khai, không phải hạn mức tài khoản đã kiểm qua console. Tất cả hạn mức có thể thay đổi.

OpenRouter `limit100` là quyền chi tối đa nếu có credit; không tạo ra100USD để dùng paid models. Catalog có `google/gemini-3.5-flash-lite` và `google/gemini-3.8-flash` nhưng **không gọi thử paid models khi balance0**. API credits trả200 cho key thường trong đợt này dù docs hiện ghi management-key required; không dựa vào giả định quyền này ở mọi account.

Nguồn chính thức: [OpenRouter limits](https://openrouter.ai/docs/api_reference/limits), [credits endpoint](https://openrouter.ai/docs/api/api-reference/credits/get-credits), [Groq headers](https://console.groq.com/docs/rate-limits), [Groq Billing/Usage](https://console.groq.com/docs/billing-faqs), [Gemini Billing](https://aistudio.google.com/docs/billing). Groq/Gemini USD cần Billing/Usage console; không lấy token đăng nhập nội bộ hoặc đoán endpoint private. Không kết luận miễn phí chỉ vì request thành công.

## Từng bounded probe

| Provider/model | Attempts | Kết quả | Input / total output tokens gồm reasoning | Latency quan sát |
|---|---:|---|---|---|
| Gemini `gemini-3.5-flash-lite` |1|200, STOP, `2`|21 /1|3.872s|
| Gemini `gemini-3.8-flash` |2|503 UNAVAILABLE; ReadTimeout|unknown|0.608s cho503; timeout chưa có usage|
| Groq `openai/gpt-oss-20b` |1|200, completed, `2`|102 /66; reasoning56 nằm trong66|0.509s|
| Groq `openai/gpt-oss-120b` |1|200, completed, `2`|102 /81; reasoning71 nằm trong81|0.769s|
| OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` |1|200, completed, `2`|44 /44; reasoning41 nằm trong44|1.379s|
| OpenRouter `google/gemma-4-31b-it:free` |2|429/provider error cả hai|unknown|0.570s/0.272s|

Một lần thử không phải latency benchmark. Các tệp `smoke-results.json`, `smoke-followup.json`, per-model JSON và `attempts.csv` giữ kết quả ban đầu, không ghi đè lỗi thành PASS. ReadTimeout không có HTTP status. OpenRouter billable cost trong usage thành công=0; account usage sau đợt vẫn0. Tổng phí thật Groq/Gemini/đợt=`null`, không cộng reasoning token lần hai.

## Model nên dùng và khả năng thay thế

**Đề xuất ưu tiên nếu Gemini không ổn định: local Qwen2.5:3B → Groq GPT-OSS20B → Groq GPT-OSS120B.** Đây là candidate cho tầng giữa/mạnh, chưa chứng minh thứ tự accuracy trên bộ toán tiếng Việt. Hai model Groq đã chạy đúng endpoint `/openai/v1/responses`; body cùng các trường model/input/instructions/store:false/max_output_tokens như client hiện hành.

| Vai trò candidate | Model/provider | Giá công khai input/output USD mỗi1M token | Nhận định |
|---|---|---|---|
| Local |`qwen2.5:3b` /Ollama|APIfee0; điện/phần cứng unknown|Giữ vai trò hiện có|
| Giữa |`openai/gpt-oss-20b` /Groq|0.17 /0.36|Production model, đã smoke PASS; ứng viên rẻ hơn120B theo bảng giá|
| Mạnh |`openai/gpt-oss-120b` /Groq|0.33 /0.71|Production model, đã smoke PASS; cần pilot để xác minh chất lượng và reasoning cap|
| Dự phòng |`nvidia/nemotron-3-ultra-550b-a55b:free` /OpenRouter|0 /0 với đúng slug free|Đã PASS; 49free requests còn lại lúc kiểm, không đủ60calls cho30IDs×2tiers trong ngày hiện tại|
| Chưa ưu tiên |`qwen/qwen3.8-27b` /Groq|0.80 /4.00|Catalog có, docs xếp preview; chưa smoke, không có bằng chứng tốt hơn pair trên|
| Giữ Gemini khi ổn định |`gemini-3.5-flash-lite` /Google|0.30 /2.50 paid Standard; có free tier|Key vẫn dùng được, không cần kết luận key hỏng|
| Gemini tầng mạnh candidate cũ |`gemini-3.8-flash` /Google|0.75 /3.75 paid Standard đến31/12/2026|Chưa inference PASS đợt này; giá tăng01/01/2027 theo docs|

Giá là giá công khai, không phải hóa đơn hay xác nhận account free/paid. [Groq models/giá/production-preview](https://console.groq.com/docs/models) · [Gemini giá](https://aistudio.google.com/docs/pricing) · [Nemotron free](https://openrouter.ai/nvidia/nemotron-3-ultra-550b-a55b:free). Không dùng auto-router/free random để tạo nhãn: model identity phải tường minh. Gemma free429 không được gọi là key invalid hoặc model trả lời sai.

**Chưa thể chạy thay thế an toàn bằng cách chỉ đổi key trong CLI.** `ResponsesClient` hiện hỗ trợ `/responses` và đã có parsing reasoning/visible tokens; nhưng kế thừa `BaseClient._count_input_tokens` chưa implement. `BaseClient.generate(..., limits=...)` yêu cầu native input count cho mọi remote provider trước generation. `compatibility.json` xác minh hook fail-closed bằng offline probe. Cần bổ sung provider profile/token-budget admission với tests/telemetry và dry-run trước pilot; không bỏ guard để chạy. Docs [Groq Responses](https://console.groq.com/docs/responses-api)/[OpenRouter Responses](https://openrouter.ai/docs/api_reference/responses/overview) hỗ trợ endpoint, không đồng nghĩa whole benchmark pipeline đã tương thích.

Đổi model vật lý cần thí nghiệm/profile/contract mới, pilot cùng ID, rà output và pricing trước khi coi là tầng giữa/mạnh. Không trộn response khác model vào flash/pro cũ để lấp thiếu hoặc tự sửa định nghĩa label0/1/2/3. Gemini alias2.5 guard/defaults giữ nguyên; đợt này gọi trực tiếp candidate IDs, không qua alias bị chặn. Review24 offline đang dở vẫn giữ nguyên.

## Kiểm chứng, file đổi và Git

- Các kiểm chứng credential loading/placeholder-only/ignore/mode, hash1827protected files, local links, secret scan và `git diff --check` ghi trong `verification.json` sau read-back cuối.
- Không sửa production Python, configs/model mặc định, datasets, responses/labels hoặc notebook. Không chạy pytest/RunAll vì không đổi logic hay notebook; không nhận lại731tests cũ là lượt test mới. Notebook không thêm vì đây là kiểm operational provider, không phân tích dataset.
- File sửa trong scope: `.env` private/ignored; `.env.example`; docs index và năm templates dashboard/progress/next-steps/week01/week02; report/day-index mới. Tệp data audit lưu ngoài Git theo ignore hiện hành. Các thay đổi có trước giữ nguyên.
- Audit task DONE trong scope trên; `MODEL-01` vẫn PARTIAL, benchmark tuần02 BLOCKED, integration mới TODO. Nhiệm vụ tiếp ở next-steps; không stage/commit/push/merge.

**Read-back cuối:** 1827/1827 protected hashes khớp; 238 local links/0broken; secret scan27files/0findings; sample placeholders-only, `.env` ignored/mode0600; diffcheckPASS; năm live views đãđọc lại/khớp. Không chạy pytest hoặc notebook mới.
