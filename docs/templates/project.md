# Kế hoạch tổng thể — LLM Router & Prompt Chaining cho Gia sư Toán tiếng Việt

> **Kế hoạch tổng thể dùng chung:** lịch/chỉ tiêu/ngân sách là mục tiêu hoặc ước tính, không phải kết quả thực tế. Xem [progress](progress.md) và [nhiệm vụ](next-steps.md); cập nhật templates ngay sau mỗi kết quả mới, gồm partial/fail/blocked. Checklist tuần chỉ tích theo bằng chứng, không theo ngày đã qua. Dịch trực tiếp trong phiên là lựa chọn hợp lệ, không bắt buộc API.

> **Đề tài 15:** Tối ưu hóa chi phí tính toán và độ trễ (latency) thông qua LLM Router và Prompt Chaining trong hệ thống Gia sư AI.
> Phục vụ Nội dung 7.1: xây dựng kiến trúc điều phối thông minh (phân luồng câu hỏi dễ/khó).

| | |
|---|---|
| Thời gian | 8 tuần: **23/11/2026 → 17/01/2027** (dự phòng đến ~22/01) |
| Nhân lực | 1 người |
| Phần cứng | Laptop RAM 24GB, không GPU · Kaggle (GPU T4/P100, 30h/tuần) để train |
| API | Groq Free: GPT-OSS20B/120B; OpenRouter `:free` dự phòng opt-in; GPT riêng optional |
| Môn học của gia sư | Toán (tiểu học → THPT), tiếng Việt |

---

## 1. Mục tiêu & câu hỏi nghiên cứu

**Mục tiêu:** xây dựng một lớp proxy độc lập nhận câu hỏi Toán của học sinh, **tự quyết định model nào trả lời** (rẻ/nhanh hay mạnh/đắt) và **áp dụng chuỗi prompt** cho câu khó, sao cho chất lượng gần bằng việc luôn dùng model mạnh nhưng chi phí và độ trễ thấp hơn nhiều.

**Câu hỏi nghiên cứu**
- **RQ1:** Router học từ dữ liệu (TF-IDF, embedding, PhoBERT) tiết kiệm được bao nhiêu chi phí so với luôn dùng model mạnh, ở cùng mức chất lượng?
- **RQ2:** Đánh giá độ khó trước khi trả lời (*predictive routing*) hay để model rẻ trả lời trước rồi chuyển lên model mạnh khi không chắc (*cascade*), cách nào tốt hơn trên Toán tiếng Việt?
- **RQ3:** Prompt chaining (phân tích → giải → kiểm tra) cải thiện độ chính xác trên câu khó bao nhiêu, và đổi lại tốn thêm bao nhiêu chi phí/latency?

**Chỉ tiêu thành công (mục tiêu đặt trước):**
- Router đạt ≥ **95%** accuracy của "luôn dùng Pro" với ≤ **40%** chi phí.
- p50 latency giảm ≥ **30%** so với "luôn dùng Pro".
- Proxy chạy độc lập, có API chuẩn OpenAI, có demo.

## 2. Kiến trúc

```
                         ┌────────────── semantic cache (hit → trả lời ngay)
Câu hỏi ──► Proxy ──────►│
 (FastAPI, chuẩn OpenAI) └──► ROUTER ──┬── tầng 0: Qwen2.5-3B local (Ollama, CPU) — 0đ
                                      ├── tầng 1: Groq GPT-OSS20B (vai trò flash)
                                      └── tầng 2: Groq GPT-OSS120B (vai trò pro) + PROMPT CHAIN
                                              Phân tích → Giải → Kiểm tra (↺) → Diễn đạt kiểu gia sư
                    Log mọi request: tier, tokens, cost, latency ──► SQLite / JSONL ──► /stats, đồ thị
```

**Model hiện hành (05/12/2026):** [free-model-integration](plans/free-model-integration.md). Tên `flash/pro` bên dưới là vai trò tầng1/2, không khẳng định dòng Gemini; model mạnh dự kiến phải kiểm pilot. Groq Free đã xác minh Billing; feeFree và public-list modeled cost tách riêng. Giữ định nghĩa nhãn0/1/2/3 và rawlogs cũ.

## 3. Dữ liệu (~3.000 câu, đã kiểm tra là có sẵn trên HuggingFace)

