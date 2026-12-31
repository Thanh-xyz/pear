# Hệ thống LLM Router 3 tầng và Prompt Chaining cho Gia sư Toán tiếng Việt

> **Trạng thái tài liệu:** `DRAFT — BẢN NHÁP OFFLINE` (rà soát nội dung 2026-12-31, `Asia/Ho_Chi_Minh`). Kết quả val là chẩn đoán trên các panel/mẫu số ghi kèm, không phải chọn cấu hình chính thức; test chỉ có cận identification sau lượt test-once, không có point accuracy đầy đủ hay cost. Số train419/train438 và một số claim cache/lịch sử vẫn chưa truy được. Các kết quả thiếu nguồn không được suy diễn.
>
> **Quy ước chi phí:** Chi phí USD trong toàn báo cáo là **chi phí mô phỏng không phát sinh hóa đơn (`modeled_non_billed`)** tính theo bảng giá công khai trong `configs/models.yaml` nhân với lượng token ghi nhận trong log. Chi phí hóa đơn thực tế và chi phí điện/phần cứng local là `unknown`.

---

## Tóm tắt (Abstract)

Đề tài thiết kế hệ thống **định tuyến LLM ba tầng** kết hợp prompt chaining và semantic cache cho bài toán Toán tiếng Việt. Bộ dữ liệu V2 có **2.995 câu hỏi / 2.932 nhóm**, chia `2.008 train / 493 val / 494 test` theo nhóm (0 nhóm cắt ngang; nguồn: `docs/templates/notes/source-provenance.md`, `docs/templates/notes/methods.md`). Kết quả val mới bổ sung gồm router TF-IDF + Logistic Regression: **AUC local 0,643; flash 0,537 (23 mẫu âm); Pro 0,462 (n=23)**; tham số `C=0,01` chọn trên val nên kết quả có thiên lệch chọn lựa (nguồn: `docs/2026-12-31/reports/cache-theta-tfidf.md`, mục TF-IDF). Đây là AUC, không phải accuracy.

Trong cache BGE-M3, ngưỡng vận hành được giữ ở **θ=0,95**: trong phép thử 3.000 cặp cùng bộ số, 28/77 paraphrase được nhận ra, còn 5 cặp vượt ngưỡng và có rủi ro khác đáp án. Number guard chặn toàn bộ **93/93** cặp đổi số đã kiểm tra; đây là phép thử cặp, không phải ước lượng tỷ lệ lỗi production (nguồn: `docs/2026-12-31/reports/cache-theta-tfidf.md`, mục Cache). Trên panel val 475 ID, phân tích lỗi ghi nhận 3 tầng: **128 under / 42 over / 295 đúng**; 2 tầng: **11 under / 6 over / 448 đúng**; **10 nhãn 3** được ghi unknown (nguồn: cùng report, mục Loại lỗi). Chi phí và độ nhạy giá `null` do record val thiếu token. Test 494 ID chỉ có 465 assigned và 29 excluded; kết quả test sẵn có là cận accuracy, không phải point accuracy đầy đủ, cost `null` (nguồn: `report/results/heldout-bounds-20261226/manifest.json`).

Trên panel chain val 22 câu khó, C0/C1/C2/C2-mix có lần lượt 13/19, 10/19, 14/20, 8/16 đúng/chấm được; verdict xét tay do AI, chưa có duyệt người và mẫu không chứng minh chain cải thiện (nguồn: `docs/2026-12-30/reports/chain-val-c0-c2.md`). Các số liệu này là kết quả chẩn đoán có giới hạn; không khẳng định hiệu quả tổng quát, hóa đơn thực hoặc chất lượng test đầy đủ.

---

## Chương 1. Mở đầu

### 1.1. Bối cảnh và đặt vấn đề

Ứng dụng mô hình ngôn ngữ lớn làm gia sư Toán học đặt ra hai yêu cầu trái ngược nhau: học sinh cần lời giải chính xác từng bước và phản hồi nhanh trong quá trình tự học, nhưng bài toán Toán phân hóa rất mạnh về độ khó. Giả thuyết cần kiểm chứng của đề tài là mô hình nhỏ hoặc tầm trung có thể giải một phần câu hỏi, còn các câu khó cần mô hình lớn hoặc chuỗi suy luận nhiều bước; chưa giả định trước tỷ lệ câu dễ/khó. Các nghiên cứu định tuyến và cascade cho thấy cần đánh giá đánh đổi theo miền truy vấn và cấu hình mô hình [1], [2]. Nếu gửi toàn bộ lưu lượng truy vấn lên mô hình mạnh nhất (*Always-Pro*), hệ thống phải gánh chi phí gọi API cao và độ trễ chờ kéo dài không cần thiết trên các câu dễ.

### 1.2. Câu hỏi nghiên cứu và mục tiêu

Đề tài tập trung trả lời ba câu hỏi nghiên cứu (Research Questions):

- **RQ1 (Hiệu quả định tuyến 3 tầng):** Bộ định tuyến phân luồng 3 tầng (`local / Flash / Pro`) có thể tiết kiệm bao nhiêu phần trăm chi phí mô phỏng so với phương án luôn gọi mô hình mạnh nhất (`B2`), khi duy trì cùng mức chất lượng?
- **RQ2 (Predictive Routing so với Cascade):** Dự đoán độ khó trước khi sinh câu trả lời (*predictive routing*) hay để mô hình rẻ trả lời trước rồi leo thang khi không đủ tin cậy (*cascade* / *hybrid cascade*) hiệu quả hơn về độ chính xác, chi phí và độ trễ trên Toán tiếng Việt?
- **RQ3 (Prompt Chaining cho câu khó):** Chuỗi suy luận nhiều bước (`Analyze → Solve → Verify`, `C2-mix`, `Self-Consistency`) cải thiện độ chính xác trên các câu khó (nhãn 2–3) bao nhiêu, và đánh đổi thêm bao nhiêu chi phí/độ trễ?

**Chỉ tiêu nghiệm thu đặt trước (trên tập `test` đóng băng):**
1. Router tốt nhất đạt **≥ 95%** độ chính xác của `B2` (Always-Pro) với **≤ 40%** chi phí mô phỏng.
2. Độ trễ trung vị (`p50`) giảm **≥ 30%** so với `B2`.

### 1.3. Các đóng góp chính

1. **Bộ dữ liệu và quy trình tạo nhãn chuẩn hóa cho Toán tiếng Việt (V2):** Hợp nhất `2.995` câu hỏi (`2.932` nhóm) từ 4 nguồn có provenance/hash/license, bộ chấm đáp án nghiêm ngặt `strict-output-v3`, quy trình thu thập nhãn có thể phục hồi (`resumable ledger`) và bảo toàn trạng thái `unknown` cho các response thiếu/lỗi.
2. **Hệ thống 7 họ Router (`R1–R7`) và cơ chế chống rò rỉ 3 lớp:** Từ luật thủ công (`R1`), TF-IDF hỗ trợ tách từ tiếng Việt (`R2`), embedding đa ngữ có hiệu chuẩn xác suất (`R3`), PhoBERT (`R4`), LLM-as-router (`R5`), Cascade/Hybrid Cascade (`R6`) đến tối ưu ngưỡng theo ngân sách/mục tiêu (`R7`).
3. **Chuỗi suy luận `C0–C3` và Math-Safe Semantic Cache:** Thiết kế chuỗi 4 bước bằng tiếng Việt cho câu khó và bộ nhớ đệm ngữ nghĩa có **number guard** (`require_same_numbers=True`) ngăn chặn lỗi *false cache hit* khi bài toán bị đổi con số.
4. **Kiến trúc Proxy, Demo và Bộ công cụ đánh giá tái lập:** Xây dựng FastAPI Proxy tích hợp SQLite logging (`proxy/`), giao diện Gradio 3 tab (`demo/app.py`), khung benchmark đầu cuối có bootstrap CI 95% (`eval/benchmark_live.py`), khung phân tích lỗi (`eval/error_analysis.py`) và khung 5 thí nghiệm ablation (`eval/ablation.py`).

---

## Chương 2. Cơ sở lý thuyết và Nghiên cứu liên quan

### 2.1. Định tuyến LLM trước khi sinh (RouteLLM)

Nguồn cho mô tả và các thước đo trong mục này: [1].

Ong et al. (2024) trong *RouteLLM* (`arXiv:2406.18665`) nghiên cứu bài toán định tuyến nhị phân trước khi sinh (*pre-generation routing*): với mỗi truy vấn, bộ định tuyến ước lượng xác suất mô hình mạnh thắng mô hình yếu từ dữ liệu ưa thích theo cặp (*pairwise preference*) rồi so sánh với ngưỡng $\tau$. RouteLLM đề xuất hai thước đo chuẩn để đánh giá đường cong chất lượng – chi phí:
- **PGR (Performance Gap Recovered):** $\text{PGR} = \frac{r(\text{router}) - r(\text{weak})}{r(\text{strong}) - r(\text{weak})}$, đo tỷ lệ khoảng cách chất lượng giữa mô hình yếu và mạnh mà router thu hồi được (không xác định khi $r(\text{strong}) = r(\text{weak})$).
- **APGR** (diện tích dưới đường cong PGR theo tỷ lệ gọi mô hình mạnh) và **CPT($x\%$)** (tỷ lệ gọi mô hình mạnh tối thiểu để đạt $x\%$ PGR).

Một bài học thực nghiệm quan trọng của RouteLLM là hiệu năng router phụ thuộc mạnh vào phân phối miền truy vấn: router huấn luyện chỉ từ dữ liệu tổng quát (Chatbot Arena) suy giảm mạnh khi đánh giá ngoài phân phối trên MMLU/GSM8K. Do đó, đề tài huấn luyện và hiệu chuẩn trực tiếp trên phân phối Toán tiếng Việt và tách biệt hoàn toàn tập `val`/`test`.

