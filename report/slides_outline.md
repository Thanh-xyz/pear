# Gia sư Toán tiếng Việt có cần gọi Pro cho mọi câu hỏi?

**Kịch bản bảo vệ · 16 slide · 15 phút · Tuần 8, ngày 3 và 6–7**

Mốc số liệu ngày 13/12/2026, sau chunk 66. Các số trên `train419` và `train438` thuộc hai đợt chẩn đoán riêng. Mốc 512 nhãn chỉ mô tả tiến độ thu thập. Khi dựng slide, giữ tên tập và mẫu số cạnh mỗi con số. Mọi số liệu bảng/hình khi có kết quả held-out phải lấy tự động từ `report/results/*.csv` (không chép tay); mọi hình phải có caption, đơn vị trục rõ ràng (`%`, `USD`, `s`) và font đọc được. Các ô `[PENDING_VAL_RESULT]` và `[PENDING_TEST_RESULT]` chờ kết quả đã kiểm chứng. Khi trình bày bản hiện tại, nói “chưa đo” ở những ô này.

## Phân bổ thời gian

| Slide | Tên slide | Thời lượng | Đồng hồ | Mục tiêu truyền đạt | Hình hoặc bảng cần chèn |
|---:|---|---:|---|---|---|
| 1 | Trang bìa và thông điệp chính | 00:30 | 00:00–00:30 | Đặt câu hỏi về lựa chọn mô hình | Hai đề bài, một gia sư |
| 2 | Chi phí và thời gian chờ | 01:00 | 00:30–01:30 | Xác định mốc so sánh và ba tiêu chí | Bảng Local, Flash, Pro trên `train419` |
| 3 | Router, Prompt Chaining và Math-Safe Cache | 01:00 | 01:30–02:30 | Theo dõi đường đi của một yêu cầu | Sơ đồ luồng Mermaid |
| 4 | Dữ liệu V2 và nhóm bài | 01:00 | 02:30–03:30 | Phân biệt số câu, số nhóm và số nhãn | Hai thanh phân bố theo nguồn và tập |
| 5 | Nhãn và giới hạn của Oracle | 01:00 | 03:30–04:30 | Giải thích cách chấm và tiềm năng tiết kiệm | Bảng nhãn, đối chiếu Oracle với Pro |
| 6 | Bảy router và ba lớp chống rò rỉ | 01:00 | 04:30–05:30 | Phân biệt dự đoán, chuyển tầng và tối ưu chi phí | Sơ đồ R1–R7 và các bước chia tập |
| 7 | Pareto, APGR và CPT | 01:00 | 05:30–06:30 | Đọc kết quả theo ngân sách | Đường Pareto trên `train438` |
| 8 | Prompt Chaining cho câu khó | 01:00 | 06:30–07:30 | Giải thích cách kiểm tra và sửa lời giải | Chuỗi C2-mix và nhánh Tutor |
| 9 | Math-Safe Semantic Cache | 00:45 | 07:30–08:15 | Cho thấy rủi ro khi đề đổi số | Hai phép cộng và số đo tra cứu |
| 10 | Proxy FastAPI và SQLite | 00:45 | 08:15–09:00 | Giải thích API và cách ghi nhận từng yêu cầu | Sơ đồ hệ thống và trường `x_router` |
| 11 | Demo Gradio ba tab | 01:30 | 09:00–10:30 | Theo dõi một câu lặp và một lần so sánh | Giao diện hoặc video 90 giây |
| 12 | Kết quả chính trên test đóng băng | 01:00 | 10:30–11:30 | Chốt cách kiểm chứng mục tiêu | Bảng kết quả và khoảng tin cậy |
| 13 | Chọn sai tầng và tính phi đơn điệu | 01:00 | 11:30–12:30 | Phân biệt lỗi chất lượng với chi phí tăng | Ma trận 3 × 4 và tỷ lệ theo nguồn |
| 14 | Năm thí nghiệm ablation | 01:00 | 12:30–13:30 | Tách đóng góp từng yếu tố | Bảng năm phép đối chiếu |
| 15 | Hạn chế, kết luận và hướng phát triển | 01:00 | 13:30–14:30 | Xác định điều đã biết và điều còn phải đo | Hai cột bằng chứng và câu hỏi mở |
| 16 | Cảm ơn và Q&A | 00:30 | 14:30–15:00 | Khép lại và mời phản biện | Ba tiêu chí và câu hỏi mở |
| | **Tổng** | **15:00** | **900 giây** | **Đã gồm demo và lời mời Q&A** | Phần trả lời diễn ra sau phút 15 |

## Kịch bản từng slide

### Slide 1 — Trang bìa và thông điệp chính · 00:30

**Nội dung trên slide**

- Gia sư Toán tiếng Việt có cần gọi Pro cho mọi câu hỏi?
- Chọn mô hình theo đề bài, kiểm tra thêm khi cần.
- Đánh giá bằng độ chính xác, chi phí và thời gian chờ.

**Trực quan/Biểu đồ**

Đặt hai đề mẫu `48 ÷ 6 + 3 × 5` và `√(2x + 3) = x` cạnh nhau. Dành chân trang cho tên nhóm, môn học và người trình bày.

**Ghi chú người nói (Speaker Notes)**

“Ở đề bên trái, học sinh chỉ cần nhớ thứ tự phép tính. Ở đề bên phải, sau khi bình phương còn phải kiểm tra nghiệm ngoại lai. Liệu hai lượt hỏi có cần cùng một mô hình và cùng số bước xử lý? Nhóm em thử trả lời bằng cách đo cả độ đúng lẫn cái giá của mỗi lượt giải.”

### Slide 2 — Chi phí và thời gian chờ · 01:00

**Nội dung trên slide**

- Luôn gọi Pro khiến mọi câu đều phát sinh chi phí suy luận của Pro.
- Câu hỏi nghiên cứu là khi nào có thể chọn tầng rẻ hơn mà vẫn trả lời đúng.
- Mục tiêu so với Pro gồm giữ ≥ 95% độ chính xác, dùng ≤ 40% chi phí và giảm ≥ 30% độ trễ p50.
- Mô hình rẻ hơn vẫn có thể khiến học sinh đợi lâu hơn.

