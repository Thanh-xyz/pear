# MODEL-01-FREE-INTEGRATION — cấu hình đang dùng

Run `094318-106472-free-model-plan-integration`, 2026-12-05, tuần01/02. Người dùng yêu cầu dùng key/model free để tiếp tục và cho phép kiểm GPT riêng; sau đối chiếu đã xác nhận key GPT hiện có là đúng, không cần key khác.

## Model/profile đã chọn

| Vai trò | Profile mặc định `configs/models.yaml` | Trạng thái |
|---|---|---|
| local /label0 |Ollama `qwen2.5:3b`|Không đổi generation fingerprint; giữ raw6/raw24 riêng|
| flash /label1 |Groq `openai/gpt-oss-20b`|Native bounded setup PASS39|
| pro /label2 |Groq `openai/gpt-oss-120b`|Native bounded setup PASS39|
| translator |Groq `openai/gpt-oss-20b`|Cùng adapter; tiện ích, không là tier thứ tư|
| reference |GPT `gpt-6.1-sol` qua endpoint/key riêng người dùng đã cung cấp|Optional/include_in_router:false; xem probe trong report|

`flash/pro` giữ là tên vai trò của pipeline/nhãn, không còn chỉ tên sản phẩm Gemini. Chưa chứng minh120B chính xác hơn20B trên dataset. Nhãn3 chỉ khi đủ response ba tầng đều sai; lỗi/thiếu/truncated giữ unknown.

**Groq tài khoản Free/$0/Current Plan đã xác minh qua Billing đang đăng nhập**, evidence `data/processed/audits/2026-12-05/094318-106472-free-model-plan-integration/groq-free-plan.json`; không còn suy Free chỉ từ header. Quota quan sát1.000RPD/8.000TPM, hữu hạn; không cam kết luôn có capacity hoặc không bao giờ phải đợi. Không nâng gói/nạp tiền. Giá0.17/0.36 và0.33/0.71 trong config là public USD/Mtoken để dự trữ ngân sách và tính modeled cost, không phải hóa đơn Free. API chưa trả billed cost nên `extra.billed_cost_usd=null`; phân biệt khi phân tích USD.

**Dự phòng opt-in** `NLP_MODELS_CONFIG=configs/models.openrouter-free.yaml`: giữa `nvidia/nemotron-3.5-lightning:free`, mạnh `nvidia/nemotron-3-ultra-550b-a55b:free`. Cả hai native setup PASS39; Lightning cap512 ban đầu hết token chưa có final, follow-up cap1024 đúng profile PASS. Catalog phải xác minh giá0 mỗi request; provider max_price prompt/completion/request=0; không chuyển sang paid slug/auto model. Quota free dùng chung50RPD với tài khoản hiện có, kiểm `/key` trước lượt mới.

Giữ `configs/models.gemini3-candidate.yaml` để chọn lại Gemini khi cần; `configs/models.gemini25-legacy.yaml` lưu cấu hình cũ để đối soát contract, alias2.5 vẫn bị chặn. Không thay giữa chừng model để fill một tier trong cùng benchmark. Local temperature0; cloud profile không gửi temperature, fingerprint ghi null, không nhận là temperature0.

## Bounded admission và kiểm chứng

Groq không giả native countTokens: GETcatalog xác minh đúng model/active/context, dự trữ toàn bộ context131072 như **upper bound** input. Đây là bound bảo thủ, không ghi đè usage thật. Một GET +một POST tiêu2request slots; giữ USD/request/time/output caps và giá chưa rõ vẫn fail-closed. OpenRouterfree cũng kiểm catalog/zero-price và input context trước POST; mô hình và endpoint pinned, không theo redirect. Không đọc token nội bộ Codex/ChatGPT. Header phụ GPT chỉ nạp từ cấu hình do người dùng dán vào `.env.example`, đã chuyển private sang `.env`; không ghi giá trị vào notebook/report.

Native setup tổng4model cloud của2profile đã PASS; reuse bằng chứng local đã có với fingerprintkhớp, không nhận đã chạy lại local. Fullsuite và Notebook22 xem report. Dry-run train30 giống nhau cả3tier, seed42/nguồn8-8-7-7; datasetV2sha4fc89fd8af68..., chưa tạo response root mới/benchmark/labels.

## Lệnh vận hành tiếp (chưa thực thi dataset pilot)

Dùng `.venv/bin/python`, không resolve symlink sang Python hệ thống. Ví dụ microbatch **1 câu train** qua Groq flash với public-list reserve bảo thủ:

```bash
.venv/bin/python -m scripts.run_models --tier flash \
  --data data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl \
  --split train --limit 1 --responses-dir data/responses/free-groq-v1 \
  --workers 1 --max-requests 2 --deadline-seconds 60 \
  --max-total-output-tokens 1024 --max-output-tokens 1024 \
  --max-cost-usd 0.03 --max-retries 0 --request-timeout-seconds 45 \
  --price-in 0.17 --price-out 0.36 \
  --price-source 'Groq public list 2026-12-05; account Free verified separately'
```

Lệnh minh họa đã pin theo profile/caps, không phải bằng chứng đã chạy pilot. Để phủ30IDs dùng `scope-<tier>-train30.json` trong audit hiện tại, namespace mới, cap riêng; không reset claim/receipt local6 hoặc24. Pro upper-bound reserve khoảng0.04471USD/request với cap2048;30request cần≥1.342USD reserve mô phỏng, không nhận đây là billFree. Giữ automaticretry0 để không chờ vònglặp; hết quota/demand thì lưu thiếu/unknown rồi tiếp phần offline.

## Trình tự và điều kiện hoàn tất còn lại

1. Hoàn tất review24/multisource local đang dở trước nghiệm thu labels. Không chạy lại local chỉ vì đổi cloud tiers.
2. Tiếp pilot cloud cùng30ID bằng namespace/contract mới, cap tường minh; kiểm output/reasoning/finish và chấm tay. Bounded setup không thay cho pilot.
3. Chỉ sau pilot mới chốt cap/dispatch và chạy nhiều hơn trong quota; không suy kết quả toàn bộ từ schema/smoke.
4. Nếu dùng GPT riêng làm tier chính, phải có generation PASS, giá/cost-basis và input-budget contract trước; reference không tự thay ba tầng.
5. Khi đổi profile/provider, pin model/config/question hashes, tách run; không trộn raw logs khác model.