### 2.2. Chuỗi tầng mô hình sau khi sinh (FrugalGPT)

Nguồn cho mô tả cascade và tính bổ trợ trong mục này: [2].

Chen, Zaharia và Zou (2024) trong *FrugalGPT* (*TMLR 2024*, `arXiv:2305.05176`) hệ thống hóa ba nhóm kỹ thuật giảm chi phí LLM: thích ứng prompt (*prompt adaptation*), xấp xỉ LLM (*LLM approximation* gồm caching và fine-tuning) và **xếp tầng mô hình (*LLM cascades*)**. Khác với *predictive routing*, một hệ thống *cascade* gọi mô hình rẻ trước, chấm điểm chất lượng câu trả lời vừa sinh, và chỉ leo thang sang mô hình đắt hơn nếu điểm tin cậy dưới ngưỡng. Cách tiếp cận này tận dụng được thông tin của câu trả lời trung gian và tính bổ trợ giữa các mô hình (kể cả khi mô hình rẻ giải đúng câu mà mô hình đắt giải sai), nhưng phải trả giá bằng **chi phí và độ trễ cộng dồn** trên những truy vấn bị leo thang qua nhiều tầng.

### 2.3. Prompt Chaining, Chain-of-Thought và PhoBERT

Trong thiết kế đề tài, chuỗi *Analyze → Solve → Verify* và router dùng PhoBERT được mô tả trong ghi chú phương pháp [3], mục 6.3–6.4 và 8.1, 8.5. Đây là nguồn mô tả triển khai nội bộ, không phải nguồn sơ cấp cho lịch sử CoT, Self-Consistency hay PhoBERT. Notes hiện chưa có tài liệu sơ cấp cho các kỹ thuật này; vì vậy bản nháp chưa khẳng định hiệu quả giảm sai sót của chúng trên Toán tiếng Việt. Việc bổ sung nguồn sơ cấp và đánh giá hiệu quả là phần còn thiếu, không được thay bằng kết quả ước đoán.

### 2.4. So sánh định vị với các nghiên cứu trước

Bảng 2.1 đối chiếu các nghiên cứu [1], [2] với thiết kế đề xuất, không phải benchmark chung.

**Bảng 2.1. So sánh định vị nghiên cứu.** Bảng định tính, không có trục; số tầng tính bằng tầng, phí API local bằng USD.

| Tiêu chí | RouteLLM (2024) | FrugalGPT (2024) | Hệ thống đề xuất |
|---|---|---|---|
| Số tầng mô hình | 2 tầng (Weak / Strong cloud) | Chuỗi nhiều tầng cloud | **3 tầng** có tầng 0 `local` (phí API 0 USD) |
| Thời điểm quyết định | Trước khi sinh (Predictive) | Sau khi sinh (Cascade) | So sánh trực tiếp **Predictive (R1–R5, R7)** vs **Cascade/Hybrid (R6)** |
| Nguồn nhãn | Preference chủ quan (Arena) | Quality scorer học máy | **Nhãn khách quan 0/1/2/3** từ đáp án Toán (`strict-output-v3`) |
| Miền & Ngôn ngữ | Tiếng Anh tổng quát | Tiếng Anh nhiều tác vụ | **Toán tiếng Việt** (4 nguồn, 2.995 câu) |
| Xử lý câu khó & Cache | Không có chain / cache toán | Caching tổng quát | **Prompt Chaining C0–C3** + **Math-Safe Cache** (number guard) |

---

## Chương 3. Dữ liệu và Quy trình tạo nhãn

### 3.1. Tổng quan bộ dữ liệu chuẩn hóa V2

Bảng 3.1 trình bày cơ cấu dữ liệu; ghi chú provenance của các nguồn được liệt kê tại [4].

**Bảng 3.1. Cơ cấu dữ liệu chuẩn hóa V2.** Đơn vị: câu hỏi và nhóm bài; bảng không có trục.

Bộ dữ liệu phiên bản chính thức `150506-226498-data-registry-v2` gồm **2.995 câu hỏi** thuộc **2.932 nhóm bài toán (`group_id`)**, bảo toàn toàn bộ `id` và `gold` dưới dạng chuỗi gốc cùng provenance/revision/SHA-256 của từng snapshot nguồn:

| Nguồn dữ liệu | Số câu | Đặc trưng nội dung | Xử lý chuẩn hóa |
|---|---:|---|---|
| **ViGSM8K** | 1.000 | Toán có lời văn tiếng Việt (tiểu học/THCS) | Giữ nguyên tiếng Việt, lọc trùng & kiểm gold |
| **ViMathQA** | 900 | Toán phổ thông tiếng Việt nhiều chủ đề | Chuẩn hóa schema, rà soát câu hỏi & đáp án |
| **MATH (dịch)** | 900 | Toán thi đấu trung học (7 phân nhánh) | Chọn 900 câu cố định, dịch sang tiếng Việt kèm kiểm duyệt hash |
| **VNHSGE** | 195 | Đề thi tốt nghiệp THPT Quốc gia (trắc nghiệm A–D) | Giữ ký hiệu toán LaTeX & định dạng đáp án MCQ |
| **Tổng cộng** | **2.995** | **2.932 nhóm bài toán độc lập** | **Chia nhóm: `2.008 train` / `493 val` / `494 test` (`0` rò rỉ nhóm)** |

Toàn bộ bước khử trùng lặp và xử lý xung đột đáp án chuẩn (`configs/data_corrections.jsonl`, có lưu ID, hash trước sửa, lý do và bằng chứng) được thực hiện **trước khi chia split**. Không có `group_id` nào xuất hiện đồng thời ở nhiều split.

### 3.2. Bộ chấm đáp án `strict-output-v3` và định nghĩa nhãn

Để loại bỏ nhiễu từ so sánh chuỗi thô, module `src/answer_extract.py` triển khai bộ chấm `strict-output-v3`:
- Hỗ trợ chuẩn hóa số hữu tỷ chính xác (*exact rational*), phân số/LaTeX và đáp án trắc nghiệm `A–D`.
- Không nới lỏng sai số ngầm (ví dụ không coi `44.99 == 45`) và không tự suy đoán đáp án từ các câu trả lời mơ hồ.
- Khi không thể trích xuất hoặc chưa chấm được, hàm trả về `(None, None)` (`unknown`), tuyệt đối không gán nhầm thành `False` hay nhãn `3`.

Dựa trên vector tính đúng của 3 tầng `(correct_local, correct_flash, correct_pro)` khi cả 3 response đều hợp lệ và đã được chấm, nhãn định tuyến `label` được định nghĩa như sau:
- **Nhãn `0` (`local`):** tầng `local` trả lời đúng (tầng rẻ nhất giải được).
- **Nhãn `1` (`flash`):** `local` sai và `flash` đúng.
- **Nhãn `2` (`pro`):** `local` và `flash` đều sai, `pro` đúng.
- **Nhãn `3` (`unsolvable`):** cả 3 tầng đều sai (đối tượng mục tiêu của Prompt Chaining).
- **`unknown` (`null`):** bất kỳ trường hợp nào thiếu response, lỗi mạng/HTTP hoặc chưa chấm được.

### 3.3. Tiến độ thu thập nhãn `LABEL-01` và kết quả EDA chẩn đoán

Quá trình thu thập nhãn thực tế sử dụng cơ chế resumable ledger (`scripts/collect_labels_extended.py`) trên canonical job `data/responses/resumable-labels-v1` với giới hạn hữu hạn mỗi chunk `≤ 8` IDs và bộ đếm tích lũy không hoàn lại. Tính đến mốc cập nhật gần nhất (**sau chunk 95**, ngày 13/12/2026):
- Đã hoàn tất **2.251** response slots, thu được **698 / 2.995 nhãn** (toàn bộ thuộc `train`, `0 val`, `0 test`; còn `2.297 unknown`, `manual_blocked = false`, `2` slot đã defer có kiểm toán).
- Phân bố nhãn tích lũy trên `698` câu `train`: **Nhãn 0 = 372 (53,3%)**, **Nhãn 1 = 316 (45,3%)**, **Nhãn 2 = 7 (1,0%)**, **Nhãn 3 = 3 (0,4%)**.

Trên mốc kiểm toán EDA chẩn đoán **`train419`** (`419` nhãn `train`, `0 val/test`, báo cáo `132550-995979`):
- **Tiềm năng tiết kiệm của Oracle (`B*`):** đường biên lý thuyết 3 tầng đạt mức tiết kiệm tối đa **71,29%** chi phí mô phỏng (`modeled_non_billed`) so với phương án luôn gọi Pro (`B2`).
- **Tính phi đơn điệu (*non-monotonicity*):** ghi nhận **`2 / 419 = 0,48%`** câu hỏi mà tầng `local` giải đúng nhưng tầng `Pro` giải sai (`local_ok_pro_wrong`), khẳng định sự cần thiết của việc lưu đủ kết quả cả 3 tầng và không giả định mô hình mạnh luôn bao trùm mô hình yếu.
- Thống kê phân bố nhãn đầy đủ trên toàn bộ `2.995` câu và các split `val`/`test` đang ở trạng thái `không truy được` / `không truy được`.

---

## Chương 4. Kiến trúc hệ thống

Hệ thống được thiết kế theo mô hình **Proxy độc lập** (`proxy/`) tách biệt hoàn toàn lớp định tuyến/bộ nhớ đệm/ghi nhật ký khỏi giao diện người dùng (`demo/app.py`) và các nhà cung cấp mô hình (`src/llm_client.py`).