**Trực quan/Biểu đồ**

Đặt bảng cạnh ba **mục tiêu**. Ghi rõ “Chẩn đoán `train419` · 419 câu · USD mô phỏng · độ trễ từ log thu phản hồi”.

| Luôn gọi | Đúng | Accuracy | Tổng USD mô phỏng | p50 trong log (giây) |
|---|---:|---:|---:|---:|
| B0 Local | 224/419 | 53,46% | 0,00000 | 6,50 |
| B1 Flash | 410/419 | 97,85% | 0,08060 | 49,27 |
| B2 Pro | 415/419 | 99,05% | 0,16718 | 4,09 |

**Ghi chú người nói (Speaker Notes)**

“Hãy nhìn hai cột cuối. Flash có tổng chi phí mô phỏng thấp hơn Pro, nhưng trong đợt thu này p50 của Flash lại cao hơn. Log có thể gồm thời gian chờ giới hạn tốc độ và thử lại. Vì vậy, ta phải đo thời gian người dùng thực sự chờ khi đi qua proxy. Local không phát sinh phí API trong cách tính này. Chi phí phần cứng và điện vẫn chưa biết. Ba con số ở đầu slide là đích cần kiểm chứng.”

### Slide 3 — Router, Prompt Chaining và Math-Safe Cache · 01:00

**Nội dung trên slide**

- Cache tra cứu theo đề bài và chế độ gợi ý hoặc lời giải đầy đủ.
- Khi chưa có kết quả phù hợp, router chọn Local, Flash hoặc Pro.
- Nhánh Pro có thể chạy chuỗi phân tích, giải, kiểm tra và hướng dẫn.
- Proxy trả lời và ghi lại đường đi của yêu cầu.

**Trực quan/Biểu đồ**

Luồng `auto` với cache bật và cấu hình chuỗi mặc định. Tô đậm đường đi của câu hỏi đầu tiên, sau đó tô đường ngắn khi hỏi lại.

```mermaid
flowchart LR
    Question["Câu hỏi + chế độ"] --> Cache{"Math-Safe Cache"}
    Cache -->|Trúng| Reply["Trả lời và ghi log"]
    Cache -->|Trượt| Router{"Router 3 tầng"}
    Router -->|Local| Local["Qwen 2.5 3B"]
    Router -->|Flash| Flash["GPT-OSS 20B"]
    Router -->|Pro| Chain["C2-mix hoặc C3-mix"]
    Chain --> Steps["Flash phân tích → Pro 120B giải → Flash kiểm tra"]
    Local --> Result["Lưu kết quả đủ điều kiện"]
    Flash --> Result
    Steps --> Result
    Result --> Reply
```

**Ghi chú người nói (Speaker Notes)**

“Lần đầu hỏi, nếu cache trượt, router đọc đề rồi quyết định tầng. Local là `qwen2.5:3b` chạy bằng Ollama. Flash và Pro là tên hai vai trò trên Groq, lần lượt dùng `openai/gpt-oss-20b` và `openai/gpt-oss-120b`. Với nhánh Pro, ta có thể giao phần kiểm tra cho Flash. Lần sau, cùng đề và cùng chế độ có thể nhận lại kết quả đã lưu. Như vậy, chọn tầng, chia bước và tái sử dụng lời giải là ba quyết định có thể đánh giá riêng.”

### Slide 4 — Dữ liệu V2 và nhóm bài · 01:00

**Nội dung trên slide**

- V2 có **2.995 câu hỏi** thuộc **2.932 nhóm bài** từ bốn nguồn.
- ViGSM8K 1.000 · ViMathQA 900 · MATH tiếng Việt 900 · VNHSGE 195.
- Theo số câu, `train` có 2.008, `val` có 493 và `test` có 494.
- **0 nhóm** có `group_id` xuất hiện ở nhiều tập.

**Trực quan/Biểu đồ**

Vẽ hai thanh ngang có tổng 2.995, một thanh theo nguồn và một thanh theo tập. Bên dưới, minh họa hai biến thể cùng `group_id` đi vào cùng một tập. Chú thích đơn vị là câu hỏi.

**Ghi chú người nói (Speaker Notes)**

“Nếu hai cách diễn đạt của một bài rơi vào hai tập khác nhau, router có thể gặp lại bài quen khi đánh giá. Vì thế, đơn vị chia tập là nhóm bài. Kết quả kiểm tra của bản V2 là không có nhóm đã nhận diện nào đi qua ranh giới giữa các tập. Điều này vẫn để ngỏ các biến thể chưa được phát hiện hoặc sai sót trong đáp án chuẩn. Để biết mô hình nào giải được từng câu, ta còn cần một bước tạo nhãn riêng.”

### Slide 5 — Nhãn và giới hạn của Oracle · 01:00

**Nội dung trên slide**

- Ba tầng trả lời độc lập. `strict-output-v3` đối chiếu đáp án cuối với đáp án chuẩn.
- Nhãn `0/1/2` ghi tầng rẻ nhất trả lời đúng. Nhãn `3` đòi hỏi cả ba tầng đều sai.
- Sau chunk 66 có **512/2.995** nhãn, đều thuộc `train`. Còn **2.483** câu `unknown`.
- Trên `train419`, Oracle tiết kiệm tối đa **71,29%** chi phí mô phỏng so với B2 theo quy ước của đợt EDA.
- Local đúng và Pro sai ở **2/419 câu (0,48%)**.

**Trực quan/Biểu đồ**

Đặt hai khối riêng biệt. Bảng trái thuộc **chunk 66**. Mọi dấu `*` biểu thị một kết quả đã chấm xác định, đúng hoặc sai.

| Local | Flash | Pro | Nhãn | Số câu |
|---|---|---|---:|---:|
| Đúng | * | * | 0 | 275 |
| Sai | Đúng | * | 1 | 230 |
| Sai | Sai | Đúng | 2 | 6 |
| Sai | Sai | Sai | 3 | 1 |