| Nguồn | HF id | Loại đáp án | Độ khó dự kiến | Lấy |
|---|---|---|---|---|
| ViMathQA (Toán tiểu học) | `vinhnq29/vietnamese-elementary-math` | Trắc nghiệm A–D | Dễ | 900 |
| ViGSM8K | `hllj/vi_gsm8k` | Số | Trung bình | 1.000 |
| VNHSGE Toán (THPT QG 2019–2023) | `Elfsong/vnhsge-v` (config `Mathematics`) | Trắc nghiệm A–D | Trung bình–khó | ~200 (bỏ câu có hình) |
| MATH dịch sang tiếng Việt | `EleutherAI/hendrycks_math` + dịch trực tiếp hoặc provider tùy chọn | LaTeX | Khó (Level 2–5) | 900 |

Chia **train/val/test = 67/16.5/16.5** theo mục tiêu, phân tầng theo nguồn và giữ nguyên nhóm bài; báo số nguyên thực tế, không cắt nhóm để ép tỷ lệ. Tập test **đóng băng** từ tuần 2, chỉ dùng cho báo cáo cuối.

**Nhãn routing:** chạy cả 3 tầng lên mọi câu (local temperature0; cloud theo supports_temperature của profile, ghi rõ trong contract), rồi đặt
`label = tầng rẻ nhất trả lời đúng` (0 = local, 1 = Flash, 2 = Pro, 3 = không tầng nào đúng).
Chỉ đặt nhãn trên response hợp lệ đủ ba tầng trong phạm vi đã xác định; lỗi/thiếu không coi là sai hoặc nhãn3. Sau khi đủ log mới chạy thí nghiệm router offline. Chưa được giả định Pro đúng thay response chưa có.

## 4. Phương pháp

| Mã | Phương pháp | Ghi chú |
|---|---|---|
| B0–B3 | Luôn local / luôn Flash / luôn Pro / ngẫu nhiên theo tỉ lệ | Tham chiếu |
| B* | **Oracle** (biết trước nhãn) | Giới hạn trên của mọi router |
| R1 | Rule-based (độ dài, ký hiệu toán, từ khóa, nguồn lớp) | |
| R2 | TF-IDF (word + char n-gram) + Logistic Regression | CPU |
| R3 | Sentence embedding (`bge-m3` / `multilingual-e5`) + LogReg/MLP/kNN | CPU, encode một lần rồi cache |
| R4 | Fine-tune PhoBERT-base / `vinai/phobert-base-v2` | Kaggle GPU |
| R5 | LLM-as-router (Flash-Lite chấm độ khó, few-shot) | API |
| R6 | Cascade: local → (self-consistency / verify) → Flash → Pro | |
| R7 | Router xác suất + quét ngưỡng τ, thêm cost-aware threshold | Ra được đường Pareto |
| C0–C3 | Zero-shot / CoT / Chain (Analyze→Solve→Verify) / Chain + Tutor | Trên tập khó |
| X1 | Semantic cache | Thêm |

## 5. Đánh giá

- **Chất lượng:** accuracy (theo nguồn và tổng thể).
- **Chi phí:** USD = tokens × bảng giá (configs/models.yaml). Local tính 0đ, có ghi chú thêm thời gian CPU.
- **Latency:** p50, p95 đầu-cuối, **tính cả thời gian router**.
- **Routing metrics:** % lượt vào mỗi tầng, **APGR**, **CPT(50%)**, **CPT(80%)** (theo RouteLLM).
- **Đồ thị chính:** Cost–Accuracy Pareto (router là đường, baseline là điểm), Latency–Accuracy.
- **Kiểm định:** bootstrap 1.000 lần trên tập test để có khoảng tin cậy 95% cho accuracy và cost.

## 6. Lộ trình

| Tuần | Ngày | Trọng tâm | Mốc bàn giao | Chi tiết |
|---|---|---|---|---|
| 1 | 23/11–29/11 | Hạ tầng + dữ liệu | Dataset ~3k câu, gọi được 3 tầng, pilot 30 câu | [week01](weeks/week01.md) |
| 2 | 30/11–06/12 | Chạy 3 tầng toàn bộ → nhãn | `responses/*.jsonl`, `labels.jsonl`, EDA, baseline B0–B3, B* | [week02](weeks/week02.md) |
| 3 | 07/12–13/12 | Router cổ điển + khung đánh giá | `simulate.py`, R1–R3, Pareto v1 | [week03](weeks/week03.md) |
| 4 | 14/12–20/12 | Router nâng cao | R4 PhoBERT, R5, R6, R7; bảng đầy đủ trên val | [week04](weeks/week04.md) |
| 5 | 21/12–27/12 | Prompt chaining + cache | C0–C3, semantic cache | [week05](weeks/week05.md) |
| 6 | 28/12–03/01 | Proxy + demo + benchmark trực tiếp | FastAPI, Gradio demo, benchmark test end-to-end | [week06](weeks/week06.md) |
| 7 | 04/01–10/01 | Phân tích lỗi, ablation, viết báo cáo | Bản nháp báo cáo hoàn chỉnh | [week07](weeks/week07.md) |
| 8 | 11/01–17/01 | Buffer + hoàn thiện | Báo cáo, slide, video demo, repo sạch | [week08](weeks/week08.md) |