Hình 4.1 minh họa luồng xử lý của hệ thống.

**Hình 4.1. Luồng truy vấn qua Proxy, cache, router và ba tầng mô hình.** Sơ đồ luồng không có trục hay đơn vị đo; mũi tên biểu thị hướng xử lý.

```mermaid
flowchart LR
    U["Học sinh / Gradio UI (demo/app.py)"] --> API["FastAPI Proxy (proxy/app.py)"]
    API --> PIPE["ProxyPipeline (proxy/pipeline.py)"]
    PIPE --> CACHE{"Math-Safe Cache (src/cache.py)"}
    CACHE -- "Hit (same numbers)" --> LOG["SQLite Store (proxy/store.py)"]
    CACHE -- "Miss" --> RTR["Router R1-R7 (src/routers/)"]
    RTR -- "Tier 0" --> T0["Local: qwen2.5:3b (Ollama)"]
    RTR -- "Tier 1" --> T1["Flash: gpt-oss-20b (Groq)"]
    RTR -- "Tier 2" --> T2["Pro: gpt-oss-120b + Chains C0-C3 (src/chains/)"]
    T0 --> LOG
    T1 --> LOG
    T2 --> LOG
    LOG --> RESP["Phản hồi JSON (đáp án, tầng, chi phí, độ trễ)"]
    RESP --> U
```

### 4.1. Các thành phần chính

1. **FastAPI Proxy (`proxy/app.py`, `proxy/pipeline.py`):**
   - Cung cấp các endpoint `POST /ask` (chế độ `solve` đầy đủ hoặc `hint` gợi ý ẩn đáp án/lời giải), `POST /feedback` (lưu đánh giá người dùng vào SQLite), `GET /stats` (thống kê số lượt gọi, tỷ lệ cache hit, phân bố tầng, tổng chi phí mô phỏng) và `GET /health`.
   - Trong `ProxyPipeline`, mọi truy vấn đi qua bộ nhớ đệm với ràng buộc cứng `require_same_numbers=True`, sau đó mới qua Router và tầng mô hình tương ứng; mọi chi phí chưa quan sát được giữ `null` thay vì ép về `0`.
2. **Lưu trữ nhật ký SQLite (`proxy/store.py`):**
   - Ghi bền vững `request_id`, câu hỏi, chế độ, tầng được chọn, trạng thái cache hit/miss, độ trễ đo được, lượng token, chi phí mô phỏng (`modeled_non_billed`) và phản hồi người dùng để phục vụ phân tích sau này và huấn luyện cải tiến (*online feedback loop*).
3. **Giao diện minh họa Gradio 3 tab (`demo/app.py`):**
   - **Tab 1 — Hỏi đáp gia sư:** nhập câu hỏi Toán (hoặc chọn từ 10 câu mẫu tích hợp), chọn chế độ `solve` / `hint` (chế độ `hint` tự động lọc bỏ trường `text`/`solution` để không làm lộ đáp án), xem tầng được định tuyến, trạng thái cache và gửi feedback.
   - **Tab 2 — So sánh 3 tầng:** đối chiếu trực quan phản hồi, thời gian và chi phí giữa `local`, `flash` và `pro`.
   - **Tab 3 — Thống kê & chi phí:** hiển thị bảng tổng hợp và phân bố tầng theo thời gian thực từ `GET /stats`.

---

## Chương 5. Phương pháp

### 5.1. Bộ 22 đặc trưng câu hỏi (`src/question_features.py`)

Mọi đặc trưng đều được trích xuất **thuần túy từ văn bản `question`** (không đọc `source`, `gold` hay nhãn), gồm 22 thuộc tính thuộc 4 nhóm: độ dài cấu trúc (số ký tự, số từ, số câu, số dòng), tín hiệu toán học/LaTeX (số biểu thức `$`, ký hiệu phân số `\frac`, căn thức, tích phân, đạo hàm, phương trình, bất đẳng thức), mật độ số học (số lượng hằng số, số lớn, phần trăm) và từ khóa bậc học tiếng Việt (trắc nghiệm A–D, hình học, xác suất, tổ hợp).

### 5.2. Bảy họ Router (`R1–R7`)

Các bộ định tuyến học máy dự đoán đồng thời xác suất đúng độc lập $\hat{p}_0(x), \hat{p}_1(x), \hat{p}_2(x)$ của 3 tầng (hoặc phân phối lớp) và chọn tầng rẻ nhất thỏa mãn ngưỡng $\tau$:
$$\hat{t}(x; \tau) = \begin{cases} 0 \text{ (local)} & \text{nếu } \hat{p}_0(x) \ge \tau \\ 1 \text{ (flash)} & \text{nếu } \hat{p}_0(x) < \tau \text{ và } \hat{p}_1(x) \ge \tau \\ 2 \text{ (pro)} & \text{ngược lại.} \end{cases}$$

- **R1 — Rule-based & Decision Tree (`src/routers/rules.py`):** tập luật cố định theo độ dài/ký hiệu toán và cây quyết định nông (`max_depth=4`) trên 22 đặc trưng.
- **R2 — TF-IDF Router (`src/routers/tfidf.py`):** kết hợp TF-IDF từ/n-gram ký tự (hỗ trợ tùy chọn tách từ tiếng Việt `pyvi`) + 22 đặc trưng chuẩn hóa, triển khai cả hai biến thể 3 bộ phân loại nhị phân độc lập (`binary`) và phân lớp đa nhãn (`multiclass`).
- **R3 — Multilingual Embedding Router (`src/routers/embedding.py`):** dùng vector biểu diễn `BAAI/bge-m3` hoặc `intfloat/multilingual-e5-base` kết hợp đầu phân loại `LogisticRegression`, `MLP` và `kNN` (`k=20`), bổ sung hiệu chuẩn xác suất (*Platt scaling / Sigmoid* và *Isotonic*) giúp giảm mạnh sai số hiệu chuẩn ECE.
- **R4 — PhoBERT Fine-tuned (`src/routers/phobert.py`):** nạp trọng số cục bộ theo cơ chế lazy (`local_files_only=True`) để dự đoán xác suất 3 tầng trên CPU; gói chuẩn bị huấn luyện Kaggle đã hoàn tất (`scripts/prepare_kaggle_bundle.py`), trọng số huấn luyện thực đang chờ đủ nhãn (`không truy được`).
- **R5 — LLM-as-Router (`src/routers/llm_router.py`):** dùng prompt few-shot gồm 6 ví dụ lấy **chỉ từ tập `train`** (0 rò rỉ `val`/`test`) để phân loại độ khó sang JSON nghiêm ngặt, có fallback an toàn lên `Pro` khi lỗi parse hoặc ở ngưỡng biên $\tau = 0$.
- **R6 — Cascade & Hybrid Predictive-Cascade (`src/routers/cascade.py`):** mô phỏng đúng chi phí và độ trễ cộng dồn qua mọi tầng thực sự được gọi; biến thể *Cascade lai* (`tau_skip_local > 0`) bỏ qua tầng `local` cho các câu có $\hat{p}_0(x) < \tau_{\text{skip}}$ nhằm tránh lãng phí độ trễ CPU.
- **R7 — Cost-Aware Thresholding & Constrained Policy (`src/routers/threshold.py`):** tối ưu trực tiếp ngưỡng $\tau$ theo ràng buộc ngân sách (`select_threshold_under_budget`) hoặc ràng buộc chất lượng (`select_threshold_for_target_accuracy`), kết hợp tiện ích có trọng số chi phí $U_t(x; \lambda) = \hat{p}_t(x) - \lambda \tilde{c}_t$.

### 5.3. Chuỗi suy luận `C0–C3` và `C2-mix` (`src/chains/`, `scripts/run_chains.py`)

Nhằm nâng cao tỷ lệ giải đúng trên nhóm bài toán khó (nhãn 2 và nhãn 3), đề tài triển khai 5 chiến lược gọi suy luận bằng 4 mẫu prompt tiếng Việt (`analyze.txt`, `solve.txt`, `verify.txt`, `tutor.txt`):
- **C0 (Direct):** gọi trực tiếp 1 bước sinh lời giải.
- **C1 (Analyze → Solve):** bước 1 phân tích dạng toán, dữ kiện, ẩn số và phương pháp; bước 2 giải chi tiết dựa trên dàn ý.
- **C2 (Analyze → Solve → Verify):** bổ sung bước kiểm tra lại từng phép tính và điều kiện biên; nếu phát hiện lỗi, thực hiện tối đa 1 vòng giải lại có phản hồi lỗi cụ thể.
- **C2-mix (Heterogeneous Chain):** tối ưu chi phí bằng cách dùng tầng `Flash` cho bước phân tích và kiểm tra, chỉ gọi `Pro` cho bước giải chính.
- **C3 (Self-Consistency):** sinh độc lập $k$ lời giải (`temperature > 0`), trích đáp án chuẩn hóa bằng `strict-output-v3` và bầu chọn theo đa số.

### 5.4. Math-Safe Semantic Cache (`src/cache.py`)

Khác với bộ nhớ đệm ngữ nghĩa thông thường dễ gây *false hit* trên bài toán đổi số (ví dụ *"Giải $2x + 3 = 7$"* và *"Giải $2x + 3 = 9$"*), `MathSafeSemanticCache` áp dụng hai tầng điều kiện đồng thời:
1. Độ tương đồng cosine của vector embedding vượt ngưỡng `similarity_threshold`.
2. **Number Guard (`require_same_numbers = True`):** trích xuất và chuẩn hóa tập các giá trị số/phân số xuất hiện trong đề bài; nếu tập số giữa truy vấn mới và mục lưu trong cache khác nhau, hệ thống lập tức từ chối tái sử dụng (*cache miss*).