Khối phải chỉ dùng **EDA `train419`**, B2 đúng 415/419 với 0,16718 USD và Oracle đúng 418/419 với 0,04800 USD. Ghi “Oracle biết trước kết quả, dùng Local khi cả ba sai”.

**Ghi chú người nói (Speaker Notes)**

“Bộ chấm kiểm tra lựa chọn trắc nghiệm, số hoặc biểu thức được hỗ trợ. Phản hồi thiếu, lỗi hoặc chưa chấm chắc chắn khiến nhãn còn trống. Ngay cả khi Local đúng, ta vẫn cần đủ ba kết quả để phân tích. Trong đợt 419 câu, nếu biết trước tầng nào đúng thì ta có thể tiết kiệm tới 71,29% theo phép so sánh này. Một router thực tế phải quyết định khi chưa biết đáp án. Hai trường hợp Local đúng còn Pro sai cho thấy việc chuyển lên tầng cao hơn đôi khi làm mất một lời giải đúng.”

### Slide 6 — Bảy router và ba lớp chống rò rỉ · 01:00

**Nội dung trên slide**

- R1 dùng luật hoặc cây quyết định. R2 dùng TF-IDF và hồi quy logistic.
- R3 dùng embedding với kNN, MLP hoặc hồi quy logistic. R4 dùng PhoBERT với ba đầu dự đoán.
- R5 gọi LLM để ước lượng độ khó. R6 thử tầng rẻ trước và chuyển tầng khi cần.
- R7 đưa chi phí vào quyết định hoặc chọn ngưỡng theo ngân sách.
- Ba lớp bảo vệ gồm tách nhóm, cách ly tập đánh giá và giới hạn đầu vào.

**Trực quan/Biểu đồ**

Chia R1–R5, R6 và R7 thành ba cột theo thời điểm ra quyết định. Bên dưới đặt ba ô `group_id` → `train / val / test` → `question` và tiền xử lý trong từng fold. Gắn nhãn “khung offline” cho R4 và R5.

**Ghi chú người nói (Speaker Notes)**

“Với router dự đoán xác suất, mỗi tầng có một điểm đúng riêng. Ta chọn tầng rẻ nhất đạt ngưỡng τ, nếu không có thì chọn Pro. R6 còn có thể xét đầu ra sau khi gọi và phải trả chi phí cho từng lượt. Để kiểm soát rò rỉ, nhóm dùng GroupKFold theo nhóm bài trên train, dành val để chọn cấu hình và giữ test đến cuối. Router dự đoán chỉ nhận câu hỏi. Từ vựng TF-IDF và bộ chuẩn hóa chỉ học từ phần huấn luyện của mỗi fold. R4 còn thiếu checkpoint thực, R5 chưa đo trực tiếp trên val.”

### Slide 7 — Pareto, APGR và CPT · 01:00

**Nội dung trên slide**

- `train438` · 5-fold GroupKFold · mỗi câu được dự đoán ngoài fold huấn luyện (OOF).
- Trên đường Pareto, ưu tiên độ chính xác cao hơn với chi phí thấp hơn.
- R3 BGE kNN-20 có APGR **0,7764**, cao nhất trong bảy biến thể so với mốc ngẫu nhiên B3 **0,5000**.
- R3 đạt **84,47%** accuracy với ngân sách tối đa 30% B2. R7 trên R2 có CPT-80 thấp nhất **0,3887**.

**Trực quan/Biểu đồ**

Chèn `pareto_r2_r3_r6_r7_train438.png` từ báo cáo `135650`. Trục ngang là chi phí mô phỏng chia cho chi phí B2, trục dọc là accuracy. Khoanh hai điểm CPT trên đường tương ứng. Bảng rút gọn dùng khi chiếu hoặc trả lời phản biện.

| Biến thể OOF | APGR ↑ | CPT-50 ↓ | CPT-80 ↓ | Acc @ ≤ 30% B2 ↑ |
|---|---:|---:|---:|---:|
| R3 BGE kNN-20 | 0,7764 | 0,2174 | 0,4000 | 84,47% |
| R7 cost-aware trên R2 | 0,7630 | 0,2519 | 0,3887 | 82,88% |
| R2 TF-IDF binary | 0,7623 | 0,2827 | 0,4093 | 83,33% |

**Ghi chú người nói (Speaker Notes)**

“Ta lấy phần chênh lệch accuracy giữa Local và Pro làm thước đo. PGR bằng `(Acc − Acc_Local) / (Acc_Pro − Acc_Local)` khi Pro tốt hơn Local. APGR là diện tích chuẩn hóa dưới đường PGR theo tỷ lệ chi phí. CPT-50 và CPT-80 là tỷ lệ chi phí thấp nhất quan sát được để khôi phục 50% và 80% khoảng cách đó. Ví dụ, 0,3887 nghĩa là cần 38,87% chi phí Pro để khôi phục 80% khoảng cách. R3 dẫn về diện tích, còn R7 có lợi ở mục tiêu cụ thể này. Chọn cấu hình trên val vẫn đang chờ `[PENDING_VAL_RESULT]`.”

### Slide 8 — Prompt Chaining cho câu khó · 01:00

**Nội dung trên slide**

- Trên câu nhãn 2–3, so sánh C0 trả lời trực tiếp với C1 giải từng bước trong một lượt.
- C2 phân tích đề, giải và kiểm tra. Nếu phát hiện lỗi, phản hồi được chuyển về bước giải.
- C2-mix giao phân tích và kiểm tra cho Flash, giao giải cho Pro.
- C3 và C3-mix thêm Tutor để gợi ý (`hint`) hoặc giảng đầy đủ (`full`).
- Độ đúng, số câu nhãn 3 giải được, tổng chi phí và độ trễ trên `val` còn `[PENDING_VAL_RESULT]`.

**Trực quan/Biểu đồ**