**Phần bắt buộc** (nếu bị trễ thì giữ lại): B0–B3, B*, R2, R3, R6, C0 vs C2, Proxy, báo cáo.
**Phần cộng điểm:** R4 PhoBERT, R5, cache, UI demo, bootstrap CI.

## 7. Ngân sách và quota hiện hành

Tài khoản Groq đang ở Free/$0 (Billing xác minh05/12/2026); OpenRouter balance0, chỉ pinned`:free` với quota dùng chung hữu hạn. Không nạp tiền/nâng gói. HeaderGroq quan sát1.000RPD/8.000TPM; không cam kết throughput/capacity. KeyGPT riêng có quota provider nhưng free/giá từngmodel chưa xác minh, không lấy số dư làm giá0.

Các giá USD/Mtoken trong profileGroq là public-list estimates để bảo toàn reservation và nghiên cứu modeled cost; không phải khoản đã trả. APIfeeFree, chi phí máy và mức tiết kiệm USD cần báo riêng, không dùng giá0 của mọi key để kết luận router tối ưu. Ngân sách modeled reserve bảo thủ theo verifiedcontextbound; lệnh/caps ở [planfree](plans/free-model-integration.md). Không suy Pro đúng khi thiếu response; labels phải đủ3tầng hợp lệ.

## 8. Rủi ro

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Rate limit / quota cloud free hữu hạn | Cao | Cache/resume theo contract, không retry vô hạn; chọn profile mới cho thí nghiệm riêng và giữ response thiếu unknown |
| Qwen local quá chậm trên CPU | TB | Dùng 1.5B; `num_predict` 768; chạy qua đêm; hoặc chạy trên Kaggle |
| Trích đáp án sai → nhãn nhiễu | TB | Unit test + kiểm tay 100 mẫu; tỉ lệ `pred=None` > 3% thì sửa prompt/regex |
| Nhãn lệch (đa số "local đủ") | TB | Class weight, lấy mẫu cân bằng, báo cáo macro-F1 |
| Bản dịch MATH kém | Thấp | Kiểm tay 50 câu; prompt giữ nguyên LaTeX |
| Trễ tiến độ | TB | Tuần 8 là buffer; cắt phần cộng điểm trước |

## 9. Tài liệu tham khảo chính

- Ong et al., 2024. *RouteLLM: Learning to Route LLMs with Preference Data.*
- Chen, Zaharia, Zou, 2023. *FrugalGPT: How to Use LLMs While Reducing Cost and Improving Performance.*
- Ding et al., 2024 (ICLR). *Hybrid LLM: Cost-Efficient and Quality-Aware Query Routing.*
- Wei et al., 2022. *Chain-of-Thought Prompting Elicits Reasoning in LLMs.*
- Wang et al., 2023. *Self-Consistency Improves Chain of Thought Reasoning.*
- Hendrycks et al., 2021. *Measuring Mathematical Problem Solving with the MATH Dataset.*
- Dao et al., 2023. *VNHSGE: Vietnamese High School Graduation Examination Dataset for LLMs.*
- Nguyen & Nguyen, 2020. *PhoBERT: Pre-trained language models for Vietnamese.*

## 10. Theo dõi tiến độ liên tục

Sau **mỗi kết quả mới**, kể cả một phần/lỗi/bị chặn hoặc kết quả subagent, coordinator cập nhật [progress](progress.md), [next-steps](next-steps.md) và tuần liên quan ngay, kèm bằng chứng/hash và phần chưa đạt. Không đợi cuối tuần/cuối phiên; không tạo progress/plan mới theo ngày.

Thư mục ngày chỉ lưu report các đợt thực chạy. Subagent đọc các view chung và trả templates_delta; chỉ coordinator ghi tracking chung. Git hiện tại chỉ local; commit/push/merge theo yêu cầu lại của người dùng, không tự coi là điều kiện bắt buộc để tích một mốc code/dữ liệu.