### 5.5. Cơ chế chống rò rỉ dữ liệu 3 lớp

1. **Cố định theo nhóm `group_id`:** `0` nhóm bài cắt ngang `train / val / test`; mọi đánh giá chéo trên `train` dùng 5-fold `GroupKFold`.
2. **Cách ly cứng `val` và `test`:** toàn bộ quá trình huấn luyện/chẩn đoán hiện tại nạp `0` dòng `val` và `0` dòng `test`; bộ benchmark live (`eval/benchmark_live.py`) yêu cầu cờ tường minh `--confirm-live-test` trước khi chạm tập `test`.
3. **Fit trong từng fold:** chỉ trường `question` đi vào router; mọi `TfidfVectorizer`, `StandardScaler` và bộ hiệu chuẩn xác suất chỉ được `fit` trên tập huấn luyện của từng fold.

---

## Chương 6. Thực nghiệm

### 6.1. Thiết lập thực nghiệm và chỉ số đánh giá

- **Ba tầng mô hình:** `local` = `qwen2.5:3b` (Ollama CPU local), `flash` = `openai/gpt-oss-20b` (Groq Free), `pro` = `openai/gpt-oss-120b` (Groq Free).
- **Kế toán chi phí và độ trễ:** chi phí USD là `modeled_non_billed` tính theo bảng giá công khai (`configs/models.yaml`) và token log thực tế; chi phí hóa đơn thực và phần cứng ghi `unknown`. Không bao giờ ép `None` thành `0`.
- **Thước đo đánh giá:** Accuracy, Total/Mean Modeled Cost (USD), APGR, CPT-50, CPT-80, độ trễ trung bình / `p50` / `p95`, và khoảng tin cậy **Bootstrap 95% CI** (`1.000` mẫu tái lập với `seed=42` trong `eval/benchmark_live.py`).
- **Baselines đối chiếu:** `B0` (Always-Local), `B1` (Always-Flash), `B2` (Always-Pro), `B3` (Random Router, `APGR = 0,5000`), và `B*` (Oracle 3 tầng).

### 6.2. Kết quả chẩn đoán nội bộ 5-fold GroupKFold OOF trên `train438`

> **Lưu ý phạm vi:** Bảng dưới đây là **kết quả chẩn đoán nội bộ trên `438` nhãn `train`** (`0` dòng `val`/`test`, chi phí `modeled_non_billed`), dùng để kiểm tra hoạt động của các họ router trước khi có đủ nhãn `val`/`test`; không dùng để kết luận khả năng tổng quát hóa held-out.

Kết quả chẩn đoán được trình bày tại Bảng 6.1.

**Bảng 6.1. Chẩn đoán GroupKFold OOF trên train438.** APGR không thứ nguyên; CPT là tỷ lệ chi phí so với B2; Accuracy bằng %, chi phí tối thiểu bằng % B2, độ trễ bằng giây (s); bảng không có trục.

| Router | APGR | Vượt B3 (`0,5000`) | CPT-50 | CPT-80 | Acc @ 30% B2 | Min cost @ 95% B2 | Mean latency @ $\tau=0,5$ (s) |
|---|---:|:---:|---:|---:|---:|---:|---:|
| `R3_bge_knn20` | **0,7764** | Đạt | **0,2174** | 0,4000 | **84,47%** | 45,18% B2 | 22,14 |
| `R7_cost_aware_r2` | 0,7630 | Đạt | 0,2519 | **0,3887** | 82,88% | 44,03% B2 | 43,19 |
| `R2_tfidf_binary` | 0,7623 | Đạt | 0,2827 | 0,4093 | 83,33% | 44,35% B2 | 23,89 |
| `R7_cost_aware_r3mlp` | 0,7582 | Đạt | 0,2535 | 0,3917 | 83,56% | 45,11% B2 | 44,40 |
| `R6_cascade_hybrid_r3mlp` | 0,7552 | Đạt | 0,2647 | 0,4313 | 79,22% | **43,13% B2** | 23,93 |
| `R6_cascade_pure_r3mlp` | 0,7552 | Đạt | 0,2647 | 0,4313 | 79,22% | **43,13% B2** | 23,94 |
| `R3_bge_mlp_sigmoid` | 0,7551 | Đạt | 0,2647 | 0,4313 | 79,22% | **43,13% B2** | **21,78** |

Các quan sát chẩn đoán đáng chú ý trên `train438`:
1. **7/7 router vượt xa `B3` ngẫu nhiên** (`APGR` từ `0,7551` đến `0,7764`).
2. `R3_bge_knn20` dẫn đầu `APGR (0,7764)`, `CPT-50 (0,2174)` và `Acc @ 30% B2 (84,47%)`; trong khi `R7_cost_aware_r2` đạt `CPT-80` thấp nhất (`0,3887`).
3. `R6` Cascade giữ `APGR (0,7552)` gần tương đương `R3_bge_mlp_sigmoid (0,7551)` nhưng chịu phụ trội độ trễ cộng dồn **`+2,15 s`** trung bình tại $\tau = 0,5$ (`23,93 s` so với `21,78 s`).

### 6.3. Khung kết quả chọn mô hình trên `val` (`493` câu)

> **Quy ước nguồn dữ liệu & hình ảnh:** Mọi số liệu bảng và biểu đồ trong mục `6.3`–`6.4` được điền tự động từ `report/results/*.csv` (không chép tay). Mọi hình ảnh phải có caption mô tả đầy đủ, đơn vị trục rõ ràng (`%` cho Accuracy/PGR, `USD` cho Modeled Cost, `s` cho Latency) và font đọc được.

Bảng 6.2 giữ chỗ cho kết quả chọn cấu hình trên `val`.

**Bảng 6.2. Khung kết quả chọn mô hình trên val.** Accuracy bằng %, chi phí mô phỏng bằng USD; APGR, CPT-80 và ngưỡng không thứ nguyên; bảng không có trục.

| Hệ thống | Val Accuracy (%) | Val Modeled Cost (USD) | APGR (`val`) | CPT-80 (`val`) | Ngưỡng tối ưu $\tau^*$ |
|---|---:|---:|---:|---:|---:|
| `B0` Always-Local | không truy được | không truy được | — | — | — |
| `B1` Always-Flash | không truy được | không truy được | — | — | — |
| `B2` Always-Pro | không truy được | không truy được | — | — | — |
| `R2` TF-IDF + LR (AUC, không phải accuracy) | AUC local `0,643`; flash `0,537` (23 âm); Pro `0,462` (n=23) | `null` | `null` (chỉ 23 dòng đủ nhãn) | `null` (chỉ 23 dòng đủ nhãn) | `C=0,01` (chọn trên val; lạc quan) |
| `R3` Embedding (BGE-M3 / E5) | không truy được | `null` | không truy được | không truy được | không truy được |
| `R4` PhoBERT | không truy được | `null` | không truy được | không truy được | không truy được |
| `R5` LLM-as-Router | không truy được | không truy được | không truy được | không truy được | không truy được |
| `R6` Cascade / Hybrid | không truy được | không truy được | không truy được | không truy được | không truy được |
| `R7` Cost-Aware | không truy được | không truy được | không truy được | không truy được | không truy được |

Ghi chú: `report/results/val-router-20261226/manifest.json` xác nhận val có 475 assigned (trong 493 ID; 18 excluded), nhưng chỉ chẩn đoán cố định R1–R3, không phải KPI chính thức. `router_bounds.csv` cột `assigned_n,observed_n,skipped_n,lower_bound,upper_bound`: R1-rule 475/262/213/[0,4632; 0,9116], R1-tree 475/415/60/[0,5811; 0,7074], R2-binary 475/392/83/[0,5663; 0,7411], R2-multiclass 475/391/84/[0,5558; 0,7326], R3 475/401/74/[0,5811; 0,7368]. Đây là identification bounds, không phải CI. Kết quả TF-IDF AUC nêu trên đến từ phép đánh giá riêng ngày 31/12, không thể thay thế các cận accuracy; APGR/CPT và cost chỉ dựa trên 23 dòng đủ nhãn nên không diễn giải. PhoBERT AUC val (khác Accuracy) được báo riêng tại mục 7.3.

**Hình 6.1** trình bày cận accuracy của các router chẩn đoán cố định trên panel val. Trục hoành: cận accuracy, thang 0–100 theo cấu hình biểu đồ (`xlim_percent`, đơn vị %); trục tung: không truy được trong manifest/CSV.

![Cận accuracy router trên panel val](figures/val-router-evidence-20261226/accuracy_bounds.png)

*Panel val gồm 475 câu (kể cả 10 câu nhãn 3), không gồm 18 ID ngoài panel. Đây không phải khoảng tin cậy.
Hai cận ứng với mọi câu chưa quan sát đều sai hoặc đều đúng. Không thể dùng tỷ lệ chọn đúng tầng thay thế.*

**Hình 6.2** thể hiện tỷ lệ chọn tầng trên panel val. Trục hoành: tỷ lệ theo thang 0–100 trong nguồn biểu đồ; đơn vị: không truy được. Trục tung: không truy được trong manifest/CSV.

![Tỷ lệ chọn tầng trên panel val](figures/val-router-evidence-20261226/tier_rates.png)

*Trong 475 câu thuộc panel val, 10 câu nhãn 3 không có tầng đúng nên không tính vào tỷ lệ chọn tầng.
18 ID val nằm ngoài panel. Chọn đúng tầng không đồng nghĩa với độ chính xác của câu trả lời.*

### 6.4. Kết quả cận trên tập `test` đóng băng (`494` ID; đánh giá 1 lần duy nhất)