Vẽ `Analyze (Flash) → Solve (Pro) → Verify (Flash) → Tutor tùy chọn`. Từ Verify vẽ mũi tên phản hồi về Solve, mặc định tối đa hai lượt sửa. Gắn nhãn “đã kiểm tra luồng bằng phản hồi giả lập”.

**Ghi chú người nói (Speaker Notes)**

“Thử quay lại phương trình căn. Bình phương cho hai ứng viên 3 và −1. Thế lại giúp loại −1 vì vế trái luôn không âm. Đây là minh họa cho công việc của Verify. Bản thân Verify cũng có thể sai, nên ta vẫn cần đối chiếu đáp án cuối với gold. Nhãn 2–3 dùng để chọn mẫu phân tích ngoại tuyến. Khi nhận một câu mới, hệ thống chỉ biết đề bài. Ta sẽ cộng chi phí và độ trễ của mọi lượt sửa trước khi kết luận chuỗi có đáng dùng hay không.”

### Slide 9 — Math-Safe Semantic Cache · 00:45

**Nội dung trên slide**

- Tra văn bản đã chuẩn hóa trước, rồi mới xét độ tương đồng nếu có embedding.
- Nhánh ngữ nghĩa yêu cầu cosine ≥ 0,95 và khớp dãy số theo thứ tự.
- Đổi `35` thành `36` khiến ứng viên bị loại ngay cả khi cosine bằng 1,0 trong thử nghiệm.
- Riêng bước tra cứu có **p50 = 0,094 ms** và **p95 = 0,127 ms**.

**Trực quan/Biểu đồ**

Chiếu `12 + 35 = 47` cạnh `12 + 36 = 48`. Khoanh chữ số thay đổi và gạch đường nối từ đề thứ hai đến đáp án 47. Đặt chú thích “100 truy vấn · 1.000 vector BGE-M3 có sẵn · CPU một luồng”.

**Ghi chú người nói (Speaker Notes)**

“Hai đề rất giống nhau về ý nghĩa, nhưng trả lại 47 cho đề thứ hai sẽ dạy sai. Bộ lọc loại ứng viên có dãy số khác. Nó vẫn có thể bỏ sót thay đổi từ ‘tổng’ sang ‘hiệu’ khi số giữ nguyên. Các mốc mili giây chỉ đo tra cứu trên vector có sẵn. Ta còn phải đo thời gian mã hóa câu mới và tỷ lệ trả nhầm trên các cặp diễn đạt thật.”

### Slide 10 — Proxy FastAPI và SQLite · 00:45

**Nội dung trên slide**

- `POST /v1/chat/completions` nhận chế độ `full` hoặc `hint` và lựa chọn `auto` hoặc ép tầng.
- `ProxyPipeline` tách cache theo chế độ, chọn tầng và thực thi lời giải.
- `x_router` cho biết tầng, lý do chọn, cache hit, chi phí, độ trễ và các bước xử lý.
- `RequestStore` ghi SQLite. `GET /stats` tổng hợp yêu cầu và `GET /health` báo trạng thái dịch vụ.

**Trực quan/Biểu đồ**

Vẽ `Gradio → proxy/app.py → proxy/pipeline.py → mô hình`, với nhánh ghi `proxy/store.py → SQLite`. Phóng to ba trường `question_hash`, `router_ms` và `latency_ms`.

**Ghi chú người nói (Speaker Notes)**

“Hai chế độ có cache riêng để tránh đưa lời giải đầy đủ cho học sinh chỉ xin gợi ý. Mỗi lượt được ghi theo mã băm của đề. Ta đọc riêng thời gian router và thời gian xử lý trong pipeline. Khi đánh giá trực tiếp, đồng hồ ở phía gọi còn đo cả thời gian qua mạng. Trạng thái dịch vụ chỉ cho biết proxy đang phản hồi. Để biết mô hình có sinh được đáp án, cần kiểm tra riêng đường suy luận.”

### Slide 11 — Demo Gradio ba tab · 01:30

**Nội dung trên slide**

- **Gia sư Toán** mở câu 01 rồi lặp bằng câu 10 với `auto` và `full`.
- **So sánh (Auto vs Pro)** dùng câu 03 để đối chiếu lời giải và chênh lệch Pro − Auto.
- **Thống kê** hiển thị số yêu cầu, tỷ lệ theo tầng, cache hit và độ trễ.
- Gắn nhãn chế độ đang chiếu là trực tiếp, giả lập hoặc video.

**Trực quan/Biểu đồ**

Mở giao diện [demo/app.py](../demo/app.py) toàn màn hình. Để đồng hồ 90 giây ở màn hình người nói. Dùng cùng thứ tự cảnh cho cả ba phương án.

**Ghi chú người nói (Speaker Notes)**

| Thời điểm trong demo | Thao tác | Lời dẫn |
|---|---|---|
| 00–10 giây | Giới thiệu chế độ đang chạy, mở **Gia sư Toán** | “Em sẽ theo dõi đường đi của hai đề mẫu. Mỗi lần gửi, ta có thể xem tầng xử lý và lý do chọn.” |
| 10–30 giây | Chọn 01, `auto`, `full`, bấm **Hỏi gia sư** và mở **Các bước xử lý** | “Đề đầu là 48 chia 6 cộng 3 nhân 5. Ta có thể tự kiểm tra kết quả bằng 8 cộng 15. Đây là nơi đọc câu trả lời, tầng và thời gian router.” |
| 30–45 giây | Chọn 10, giữ nguyên chế độ, gửi lại | “Câu 10 lặp nguyên văn câu 01. Nếu lần đầu lưu thành công, ta sẽ thấy Cache hit. Hãy xem bước xử lý thực tế.” |
| 45–75 giây | Chuyển sang **So sánh (Auto vs Pro)**, chọn 03 và bấm **So sánh song song** | “Với phương trình căn, hãy xem hai bên có loại nghiệm −1 hay không. Chênh lệch ở đây lấy Pro trừ Auto. Giá trị âm có nghĩa là Auto dùng nhiều hơn ở chỉ số đó.” |
| 75–90 giây | Mở **Thống kê**, bấm **Làm mới thống kê** và trở lại slide 12 | “Bảng này tổng hợp yêu cầu của phiên demo. Để đánh giá hiệu quả trên tập câu hỏi đã đóng băng, ta cần phép đo riêng.” |