Bảng 6.3 giữ chỗ cho kết quả cuối trên `test`.

**Bảng 6.3. Khung kết quả trên test đóng băng.** Accuracy và CI bằng %, tỷ lệ so với B2 bằng %, chi phí mô phỏng bằng USD, độ trễ bằng giây (s); APGR/CPT-80 không thứ nguyên; bảng không có trục.

| Hệ thống (đã khóa từ `val`) | Test Accuracy (%, 95% CI) | % Acc so với B2 | Modeled Cost (USD) | % Cost so với B2 | Latency p50 (s) | APGR / CPT-80 |
|---|---:|---:|---:|---:|---:|---:|
| `B0` Always-Local | không truy được | không truy được | không truy được | `null` | không truy được | — |
| `B1` Always-Flash | không truy được | không truy được | không truy được | `null` | không truy được | — |
| `B2` Always-Pro | không truy được | không truy được | không truy được | `null` | không truy được | — |
| `B*` Oracle 3 tầng | không truy được | không truy được | không truy được | `null` | không truy được | — |
| Router tốt nhất (RQ1) | không truy được | không truy được | không truy được | `null` | không truy được | không truy được |
| Cascade tốt nhất (RQ2) | không truy được | không truy được | không truy được | `null` | không truy được | không truy được |
| Router + Chain C2/C2-mix (RQ3) | không truy được | không truy được | không truy được | `null` | không truy được | không truy được |

Nguồn: `report/results/heldout-bounds-20261226/test_router_bounds.csv` và `test_pairwise_bounds.csv`; manifest xác nhận 465 assigned + 29 excluded = 494 ID. Chỉ cận accuracy/so sánh cặp có thể báo; không có đủ số để điền point accuracy, cost/chi phí tương đối, latency hoặc chọn “tốt nhất”. Đây là lượt test-once, chỉ cận accuracy, không chạy lại.

**Hình 6.3** trình bày cận accuracy trên test đóng băng. Trục hoành: cận accuracy theo thang 0–100, đơn vị % theo manifest `xlim_percent`; trục tung: không truy được trong manifest/CSV.

![Cận accuracy trên test đóng băng](figures/heldout-bounds-20261226/accuracy_bounds.png)

*Hai cận giả định mọi câu chưa quan sát đều sai hoặc đều đúng. Đây không phải khoảng tin cậy.
Mỗi router: 465 câu test; 29 ID bị loại nằm ngoài mẫu số.  * R1_tree: router chính đã khóa.*

**Hình 6.4** cho biết độ phủ kết quả quan sát trên test. Trục hoành: tỷ lệ độ phủ theo thang 0–100 trong nguồn biểu đồ; đơn vị: không truy được. Trục tung: không truy được trong manifest/CSV.

![Độ phủ quan sát trên test đóng băng](figures/heldout-bounds-20261226/observed_coverage.png)

*Độ phủ cho biết tỷ lệ câu có kết quả quan sát, không phải tỷ lệ trả lời đúng. Không suy đoán kết quả bị thiếu.
Mỗi router: 465 câu test; 29 ID bị loại nằm ngoài mẫu số.  * R1_tree: router chính đã khóa.*

---

## Chương 7. Phân tích

### 7.1. Phân tích lỗi định tuyến (`eval/error_analysis.py`)

Khung phân tích lỗi đã hoàn tất và qua kiểm toán độc lập (`22/22` tests PASS, đóng đủ `EA-F01`–`EA-F04`), bao gồm:
- **Ma trận nhầm lẫn cố định `3 × 4`** (tầng dự đoán `0, 1, 2` × nhãn thật `0, 1, 2, 3`), tách riêng dòng chưa xác định (`unknown_excluded`) và tách riêng nhãn `3` (`unsolvable_label3`).
- **Tách hai loại lỗi bất đối xứng:** *under-route* (gửi câu khó xuống tầng rẻ → giảm chất lượng) và *over-route* (gửi câu dễ lên tầng đắt → lãng phí chi phí). Chi phí lãng phí được kẹp không âm `max(0, chosen - needed)` tránh triệt tiêu dấu, đồng thời xuất riêng chênh lệch có dấu `*_net_cost_delta_usd`.
- **Trích mẫu review thủ công tái lập (`sample_error_cases`):** chọn không hoàn lại `30` câu *under-route* và `20` câu *over-route* theo `seed=42`, gán mặc định `review_status = "not_reviewed"`.
- **Phân tích phi đơn điệu (`analyze_non_monotonicity`):** đo riêng 3 cặp (`local_ok_pro_wrong`, `local_ok_flash_wrong`, `flash_ok_pro_wrong`).

Kết quả cận định tuyến test (465 assigned, 29 excluded khỏi 494 ID; `report/results/heldout-bounds-20261226/manifest.json`) không cung cấp phân tích lỗi/đánh giá review 30/20 câu hoàn tất; các kết quả đó không truy được từ report/results hiện có. Chỉ cận accuracy một lần, không diễn giải thành point accuracy.

### 7.2. Năm nghiên cứu Ablation (`eval/ablation.py`)

Khung 5 thí nghiệm ablation đã hoàn tất và qua kiểm toán độc lập (`26/26` tests PASS, đóng đủ `A-F01`–`A-F05`):
1. **Kích thước tập huấn luyện (`run_train_size_ablation`):** trên val, AUC local lần lượt `0,5524 / 0,5928 / 0,6216 / 0,6347` theo mức `10% / 25% / 50% / 100%`; CI của mức 100% `[0,5840; 0,6832]`, APGR null (`report/results/val-ablation-20261226/ablation_train_size.csv`, cột `mean_auc_local,ci_low,ci_high,apgr`). Kết quả test không truy được.
2. **Đóng góp đặc trưng (`run_feature_ablation`):** AUC local `0,5651 / 0,5685 / 0,5714` cho `embedding only`, `embedding + 22 features`, `embedding + source`; CI delta chứa 0 (`report/results/val-ablation-20261226/ablation_features.csv`, cột `auc_local,delta_ci95_low,delta_ci95_high`). Test không truy được.
3. **Router 2 tầng so với 3 tầng (`run_tier_count_ablation`):** trên val, bỏ tầng local tránh `58/295/251/256/261` lượt cloud danh nghĩa theo R1-rule/R1-tree/R2-binary/R2-multiclass/R3; cost USD và cost savings đều null (`report/results/val-tier-20261226/paired.csv`, `cloud_calls_avoided,cost_usd,cost_savings_rate`). Đây không phải đo chi phí thực; kết quả test không truy được.
4. **Tổng quát hóa chéo nguồn — Leave-One-Source-Out (`run_loso_ablation`):** delta AUC LOSO trừ full theo math_vi/vigsm8k/vimathqa/vnhsge lần lượt `−0,0432/−0,0168/+0,0260/−0,1667`; CI đều chứa 0 (`report/results/val-ablation-20261226/ablation_loso.csv`, `delta_loso_minus_full.value,delta_loso_minus_full.ci95`). Test không truy được.
5. **Độ nhạy theo giá Pro (`run_price_sensitivity_ablation`):** mô phỏng khi giá Pro giảm còn `50%` (`0,5×`) và `25%` (`0,25×`) để đo sự dịch chuyển ngưỡng tối ưu $\tau^*$ — `không truy được` / `không truy được`.

### 7.3. Phân tích Prompt Chaining, Semantic Cache và Cascade Latency