### Slide 12 — Kết quả chính trên test đóng băng · 01:00

**Nội dung trên slide**

- Cấu hình và ngưỡng chọn trên `val` còn `[PENDING_VAL_RESULT]`.
- Sau khi khóa cấu hình, đánh giá một lần trên cùng 494 câu `test` đã dành riêng.
- Báo độ phủ chấm, accuracy, tổng USD mô phỏng và độ trễ đầu cuối p50/p95.
- **[PENDING_TEST_RESULT]** “So với luôn dùng Pro, hệ thống giữ X% chất lượng, dùng Y% chi phí, giảm Z% latency p50.”

**Trực quan/Biểu đồ**

Khung bảng cho phép đo trực tiếp. Mỗi dấu `…` là một ô `[PENDING_TEST_RESULT]`. Bổ sung số lỗi, số yêu cầu thiếu chi phí, tỷ lệ theo tầng và tỷ lệ cache hit bên cạnh bảng khi có kết quả.

| Cấu hình | Đã chấm / tổng | Accuracy và KTC 95% | Tổng USD mô phỏng và KTC 95% | p50 / p95 (ms) |
|---|---|---|---|---|
| Luôn Pro (C1, mốc B2) | … | … | … | … |
| Luôn Flash | … | … | … | … |
| Router đã khóa | … | … | … | … |
| Router + chain | … | … | … | … |
| Router + chain + cache | … | … | … | … |
| Cascade nếu đủ hạn mức | … | … | … | … |

**Ghi chú người nói (Speaker Notes)**

“Cả 494 câu là quy mô của tập dành để đánh giá. Ở mốc hiện tại, nhóm chưa có kết quả trên tập này. Sau khi chọn ngưỡng trên val, nhóm sẽ khóa router, chuỗi, trạng thái cache ban đầu và mốc Pro dùng C1. Mỗi cấu hình chạy trên cùng danh sách câu. Độ trễ tính từ lúc gửi đến lúc nhận phản hồi, gồm cả router và mạng. Chúng em sẽ công bố số câu chấm được cùng khoảng tin cậy, kể cả khi hệ thống không đạt mục tiêu.”

Khi điền số, dùng `X = 100 × Acc_hệ / Acc_B2`, `Y = 100 × USD_hệ / USD_B2` và `Z = 100 × (1 − p50_hệ / p50_B2)`. Chất lượng ở đây là accuracy của đáp án cuối. Y là phần chi phí đã dùng. Nếu Z âm, nói “p50 tăng” và nêu mức tăng. Chỉ chốt câu khi mẫu so sánh tương ứng, số liệu đủ và mẫu số dương. Dự kiến dùng bootstrap 1.000 lần, `seed=42`, cho khoảng tin cậy (KTC) 95% của accuracy và chi phí. Tách bảng replay khỏi bảng đo trực tiếp.

### Slide 13 — Chọn sai tầng và tính phi đơn điệu · 01:00

**Nội dung trên slide**

- Under-route là chọn tầng thấp hơn nhãn 0–2, dẫn đến sai theo các phản hồi đã chấm.
- Over-route là chọn tầng cao hơn cần thiết, có thể tốn thêm tiền hoặc vẫn trả lời sai.
- Nhãn 3 có cột riêng. Dữ liệu thiếu được loại khỏi các cặp hợp lệ và báo số lượng.
- Theo dõi cả ba cặp phi đơn điệu, ví dụ Local đúng nhưng Pro sai.
- Tỷ lệ và chi phí theo nguồn trên `test` còn `[PENDING_TEST_RESULT]`.

**Trực quan/Biểu đồ**

Dùng khung [eval/error_analysis.py](../eval/error_analysis.py). Ma trận dưới chỉ mô tả cách phân loại. Khi có dữ liệu, điền số đếm và vẽ tỷ lệ theo nguồn.

| Tầng dự đoán ↓ / nhãn → | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| Local | Khớp | Thấp | Thấp | Cả ba sai |
| Flash | Cao | Khớp | Thấp | Cả ba sai |
| Pro | Cao | Cao | Khớp | Cả ba sai |

**Ghi chú người nói (Speaker Notes)**

“Một câu nhãn 0 được gửi lên Pro là over-route. Để biết thiệt hại, phải xem Pro có làm đúng và chi phí thực theo token có cao hơn không. Phần lãng phí chỉ cộng chênh lệch dương, còn chênh lệch ròng giữ cả dấu âm. Tỷ lệ lỗi dùng mọi cặp hợp lệ, gồm nhãn 3. Mỗi cặp phi đơn điệu có mẫu số riêng theo số kết quả chấm được. Nhóm dự kiến lấy tối đa 30 ca chọn thấp và 20 ca chọn cao để đọc tay. Mẫu được chọn vẫn mang trạng thái `not_reviewed` đến khi có biên bản.”

### Slide 14 — Năm thí nghiệm ablation · 01:00

**Nội dung trên slide**

- **Train-size** đo lợi ích khi tăng số nhóm bài đã gán nhãn.
- **Features** tách đóng góp của embedding, đặc trưng thủ công và nguồn.
- **Hai hay ba tầng** đo giá trị tăng thêm của Local.
- **LOSO** đánh giá khi gặp một nguồn chưa dùng để huấn luyện.
- **Độ nhạy giá Pro** kiểm tra chính sách khi giá giảm 50% hoặc 75%.

**Trực quan/Biểu đồ**

Khung [eval/ablation.py](../eval/ablation.py) đã có mã offline. Kết quả trên tập phát triển còn `[PENDING_VAL_RESULT]`. Kết luận trên `test` cho các cấu hình đã khóa còn `[PENDING_TEST_RESULT]`.