- **Prompt chaining trên panel 22 câu khó của val:** bảng adjudicated ghi C0 đúng `13/19`, C1 `10/19`, C2 `14/20`, C2-mix `8/16`; đây là tỷ lệ trong số câu chấm được, không phải mẫu số 22 đầy đủ. Có `31` verdict do AI (Claude) xét tay, chưa có người duyệt. Cặp với C0 lần lượt C1 `+0/−3` (n=19), C2 `+2/−2` (n=19), C2-mix `+1/−3` (n=15); mẫu nhỏ và không cho bằng chứng chain tăng accuracy. Lỗi/timeout không tính là sai, còn 3 câu không chấm cần duyệt gold. Nguồn: `docs/2026-12-30/reports/chain-val-c0-c2.md` và `report/results/chain-val-live-20261230-adjudicated/summary.csv`.
- **Latency chain:** record cho chain có thời gian chờ hạn mức `rpm: 1`, vì vậy latency quan sát bị nhiễm thời gian chờ và không phải latency thuần của chain; không dùng để kết luận p50/p95 vận hành. Nguồn: `docs/2026-12-30/reports/chain-val-c0-c2.md`; CSV `report/results/chain-val-live-20261230-adjudicated/summary.csv` cũng mang cảnh báo này.
- **BGE-M3 semantic cache:** trên 93 cặp đổi số, cosine similarity median `0,9795`; khi bỏ number guard, false-hit rate tại θ=0,95 là `83,9%`. Đây là lý do giữ `require_same_numbers=True`, không phải bằng chứng hiệu quả cache an toàn sau guard. Embedding CPU batch 1 (n=30) p50/p95 `136,5/226,4 ms`; lookup hit/miss (20 lần mỗi loại, θ=0,95) p50 lần lượt `0,035/0,037 ms`. Chọn θ cho paraphrase vẫn thiếu vì chưa có cặp paraphrase trong artifact; không suy ra tỷ lệ hit thực tế. Nguồn: `report/results/cache-bge-m3-20261230/embedding_and_false_hit.json` và `report/results/cache-bge-m3-20261230/report.json`.
- **Cập nhật ngưỡng cache (31/12):** phép thử 3.000 cặp train/val khác group nhưng cùng bộ số cho θ=0,80: 23 cặp vượt ngưỡng, nhận diện 75/77 paraphrase; θ=0,90: 5 cặp, 53/77; θ=0,95: 5 cặp, 28/77. Giữ mặc định θ=0,95 thay cho θ=0,8 tự chọn; các cặp vượt ngưỡng gồm cặp câu trùng và vẫn có cặp khác đáp án, nên còn rủi ro false hit. 100 paraphrase do Groq flash sinh, chưa được người duyệt; 77 giữ nguyên bộ số. Number guard chặn 93/93 cặp đổi số, nên chúng không ràng buộc lựa chọn θ. CPU embedding p50/p95 `137/226 ms` (không đạt mục tiêu <50 ms), lookup xấp xỉ `0,04 ms`. Nguồn cập nhật: `docs/2026-12-31/reports/cache-theta-tfidf.md`, mục Cache, và `report/results/cache-bge-m3-20261230/{same_numbers_hard_negatives.json,theta_sweep.json}`. Các số cũ phía trên là phép đo riêng trước đó, không gộp mẫu.
- **TF-IDF + Logistic Regression (31/12):** trên 724 nhãn train diagnostic và val 480, AUC local `0,643`, flash `0,537` (23 mẫu âm), Pro `0,462` (n=23); `C=0,01` được chọn trên val nên ước lượng lạc quan. APGR/CPT chỉ có 23 dòng đủ nhãn và cost `null`; không so trực tiếp AUC với accuracy/bounds. Nguồn: `docs/2026-12-31/reports/cache-theta-tfidf.md`, mục TF-IDF; artifact `report/results/tfidf-router-val-20261231/`.
- **Lỗi định tuyến 2 so với 3 tầng (31/12):** trong 475 ID val tại τ=0,43, 3 tầng có under `128`, over `42`, đúng `295`; 2 tầng có under `11`, over `6`, đúng `448`; 10 nhãn 3 giữ unknown. Chi phí và độ nhạy giá `null` vì record val thiếu token; đây là panel val chẩn đoán, không phải kết luận test hay hóa đơn. Nguồn: `docs/2026-12-31/reports/cache-theta-tfidf.md`, mục Loại lỗi; artifact `report/results/error-tiers-val-20261231/`.
- **Cascade lai:** trên 475 ID val, pure cascade đạt accuracy-known/lower-bound `0,9789` vì dùng gold làm verifier hoàn hảo; đây chỉ là cận trên, không đại diện cascade khả thi. Router và hybrid tại ngưỡng `0,43` (chọn in-sample) cùng có lower/upper bound `0,6211/0,7095`; 42 dòng unknown; cost và latency đều null do thiếu telemetry theo tầng. Nguồn: `report/results/hybrid-cascade-val-20261230/summary.json`.
- **PhoBERT int8:** Kaggle CPU, n=493, batch 1 có tokenizer: int8 p50/p95 `75,28/148,78 ms`, fp32 `125,59/235,66 ms`; AUC local trên 480 dòng có nhãn giảm `0,7087→0,6869`, flash `0,6208→0,6644` (23 mẫu âm), pro `0,6769→0,7077` (n=23). Chênh lệch flash/pro nhiễu do cỡ mẫu nhỏ; đây là một checkpoint fold0, không khẳng định chất lượng tổng quát. Nguồn: `report/results/phobert-int8-val-20261227/latency_kaggle_cpu_with_tokenizer.json`, `report/results/phobert-int8-val-20261227/int8_vs_fp32_auc.json`.
- **XLM-RoBERTa so với PhoBERT:** AUC val local `0,7062` vs `0,7053` (n=480), flash `0,6085` vs `0,6577` (n=261), pro `0,7154` vs `0,5923` (n=23). CI của chênh lệch ở cả ba tầng đều chứa 0 (`[-0,0174;0,0192]`, `[-0,1232;0,0212]`, `[-0,0538;0,3040]`), nên chưa có khác biệt chắc chắn; pro đặc biệt ít mẫu. Nguồn: `report/results/xlmr-val-20261230/auc_compare.json`.
- **Proxy/demo:** smoke demo thực hiện 5 request, 1 local/4 pro, cache hit 1; tổng chi phí mô hình hóa `0,0017 USD`, p50/p95 `60,5/169 s` nhưng latency gồm chờ rpm 1. `hint` chưa được bấm, auto chưa cấu hình router nên luôn Pro; UI chưa báo lỗi timeout rõ. Smoke proxy có 2 request HTTP 200 ở local; khi bật router PhoBERT, exact cache hit trả 0 ms, nhưng một câu khó bị định tuyến local rồi trả 502; chưa điều tra nguyên nhân. Đây là smoke test, không phải benchmark. Nguồn: `docs/2026-12-30/reports/gradio-demo-smoke.md`, `docs/2026-12-30/reports/proxy-curl-sdk-smoke.md`, `docs/2026-12-30/reports/proxy-router-smoke.md`.

**Đề xuất cấu hình chain cho proxy (độ chắc chắn: thấp).** Giữ `C0` làm mặc định an toàn/đường cơ sở vì panel hiện tại không chứng minh chain tăng accuracy. Chỉ cho phép `C2` như lựa chọn thử nghiệm opt-in cho câu khó, có timeout/fallback và log từng bước; chưa bật `C2-mix` mặc định vì nhiều lỗi/timeout quan sát hơn và bằng chứng accuracy yếu. Đây là đề xuất thận trọng dựa trên val nhỏ, chưa phải quyết định tối ưu hay kết luận chất lượng. Trước khi đổi default cần chấm mù do người độc lập, xử lý 3 câu gold chưa rõ, rồi đo latency thuần không gồm hàng đợi rpm; không dùng test đã chạm làm lại.

---

### 7.4. Thảo luận: bằng chứng hiện có cho phép kết luận đến đâu?

**Tách tính khả thi với hiệu quả cuối cùng.** Các kết quả `train419` và `train438` ở mục 3.3 và 6.2 cho phép thảo luận về tiềm năng tận dụng tính bổ trợ giữa các tầng, nhưng không phải ước lượng không chệch cho người dùng mới. Oracle là đường biên biết trước kết quả từng tầng, không phải một router có thể triển khai nguyên trạng. Vì vậy, mức tiết kiệm Oracle không được chuyển thành mức tiết kiệm đã đạt của hệ thống; mức chất lượng, chi phí và độ trễ của cấu hình được chọn trên `val` vẫn là `không truy được`, và kết quả tổng quát hóa trên `test` là `không truy được`. Nguồn: các mốc chẩn đoán được giữ nguyên tại mục 3.3, 6.2; quy trình chọn cấu hình trong `docs/templates/notes/methods.md`, mục 7.2.

**Quota là ràng buộc thực nghiệm, không phải kết quả chất lượng.** Ngân sách vận hành được giao cho báo cáo là **Groq Free 100 request/24h** (nguồn: brief `AP8007`); nhật ký repo xác nhận bộ đếm trên cửa sổ thực tế có trần 100 request, không chứng minh đây là hạn mức chung của mọi tài khoản/model Groq (nguồn: `docs/2026-12-22/reports/0845-cascade-unblock-prep.md`, các mốc 08:50 và 09:37). Quota hữu hạn làm việc thu đủ response, thử nhiều cấu hình và lặp lại phép đo cạnh tranh cùng một ngân sách; không thể quy đổi máy móc thành 100 câu hỏi hoàn chỉnh mỗi ngày vì một câu có thể cần nhiều lần gọi cloud. `configs/models.yaml` quy định không tự chuyển sang model hoặc gói trả phí dự phòng. Khi trình bày tốc độ thu nhãn cần ghi rõ cửa sổ quota, số request và số câu có nhãn riêng; thời hạn làm mới bằng chứng Free-plan không được đồng nhất với chu kỳ reset quota.

**Thiếu nhãn không đồng nghĩa chưa từng xử lý held-out.** Bản nháp giữ nguyên các bảng lịch sử ngày 13/12; chúng không phải ảnh chụp tiến độ mới nhất. Báo cáo ngày 22/12 ghi nhận đã xử lý một phần held-out nhưng vẫn còn `unknown`, phần test chưa hoàn tất và các đề xuất chấm lại chưa được áp dụng. Vì vậy, không sử dụng số câu đã đi qua collector như số mẫu đã có đủ nhãn hay số mẫu đã benchmark; cũng không suy ra đã có ma trận kết quả đầy đủ của cả ba tầng từ dữ liệu cascade có tầng bỏ qua. Trong phạm vi bổ sung này chưa kiểm lại ledger, chưa công bố số nhãn hiện hành và chưa điền bảng kết quả mới. Nguồn: `docs/2026-12-22/reports/0845-cascade-unblock-prep.md`, các mốc 09:50, 10:15 và 10:55; định nghĩa nhãn tại mục 3.2.

### 7.5. Mối đe dọa đối với tính hợp lệ

1. **Tính hợp lệ của phép đo nhãn.** `strict-output-v3` đo tính đúng của đáp án trích xuất, không tự chứng nhận mọi bước suy luận hay chất lượng sư phạm. Nhật ký rà `unknown` cho thấy có đề xuất phân xử bổ sung, nhưng đề xuất còn `not_reviewed` không phải gold đã xác minh. Phải tách lỗi định dạng, response rỗng và lỗi hạ tầng khỏi câu trả lời sai; không đổi `unknown` thành nhãn 3. Luật chấm được viết sau khi xem lỗi `val` cũng là một lựa chọn phụ thuộc dữ liệu, cần được kiểm độc lập và đóng băng trước đánh giá cuối. Nguồn: `src/answer_extract.py`; `docs/2026-12-22/reports/0845-cascade-unblock-prep.md`, các mốc 09:50 và 10:15.
2. **Thiên lệch tự chấm cùng họ model.** LLM-judge có thể ưu ái văn phong hoặc cách lập luận quen thuộc của họ model sinh lời giải; đồng thuận giữa các model cùng họ không mặc nhiên là bằng chứng độc lập. Đây là rủi ro đã được ghi trong `eval/chain_eval.py`, hằng `SAME_FAMILY_BIAS_NOTE`, không phải mức thiên lệch đã đo trong đề tài. Cần chấm mù độc lập bởi con người và đối chiếu theo từng chiều rubric trước khi tuyên bố chất lượng gia sư; mức đồng thuận thực nghiệm vẫn là `không truy được`.
3. **Cỡ mẫu, mất cân bằng và thiếu dữ liệu có chọn lọc.** Các tập chẩn đoán chỉ là những mốc `train` hữu hạn, còn các lớp khó ít ở mốc lịch sử tại mục 8.2. Nếu chỉ báo cáo trên câu chấm được, việc loại `unknown` có thể làm thay đổi độ khó của mẫu đánh giá; cần công bố cả độ phủ và mẫu số đã chấm. Câu cùng `group_id` không nên được coi là các quan sát hoàn toàn độc lập khi diễn giải độ bất định. Hàm `bootstrap_ci` hiện có là bootstrap theo các giá trị đầu vào; sự tồn tại của hàm không chứng minh đã có CI theo cụm. Khoảng tin cậy và đánh giá độ nhạy theo nhóm trên kết quả cuối: `không truy được`. Nguồn: `eval/benchmark_live.py` (`bootstrap_ci`), `eval/error_analysis.py`, mục 3.3 và 6.2.
4. **Rò rỉ nhóm và lựa chọn cấu hình.** Cơ chế chặn ba lớp gồm: (i) gom trùng/xung đột trước split, giữ nguyên nhóm và dùng GroupKFold; (ii) cách ly nhãn held-out khỏi phát triển trên train, chọn cấu hình trên val rồi mới đánh giá test có xác nhận; (iii) chỉ dùng `question` làm đầu vào router và fit tiền xử lý trong fold train. Nguồn: `src/data_quality.py` (kiểm tra group leakage), `docs/templates/notes/methods.md`, mục 7.1; `eval/benchmark_live.py` (`_guard_split`). Các lớp này giảm rò rỉ theo nhóm đã nhận diện, không chứng minh loại hết các bài tương đương ngữ nghĩa chưa gom nhóm hoặc dữ liệu tiền huấn luyện của model. Cờ xác nhận là chốt thao tác, không tự chứng minh test chưa từng được xem; nhật ký held-out ngày 22/12 cần được đối soát trước nghiệm thu test-once, không được đọc câu “0 val/test” của chẩn đoán lịch sử như cam kết toàn dự án đến hiện tại.
5. **Tính hợp lệ ngoại suy và vận hành.** Các nguồn văn bản Toán tiếng Việt tại mục 3.1 không đại diện mặc nhiên cho truy vấn học sinh, ảnh đề hay tương tác nhiều lượt. Benchmark cache offline tại mục 7.3 chỉ đo thành phần tra cứu; không phải độ trễ đầu cuối, tỷ lệ cache hit thực hay hiệu quả học tập. Chi phí mô phỏng theo token và bảng giá không phải hóa đơn, còn phát lại log không tái tạo đầy đủ hàng đợi, mạng, hạn mức và trạng thái cache khi triển khai. Nguồn: `configs/models.yaml`, `eval/benchmark_live.py` (`compare_sim_vs_live`), `proxy/pipeline.py`; đối chiếu mô phỏng–live vẫn là `không truy được`.

---

## Chương 8. Kết luận và Hướng phát triển

### 8.1. Tóm lược

Đề tài đã xây dựng dữ liệu V2 (`2.995` câu / `2.932` nhóm), các router, chain, cache, proxy/demo và khung đánh giá. Các kết quả mới được tổng hợp ở đây vẫn là chẩn đoán val: TF-IDF AUC `0,643/0,537/0,462` (local/flash/Pro); cache θ=`0,95` nhận ra 28/77 paraphrase cùng bộ số; lỗi 3 tầng có 128 under/42 over so với 2 tầng 11/6 trên 475 ID. Các panel và mẫu số khác nhau; cấu hình `C=0,01` chọn trên val, số mẫu Pro nhỏ và review paraphrase chưa có người duyệt. Test 494 ID gồm 465 assigned/29 excluded và hiện chỉ có cận accuracy, không có point accuracy đầy đủ hay cost; không đưa kết luận tổng quát về chất lượng/tiết kiệm chi phí.

### 8.2. Hạn chế hiện tại

1. **Độ phủ và khả năng kết luận:** các số nhãn `698/2.995` ở dưới là mốc lịch sử 13/12, không phải tiến độ hiện hành. Các phép đo mới vẫn có giới hạn: TF-IDF Pro n=23, cache paraphrase chưa được người duyệt, và test chỉ có cận accuracy sau test-once.
2. **Gắn nhãn đơn lượt (`temperature = 0`):** chưa thực hiện kiểm định độ ổn định nhãn qua nhiều lần sinh lặp lại (`k > 1`).
3. **Kế toán chi phí và phần cứng:** chi phí USD là `modeled_non_billed` theo bảng giá công khai; chi phí hóa đơn thực và điện năng/phần cứng local vẫn là `unknown`.
4. **Phạm vi dữ liệu:** hệ thống hiện chỉ xử lý đề Toán thuần văn bản/LaTeX, chưa hỗ trợ hình vẽ hình học hoặc ảnh chụp đề bài.

Các con số ở điểm 1 là **mốc lịch sử 13/12**, không phải tổng nhãn hiện hành; nguồn đối chiếu tiến độ mới hơn là `docs/2026-12-22/reports/0845-cascade-unblock-prep.md`. Một số ô benchmark vẫn `không truy được`/`null`; tập được chọn để review không đồng nghĩa tập đã được review độc lập (nguồn: `eval/error_analysis.py`, mặc định `not_reviewed`).

Ngoài giới hạn độ phủ, ngân sách Groq Free và trạng thái `unknown` hạn chế khả năng đo lặp tính ổn định. Đối với chất lượng lời giải, rủi ro cùng họ model chấm nhau chưa được định lượng; với vận hành, chưa thể lấy chi phí mô phỏng hoặc độ trễ tra cứu cache làm bằng chứng tiết kiệm hóa đơn hay giảm độ trễ đầu cuối. Các giới hạn này là điều kiện diễn giải kết quả, không phải lý do để điền kết quả ước đoán (nguồn: mục 7.4–7.5; `configs/models.yaml`; `eval/chain_eval.py`, `SAME_FAMILY_BIAS_NOTE`; `eval/benchmark_live.py`, `compare_sim_vs_live`).

### 8.3. Hướng phát triển

#### Hạn chế và Hướng phát triển

- **Cascade và PhoBERT:** còn 28 ID cascade chưa kết luận; cần giữ `unknown` đến khi có bằng chứng review, không tự gán nhãn 3 (`docs/2026-12-27/reports/AP12005b-remaining-and-limitations.md`, mục “Hạn chế / Hướng phát triển”; trạng thái cascade tại `docs/templates/progress.md`). AUC PhoBERT Pro trên val chỉ có n=23, CI95 rộng [0,3333; 0,8445]; checkpoint được chọn theo val và chỉ có một seed, nên chưa đủ căn cứ khái quát hóa hoặc so sánh chắc chắn (`report/results/phobert-val-20261227/auc_val.csv`, `report/results/phobert-val-20261227/manifest.json`; `docs/2026-12-27/reports/AP12007.md`). Hướng tiếp theo là đánh giá nhiều seed và bổ sung dữ liệu hợp lệ cho tầng Pro, không tái sử dụng test.
- **Đánh giá test và hard set:** test đã dùng một lần và hiện chỉ có cận accuracy, không có point estimate/metric đầy đủ; không chạy test lại (`docs/2026-12-27/reports/AP12007.md`). Hard set val hiện chỉ có 23 câu nhãn 2/3, thấp hơn mục tiêu 200–300; cần chốt định nghĩa trước khi mở rộng từ val, giữ riêng 23 câu khó nhất, và không bổ sung bằng test (`docs/2026-12-27/reports/AP12005b-remaining-and-limitations.md`).
- **Non-monotonic cascade:** trên val, số quan sát bằng 0 do thiết kế cascade chỉ gọi tầng trên khi tầng dưới sai, không chứng minh tính đơn điệu. Tập train chẩn đoán 724 mẫu ghi nhận local đúng–flash sai 7/724, local đúng–pro sai 4/724, flash đúng–pro sai 3/724; chỉ nên diễn giải trong phạm vi mẫu này (`docs/templates/progress.md`, mục AP12001/AP12006; `report/results/nonmonotonic-val-20261227/` và artifact phân tích train được dẫn tại progress).
- **Tài nguyên và nguồn chưa truy được:** chi phí USD là `null`/chưa xác minh; tiến độ còn phụ thuộc quota Groq Free và cấp phát GPU Kaggle, đã có thời gian chờ GPU (`docs/2026-12-27/reports/AP12005b-remaining-and-limitations.md`). Một số claim lịch sử về train419/train438, cache, quota, chain và error/review không truy được từ các result files hiện có; cần bổ sung nguồn gốc/đường dẫn có thể kiểm chứng hoặc bỏ khỏi kết luận, không điền ước đoán (`docs/2026-12-27/reports/AP12007.md`).