| Thí nghiệm | Yếu tố thay đổi | Điều cần giữ cố định hoặc kiểm tra |
|---|---|---|
| Train-size | 10%, 25%, 50%, 100% nhóm train | Nhóm lồng nhau, `seed=42`, cùng tập đánh giá, so AUC và APGR |
| Features | Embedding, thêm 22 đặc trưng, thêm `source` | Cùng cách chia nhóm, biến thể dùng nguồn chỉ để chẩn đoán |
| Hai hay ba tầng | Flash/Pro so với Local/Flash/Pro | Cùng ma trận xác suất và lưới τ, đo accuracy và chi phí |
| LOSO | Lần lượt giữ riêng một trong bốn nguồn | Bỏ mọi nhóm giao nhau khỏi ba nguồn huấn luyện, báo cỡ mẫu từng lượt |
| Giá Pro | Nhân giá Pro với 1, 0,5 hoặc 0,25 | Tính lại chi phí B2, chọn τ trên val ở mức ≥ 95% accuracy B2 |

**Ghi chú người nói (Speaker Notes)**

“Nếu bỏ Local mà chi phí hầu như không đổi ở cùng độ đúng, vai trò của tầng này cần được xem lại. Với nguồn dữ liệu, chúng em tách hai câu hỏi. Cấp tên nguồn cho router chỉ là đối chứng chẩn đoán. Giữ riêng cả một nguồn mới kiểm tra khả năng chuyển sang nguồn lạ. Các phép so sánh phát triển dùng dữ liệu ngoài test. Mọi biến thể đưa vào lần đánh giá cuối đều phải được xác định trước khi mở test.”

### Slide 15 — Hạn chế, kết luận và hướng phát triển · 01:00

**Nội dung trên slide**

- Trên `train438`, lựa chọn theo APGR và theo CPT-80 dẫn đến hai biến thể khác nhau.
- Mốc 512 nhãn chỉ có 6 câu nhãn 2 và 1 câu nhãn 3. Độ ổn định khi sinh lại còn bỏ ngỏ.
- Chi phí hóa đơn, phần cứng và độ trễ triển khai thực tế còn `unknown`.
- Bước tiếp theo là hoàn thiện nhãn, chọn ngưỡng trên `val`, khóa cấu hình và đo `test` một lần.
- Hướng mở rộng gồm kiểm tra cặp đề đổi phép tính, thử nguồn mới và đánh giá chất lượng gợi ý.

**Trực quan/Biểu đồ**

Hai cột “Đã quan sát” và “Cần kiểm chứng”. Đặt kết quả OOF và tốc độ tra cứu ở cột trái. Đặt độ đúng khi dạy, chi phí toàn hệ thống và độ trễ đầu cuối ở cột phải.

**Ghi chú người nói (Speaker Notes)**

“Điều nhóm rút ra được là cách lựa chọn router phụ thuộc vào mục tiêu. Một hệ thống có đường Pareto tốt trên nhiều mức chi phí chưa chắc là lựa chọn rẻ nhất tại một mức chất lượng cụ thể. Chúng em cũng mới có bảy câu nhãn 2–3 trong mốc 512 nhãn. Mẫu nhỏ như vậy chưa đủ để kết luận chuỗi giúp giải câu khó. Kết luận cuối cần trả lời đồng thời ba câu hỏi về độ đúng, chi phí và thời gian chờ trên dữ liệu chưa dùng để lựa chọn mô hình.”

### Slide 16 — Cảm ơn và Q&A · 00:30

**Nội dung trên slide**

- Chọn tầng theo đề bài và ngân sách.
- Kiểm chứng bằng độ đúng, chi phí và thời gian học sinh chờ.
- Cảm ơn thầy cô và các bạn. Nhóm xin nhận câu hỏi.

**Trực quan/Biểu đồ**

Trở lại hai đề ở trang bìa. Giữ trên màn hình ba từ khóa “Đúng · Chi phí · Thời gian”. Chuẩn bị lối tắt về slide 5, 7, 9 và 12.

**Ghi chú người nói (Speaker Notes)**

“Quay lại hai đề đầu tiên, một gia sư cần biết khi nào có thể trả lời ngay và khi nào nên kiểm tra thêm. Nhóm đã có cách đo sự đánh đổi ấy. Phần đánh giá trên tập đóng băng sẽ quyết định mức lợi ích thực tế. Cảm ơn thầy cô và các bạn đã lắng nghe.”

---

## Phương án dự phòng Demo (Demo Contingency Plan)

| Phương án | Điều kiện kích hoạt | Cách vận hành | Bằng chứng & giới hạn cần nêu |
|---|---|---|---|
| **Kịch bản A — Live chuẩn** | Mạng ổn định, Groq Free phản hồi bình thường, Ollama local (`qwen2.5:3b`) đang chạy | Chạy `.venv/bin/uvicorn proxy.app:app --host 127.0.0.1 --port 8000` và `.venv/bin/python -m demo.app`; trình diễn trực tiếp 3 tab: Hỏi đáp (1 câu dễ → `local`, 1 câu khó → `pro`), So sánh 3 tầng, và Thống kê/Cache hit (câu giống nghĩa vs câu đổi số bị number guard chặn). | Ghi rõ chi phí hiển thị là `modeled_non_billed`; độ trễ bao gồm mạng tới Groq Free. |
| **Kịch bản B — Offline Stub Fallback** | Mất Wi-Fi phòng bảo vệ hoặc Groq trả lỗi 429/5xx | Khởi chạy `demo/app.py` với `ProxyPipeline` stub offline (logic đã kiểm chứng qua `tests/test_demo_app.py` và `tests/test_proxy_app.py`), không cần Internet; vẫn minh họa trực tiếp định tuyến 3 tầng, number guard chặn false cache hit khi đổi số, chế độ `hint` không lộ đáp án và biểu đồ thống kê từ SQLite cục bộ. | Thông báo công khai ngay trên màn hình rằng đang dùng chế độ mô phỏng offline do sự cố mạng, không giả làm live API. |
| **Kịch bản C — Video dự phòng 90 giây** | Máy chiếu/laptop gặp sự cố môi trường hoặc Ollama CPU quá chậm | Phát video quay sẵn 90 giây (độ phân giải ≥ 1080p, lưu cục bộ sẵn trên máy, không phụ thuộc YouTube/Drive) ghi đúng 3 cảnh: (1) câu dễ về `local`, (2) câu đổi số tránh false cache hit, (3) tab So sánh 3 tầng & bảng thống kê SQLite. | Giữ đúng kịch bản 90 giây của Slide 11; chuẩn bị sẵn ảnh chụp tĩnh độ nét cao phòng trường hợp trình phát video lỗi. |