- **Hoàn tất nghiệm thu 1 lần trên `test`:** hoàn thành phủ nhãn `val`/`test`, tinh chỉnh siêu tham số và huấn luyện trọng số PhoBERT thực trên Kaggle, chọn cấu hình duy nhất trên `val` rồi đánh giá `test` đúng một lần với bootstrap 95% CI.
- **Học trực tuyến từ phản hồi học sinh:** tận dụng bảng `feedback` trong SQLite của `proxy/store.py` để cập nhật định kỳ trọng số router khi phân phối câu hỏi thực tế thay đổi.
- **Mở rộng đa phương thức và kiểm tra tương đương biểu thức:** tích hợp nhận dạng ảnh/hình học (VLM) và nâng cấp number guard của cache sang đối chiếu cấu trúc biểu thức (AST) để chặn cả trường hợp đổi phép tính nhưng giữ nguyên con số.

**Thứ tự ưu tiên và điều kiện kiểm chứng đề xuất:**

1. **Đối soát nhãn và lịch sử truy cập trước khi nghiệm thu.** Lập bảng theo split phân biệt câu có đủ nhãn, response slots, tầng bỏ qua, `unknown` và mẫu đã review; giữ ID/hash và quyết định phân xử đã được duyệt. Đóng băng phiên bản bộ chấm, dữ liệu, prompt và cấu hình được chọn trên `val`; đối soát các lần xử lý test đã có trước khi xác nhận điều kiện “một lần” cho benchmark cuối. Chưa tự chạy thêm collector hay benchmark trong bước viết báo cáo. Nguồn cho yêu cầu này: `AGENTS.md`, phần dữ liệu; `docs/2026-12-22/reports/0845-cascade-unblock-prep.md`; `docs/templates/notes/methods.md`, mục 7.2. Kết quả chọn cấu hình: `không truy được`; kết quả cuối: `không truy được`.
2. **Đánh giá độc lập chất lượng và độ ổn định.** Chấm mù lời giải với rubric của `eval/chain_eval.py`, báo riêng số mẫu được chọn và số mẫu thực sự đã chấm; ưu tiên kiểm các câu khó và bất đồng. Khi có ngân sách được duyệt, đo lặp trên tập cố định để phân biệt thay đổi do model sinh với sai số router. Báo cáo đồng thuận, độ phủ và độ nhạy theo nhóm thay vì chỉ một điểm trung bình; các kết quả chưa có giữ `không truy được`. Đây là kế hoạch kiểm chứng, không phải tuyên bố đã có đánh giá con người.
3. **Đối chiếu mô phỏng với triển khai.** Dùng `compare_sim_vs_live` trong `eval/benchmark_live.py` trên cùng cấu hình và tập câu đủ điều kiện; ghi rõ cold/warm cache, token/usage thiếu và điều kiện mạng/phần cứng. Báo riêng độ trễ đầu cuối, thời gian tra cứu và chi phí mô phỏng; hóa đơn thực tiếp tục là `unknown` nếu chưa có bằng chứng. Chênh lệch mô phỏng–live: `không truy được`. Chỉ lên lịch trong quota được xác nhận, không tự nới ngân sách hoặc đổi tầng model (nguồn: `configs/models.yaml`).
4. **Mở rộng sau khi có đường cơ sở đã chốt.** Với phản hồi người dùng và dữ liệu đa phương thức, tạo phiên bản dữ liệu/nhóm mới, kiểm lại rò rỉ và đánh giá trên tập độc lập thay vì cập nhật ngầm vào test đã dùng. Phản hồi lưu ở `proxy/store.py` là tín hiệu để rà soát, không tự trở thành gold; kiểm cấu trúc biểu thức cho cache là hướng nghiên cứu, chưa phải bảo đảm an toàn hiện có (nguồn: `AGENTS.md`, quy tắc correction theo bằng chứng; `src/cache.py`).

---

## Phụ lục

### Phụ lục A. Tóm tắt 4 mẫu Prompt tiếng Việt (`src/chains/prompts/`)

Bảng A.1 liệt kê các mẫu prompt được nhắc tại mục 5.3.

**Bảng A.1. Vai trò bốn mẫu prompt tiếng Việt.** Bảng định tính, không có trục hay đơn vị đo.

| Mẫu prompt | Tệp nguồn | Vai trò trong chuỗi `C0–C3` |
|---|---|---|
| Phân tích bài toán | `src/chains/prompts/analyze.txt` | Xác định dạng toán, dữ kiện, ẩn số và hướng giải đề xuất (bước 1 của C1/C2/C2-mix). |
| Giải chi tiết | `src/chains/prompts/solve.txt` | Trình bày lời giải từng bước bằng tiếng Việt, xuất đáp án cuối theo định dạng chuẩn hóa. |
| Kiểm tra lời giải | `src/chains/prompts/verify.txt` | Rà soát sai sót đại số, điều kiện xác định và đối chiếu đáp án (bước 3 của C2/C2-mix; kích hoạt retry nếu phát hiện lỗi). |
| Gia sư gợi ý | `src/chains/prompts/tutor.txt` | Gợi ý từng bước tư duy cho học sinh ở chế độ `hint` mà không tiết lộ đáp án cuối. |

### Phụ lục B. Bảng tóm tắt siêu tham số các Router (`R1–R7`)

Bảng B.1 tổng hợp cấu hình các họ router tại mục 5.2.

**Bảng B.1. Đặc trưng và siêu tham số router.** Số láng giềng, epoch và batch size là số đếm; ngưỡng và hệ số không thứ nguyên; bảng không có trục.

| Router | Đặc trưng đầu vào | Tham số mặc định / phạm vi tìm kiếm trên `val` |
|---|---|---|
| `R1` Rules / Tree | 22 đặc trưng câu hỏi | Luật cố định v1; Decision Tree `max_depth=4`, `seed=42` |
| `R2` TF-IDF | TF-IDF word/char + 22 features | `C ∈ {0.1, 1.0, 10.0}`, `class_weight`, `use_pyvi ∈ {False, True}`, `binary` vs `multiclass` |
| `R3` Embedding | `BAAI/bge-m3` / `multilingual-e5-base` (+22 features) | `LogReg`, `MLP`, `kNN (k=20)`, calibration `none / sigmoid / isotonic` |
| `R4` PhoBERT | Tokenized `question` (`vinai/phobert-base-v2`) | Learning rate, epochs, batch size chọn trên `val` (Kaggle GPU) — `không truy được` |
| `R5` LLM-as-Router | `question` + 6 few-shot `train` | `temperature=0`, parser JSON nghiêm ngặt, fallback `Pro` |
| `R6` Cascade | Xác suất tầng + đáp án trung gian | Lưới $(\tau_{\text{skip}}, \tau_{\text{local}}, \tau_{\text{flash}}) \in [0, 1]$ trên `val` |
| `R7` Cost-Aware | Xác suất 3 tầng + chi phí chuẩn hóa | Hệ số phạt chi phí $\lambda$ và ngưỡng ràng buộc chọn trên `val` |

### Phụ lục C. Lệnh tái tạo kiểm chứng offline

```bash
# Kiểm thử nhanh 17 suites lõi của khung Tuần 3–8 (0 gọi API thật, 0 dữ liệu val/test;
# lưu ý: toàn repo hiện có 80 file tests/test_*.py, lệnh dưới đây chỉ chạy 17 suites lõi)
.venv/bin/python -m pytest -q \
  tests/test_repo_readiness.py tests/test_error_analysis.py tests/test_ablation.py \
  tests/test_run_chains.py tests/test_phobert_router.py tests/test_llm_router.py \
  tests/test_demo_app.py tests/test_benchmark_live.py tests/test_proxy_pipeline.py \
  tests/test_proxy_app.py tests/test_collection_local_recovery.py \
  tests/test_worker_orchestrator.py tests/test_chains.py tests/test_cache.py \
  tests/test_cascade_router.py tests/test_threshold_router.py \
  tests/test_eda_and_baselines_diagnostic.py

# Kiểm tra offline quy trình xuất cascade và đánh giá held-out (không gọi API thật)
.venv/bin/python scripts/export_eval_cascade.py --dry-run
.venv/bin/python scripts/run_heldout_eval.py --mode check

# Kiểm tra vệ sinh repo, quét secret và kiểm đếm placeholder báo cáo (read-only)
.venv/bin/python -m scripts.check_repo_readiness --json
```


## Tài liệu tham khảo

Các mục dưới đây chỉ sử dụng nguồn đã có trong `docs/templates/notes/`; URL được chép từ notes, chưa kiểm truy cập mạng trong đợt rà này.

[1] Ong et al. (2024). *RouteLLM: Learning to Route LLMs with Preference Data*. arXiv:2406.18665. https://arxiv.org/abs/2406.18665. Nguồn đối chiếu: `docs/templates/notes/related_work.md`, mục Sources.

[2] Chen, Zaharia và Zou (2024). *FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance*. Transactions on Machine Learning Research. https://lchen001.github.io/papers/2024_FrugalGPT_TMLR.pdf; arXiv:2305.05176, https://arxiv.org/abs/2305.05176. Nguồn đối chiếu: `docs/templates/notes/related_work.md`, mục Sources.

[3] Nlp-project (2026). *Ghi chú phương pháp định tuyến ba tầng, mô phỏng và đánh giá hệ thống*. Tài liệu nội bộ: [methods.md](../docs/templates/notes/methods.md), các mục 6.3–6.4, 8.1 và 8.5. Không thay thế tài liệu nghiên cứu sơ cấp.

[4] Nlp-project (2026). *Nguồn và provenance: snapshot ngày 29/11/2026*. Tài liệu nội bộ: [source-provenance.md](../docs/templates/notes/source-provenance.md), mục Bằng chứng theo nguồn. Không xác nhận lại dữ liệu từng dòng hoặc quyền phát hành.