### Checklist kiểm tra 10 phút trước giờ thuyết trình
1. Kiểm tra `systemctl --user is-active ollama.service` và probe 1 câu ngắn vào `qwen2.5:3b` để làm nóng model trên RAM.
2. Kiểm tra file SQLite demo sạch (hoặc reset về trạng thái demo chuẩn), không chứa key/log nhạy cảm.
3. Mở sẵn 2 cửa sổ: trình chiếu slide + trình duyệt `http://127.0.0.1:7860`, phóng to font ≥ 125% cho hàng ghế cuối đọc rõ công thức LaTeX.
4. Kiểm tra sẵn file video dự phòng cục bộ và lệnh khởi chạy Kịch bản B trong terminal thứ hai.

---

## Bộ 10 câu hỏi phản biện & hướng trả lời chuẩn khoa học

### 1. Nhãn dựa trên 1 lần sinh (`temperature = 0`) có ổn định không?
- **Trả lời ngắn (20–30s):** `temperature = 0` giúp tối đa hóa tính tái lập trong ngân sách Free tier, nhưng vẫn có thể tồn tại dao động nhỏ ở cấp độ phần cứng/backend hoặc ở ranh giới độ khó. Nhóm coi đây là nhãn quan sát đơn lượt có kiểm soát chặt bằng bộ chấm nghiêm ngặt `strict-output-v3` (giữ `unknown` khi không trích được đáp án, không suy đoán), đồng thời ghi nhận rõ giới hạn này trong mục Hạn chế.
- **Bằng chứng / giới hạn:** Nếu có thêm quota, cần kiểm định độ ổn định đa lượt (`k = 3` lần sinh trên một mẫu đại diện) và đo tỷ lệ nhất quán nhãn; hiện chưa thực hiện đo đa lượt (`TODO`).

### 2. Vì sao không dùng luôn tầng Flash (`gpt-oss-20b`) cho mọi câu?
- **Trả lời ngắn (20–30s):** Dùng luôn Flash (`B1`) phải gọi cloud cho cả những câu dễ mà `qwen2.5:3b` local giải được với phí API 0 USD — trên `train419` EDA, Oracle 3 tầng có thể tiết kiệm tối đa **71,29%** chi phí mô phỏng so với Always-Pro (`B2`) nhờ đẩy phần lớn câu dễ về `local`. Ngược lại, ở các câu khó nhãn 2, Flash giải sai trong khi Pro giải đúng.
- **Bằng chứng / giới hạn:** Vai trò thực tế của 3 tầng so với 2 tầng (`Flash/Pro`) được kiểm định định lượng qua hàm `run_tier_count_ablation` trong `eval/ablation.py`; kết quả chính thức trên `test` đang ở trạng thái `[PENDING_TEST_RESULT]`.

### 3. Router có tổng quát hóa sang nguồn dữ liệu hoặc môn học khác không?
- **Trả lời ngắn (20–30s):** RouteLLM đã chỉ ra router rất nhạy với chuyển dịch phân phối OOD. Vì vậy nhóm thiết kế riêng thí nghiệm **Leave-One-Source-Out (LOSO)** trong `eval/ablation.py` (huấn luyện trên 3 nguồn, đánh giá trên nguồn thứ 4, đồng thời loại bỏ mọi nhóm `group_id` giao nhau) và gắn cờ `diagnostic_only` cho mọi biến thể dùng tên nguồn để tránh học vẹt nguồn.
- **Bằng chứng / giới hạn:** Mở rộng sang môn Lý/Hóa hoặc đề có hình ảnh đòi hỏi thu thập nhãn đại diện mới (hoặc online feedback từ người dùng) và không được ngoại suy trực tiếp từ dữ liệu Toán thuần văn bản; kết quả LOSO thực tế hiện ở `[PENDING_TEST_RESULT]`.

### 4. Chi phí và độ trễ của chính router là bao nhiêu?
- **Trả lời ngắn (20–30s):** Các router cổ điển và neural nhẹ (`R1` Rules, `R2` TF-IDF, `R3` Embedding, `R4` PhoBERT) chạy hoàn toàn trên CPU nội bộ với phí API **0 USD** và độ trễ ở mức mili-giây (riêng tra cứu cache `1.000` vector `bge-m3` đo được `p50 = 0,094 ms`, `p95 = 0,127 ms`), nhỏ hơn rất nhiều so với độ trễ sinh lời giải tính bằng giây của LLM. Ngược lại, `R5` (LLM-as-router) tốn thêm 1 lượt gọi model nên chịu phụ trội cả chi phí lẫn độ trễ.
- **Bằng chứng / giới hạn:** Chi phí điện/phần cứng CPU nội bộ chưa đo (`unknown`); độ trễ đầu cuối thực tế từng router trên tập `test` sẽ được ghi nhận bởi `eval/benchmark_live.py` (`[PENDING_TEST_RESULT]`).

### 5. Hệ thống khác gì so với RouteLLM và FrugalGPT?
- **Trả lời ngắn (20–30s):** Có 4 khác biệt cốt lõi: (1) bài toán **3 tầng có tầng local miễn phí** thay vì chỉ nhị phân 2 model cloud như RouteLLM; (2) miền **Toán tiếng Việt** với nhãn khách quan từ bộ chấm đáp án `strict-output-v3` thay vì preference chủ quan; (3) so sánh trực tiếp **predictive routing** với **cascade/hybrid cascade** (`R6`) trên cùng bộ đề và kế toán chi phí/độ trễ; và (4) tích hợp **Prompt Chaining C0–C3** cho câu khó cùng **Math-Safe Semantic Cache**.
- **Bằng chứng / giới hạn:** Trên chẩn đoán `train438`, `R6` Cascade giữ tương đương `APGR (0,7552)` nhưng tăng độ trễ trung bình `+2,15 s` tại `τ = 0,5` so với `R3_bge_mlp_sigmoid` (`23,93 s` vs `21,78 s`); kết luận RQ2 cuối cùng chờ `test` (`[PENDING_TEST_RESULT]`).

### 6. Vì sao Semantic Cache thông thường nguy hiểm cho Toán và cơ chế number guard hoạt động ra sao?
- **Trả lời ngắn (20–30s):** Hai bài toán như *"Tính 12 + 35"* và *"Tính 12 + 36"* có vector embedding gần như trùng khớp (cosine > 0,98), nên semantic cache thông thường sẽ trả sai đáp án cũ (*false hit*). `src/cache.py` áp dụng **number guard** (`require_same_numbers = True` mặc định trong `ProxyPipeline`): trích xuất và đối chiếu tập số/phân số chuẩn hóa giữa câu mới và mục cache; nếu bộ số khác nhau thì bắt buộc coi là **cache miss**.
- **Bằng chứng / giới hạn:** Đã kiểm chứng toàn diện qua `tests/test_cache.py` và `tests/test_proxy_pipeline.py`; tuy nhiên các bài đổi phép tính hoặc đổi biến ký hiệu nhưng giữ nguyên con số vẫn là trường hợp biên cần mở rộng ở hướng phát triển (canonical AST/biểu thức).

### 7. Làm sao đảm bảo không có rò rỉ dữ liệu giữa `train`, `val` và `test`?
- **Trả lời ngắn (20–30s):** Nhóm áp dụng cơ chế chống rò rỉ **3 lớp**: (1) gộp nhóm biến thể/trùng lặp theo `group_id` trước khi chia `2.008 train / 493 val / 494 test` (`0` nhóm cắt ngang split) và dùng 5-fold `GroupKFold` trên `train`; (2) cách ly cứng `val`/`test` trong toàn bộ quá trình phát triển hiện tại (`0` dòng `val`/`test` từng được nạp vào huấn luyện/chẩn đoán, và `eval/benchmark_live.py` khóa cứng cờ `--confirm-live-test`); (3) chỉ dùng trường `question` làm đầu vào, mọi bộ biến đổi (`TfidfVectorizer`, `StandardScaler`) chỉ `fit` trong fold train.
- **Bằng chứng / giới hạn:** Guard chống rò rỉ nhóm cũng được kiểm thử tự động trong `eval/ablation.py` (`tests/test_ablation.py` kiểm từ chối lập tức khi có bất kỳ `group_id` trùng giữa train và eval).

### 8. Xử lý các câu "non-monotonic" (local đúng, Pro sai) và nhãn 3 (cả 3 tầng sai) như thế nào?
- **Trả lời ngắn (20–30s):** Nhóm không giả định model lớn luôn bao trùm model nhỏ. Khung `eval/error_analysis.py` đo riêng 3 cặp phi đơn điệu (`local_ok_pro_wrong`, `local_ok_flash_wrong`, `flash_ok_pro_wrong`) — trên `train419` đã ghi nhận `2/419 = 0,48%` câu `local` đúng nhưng `Pro` sai. Với **nhãn 3** (cả 3 tầng đều sai, hiện `1/518` câu sau chunk 67), nhãn 3 được tách thành cột/nhóm riêng (`unsolvable_label3`), tuyệt đối không trộn với lỗi thiếu response/timeout, và là đối tượng mục tiêu của thí nghiệm **Prompt Chaining C0–C3** (`scripts/run_chains.py`).
- **Bằng chứng / giới hạn:** Số câu nhãn 2–3 hiện còn nhỏ (`6` câu nhãn 2 và `1` câu nhãn 3 trong 518 nhãn `train`), chưa đủ cỡ mẫu để kết luận hiệu quả thống kê của chuỗi C0–C3 (`[PENDING_TEST_RESULT]`).

### 9. Chi phí USD trong báo cáo là hóa đơn thật hay ước tính?
- **Trả lời ngắn (20–30s):** Toàn bộ chi phí USD trình bày trong nghiên cứu là **chi phí mô phỏng không phát sinh hóa đơn (`modeled_non_billed`)**, tính từ số token thực tế ghi nhận trong log nhân với bảng giá công khai của từng mô hình trong `configs/models.yaml` (vì quá trình chạy thật sử dụng Groq Free tier và Ollama local). Chi phí hóa đơn thực tế và chi phí điện/phần cứng local được ghi minh bạch là `unknown`/`null`, tuyệt đối không ép về `0`.
- **Bằng chứng / giới hạn:** Các hàm trong `eval/error_analysis.py`, `eval/ablation.py` và `eval/benchmark_live.py` đều bảo toàn giá trị `None` khi bất kỳ chi phí tầng thực thi nào chưa quan sát được.

### 10. Nếu giá model Pro giảm 50%–75% trong tương lai, router có còn giá trị không?
- **Trả lời ngắn (20–30s):** Khi giá Pro giảm, điểm cân bằng tối ưu `τ` sẽ dịch chuyển để gửi nhiều câu hơn lên Pro, nhưng router vẫn giữ 2 giá trị bền vững: (1) kiểm soát **độ trễ đầu cuối** (Pro vẫn chậm hơn đáng kể so với `local` và `Flash`), và (2) thích ứng linh hoạt theo ngân sách bằng cách chỉ cần thay bảng giá đầu vào mà không phải huấn luyện lại bộ dự đoán xác suất.
- **Bằng chứng / giới hạn:** Kịch bản này được mô phỏng định lượng qua `run_price_sensitivity_ablation` (`pro_price_multipliers = [1.0, 0.5, 0.25]`) trong `eval/ablation.py`; đường cong dịch chuyển `τ*` trên tập held-out sẽ báo cáo tại mục `[PENDING_TEST_RESULT]`.
