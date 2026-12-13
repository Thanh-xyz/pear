# Ghi chú phương pháp định tuyến ba tầng, mô phỏng và đánh giá hệ thống

- **Mã tác vụ** `DOCS-01/METHODS-NOTES-R1-R3` · `W7-METHODS-NOTES-V2` · Tuần 3–7
- **Cập nhật** 2026-12-13 (`Asia/Ho_Chi_Minh`)
- **Mục đích** Tài liệu phục vụ **Chương 5 (Phương pháp)**, bao gồm đặc trưng câu hỏi, các router R1–R7, chuỗi suy luận C0–C3, bộ nhớ đệm và phương pháp đánh giá hệ thống.
- **Tài liệu liên quan:** [Related work](related_work.md) · [Checklist Tuần 3](../weeks/week03.md) · [Plan R2 TF-IDF](../plans/r2-tfidf-development.md) · [Report R2 train344](../../2026-12-10/reports/093416-658707-r2-tfidf-development-train344.md) · [Report R3 & Pareto v1](../../2026-12-10/reports/094832-865349-r3-embed-and-pareto-v1-prep.md)

> **Phạm vi khoa học.** Các kết quả về chất lượng định tuyến là **chẩn đoán nội bộ trên `train`** với cỡ mẫu ghi tại từng thí nghiệm. Chưa đánh giá trên `val` hoặc `test`. Chi phí USD mô phỏng (`modeled_non_billed`) dựa trên bảng giá công khai và lượng token trong log. Chi phí hóa đơn thực tế và chi phí phần cứng đều ở trạng thái `unknown`.

---

## 1. Bài toán định tuyến 3 tầng và Định nghĩa nhãn

### 1.1. Kiến trúc 3 tầng mô hình

Hệ thống gia sư Toán tiếng Việt tổ chức suy luận theo 3 tầng mô hình (`TIERS = ("local", "flash", "pro")`) sắp xếp tăng dần theo năng lực dự kiến và chi phí mô phỏng:

| Chỉ số tầng $t$ | Vai trò (`tier`) | Mô hình thực tế | Môi trường thực thi | Chi phí mô phỏng (`cost_usd`) |
|---:|---|---|---|---|
| `0` | `local` | `qwen2.5:3b` | Ollama nội bộ (CPU) | `$0` (chưa tính điện năng/phần cứng) |
| `1` | `flash` | `openai/gpt-oss-20b` | Groq API (gói Free) | Ước tính từ bảng giá công khai × token log |
| `2` | `pro` | `openai/gpt-oss-120b` | Groq API (gói Free) | Ước tính từ bảng giá công khai × token log |

*Lưu ý quy ước:* Tên gọi `flash` và `pro` chỉ định vai trò tầng 1 và tầng 2 trong kiến trúc hệ thống, tách biệt với tên thương mại của từng nhà cung cấp.

### 1.2. Định nghĩa nhãn định tuyến và cơ chế xử lý `unknown`

Với mỗi câu hỏi $x_i$ trong bộ dữ liệu V2 (`2.995` câu hỏi thuộc `2.932` nhóm bài toán `group_id`), cả 3 tầng mô hình được chạy độc lập và chấm tính đúng/sai nhị phân $y_{i,t} \in \{0, 1\}$ cho từng tầng $t \in \{0, 1, 2\}$ (tương ứng các cột `correct_local`, `correct_flash`, `correct_pro`).

Nhãn định tuyến chuẩn $l_i \in \{0, 1, 2, 3\}$ (**tầng rẻ nhất trả lời đúng**, *cheapest-correct tier*) chỉ được gán (`label_status == "assigned"`) khi cả 3 tầng đều có phản hồi hợp lệ và đã được chấm xác định:

$$
l_i = \begin{cases}
0 & \text{nếu } y_{i,0} = 1 \quad (\text{Local đúng}), \\
1 & \text{nếu } y_{i,0} = 0 \text{ và } y_{i,1} = 1 \quad (\text{Flash đúng}), \\
2 & \text{nếu } y_{i,0} = 0,\; y_{i,1} = 0 \text{ và } y_{i,2} = 1 \quad (\text{Pro đúng}), \\
3 & \text{nếu } y_{i,0} = y_{i,1} = y_{i,2} = 0 \quad (\text{không tầng nào đúng}).
\end{cases}
$$

**Nguyên tắc tách biệt `unknown` khỏi nhãn `3`:** Mọi câu hỏi thiếu phản hồi ở bất kỳ tầng nào, gặp lỗi hạ tầng/mạng (như timeout, `http_500`, phản hồi rỗng), hoặc có đầu ra chưa thể chấm xác định đều mang trạng thái `unknown` (`label = null`). Phản hồi thiếu hoặc lỗi tuyệt đối **không** bị quy thành mô hình trả lời sai và **không** được gán nhãn `3`. Nguyên tắc này bảo vệ bộ huấn luyện khỏi nhiễu nhãn hệ thống.

### 1.3. Giao diện Router và Chính sách điều phối theo ngưỡng $\tau$

Mọi bộ định tuyến học máy đều kế thừa lớp trừu tượng `Router` trong [src/routers/base.py](../../../src/routers/base.py):

1. **Ước lượng xác suất đúng độc lập từng tầng (`predict_proba`):** Nhận danh sách $n$ chuỗi câu hỏi không rỗng và trả về ma trận $\hat{P} \in [0, 1]^{n \times 3}$, trong đó:
   $$\hat{P}_{i,t} = \hat{P}(y_{i,t} = 1 \mid x_i), \quad t \in \{0, 1, 2\}.$$
   Ba điểm số này được ước lượng **độc lập** cho từng tầng, **không** ràng buộc $\sum_{t=0}^{2} \hat{P}_{i,t} = 1$ và **không** ép đơn điệu $\hat{P}_{i,0} \le \hat{P}_{i,1} \le \hat{P}_{i,2}$. Thiết kế này phản ánh đúng thực nghiệm rằng các mô hình dị thể có thể bổ trợ phi đơn điệu (ví dụ trên `train70` từng quan sát 2/70 câu `local` trả lời đúng nhưng `pro` trả lời sai).
2. **Chính sách điều phối theo ngưỡng (`route`):** Với ngưỡng độ tin cậy $\tau \in [0, 1]$ (được kiểm tra hữu hạn bởi `validate_threshold`), router chọn **tầng rẻ nhất** có điểm ước lượng đạt hoặc vượt $\tau$; nếu không có tầng nào đạt ngưỡng, hệ thống mặc định chuyển lên tầng `pro` ($t = 2$):
   $$
   \hat{t}(x_i; \tau) = \begin{cases}
   \min \{ t \in \{0, 1, 2\} : \hat{P}_{i,t} \ge \tau \} & \text{nếu } \{ t : \hat{P}_{i,t} \ge \tau \} \neq \emptyset, \\
   2 & \text{ngược lại.}
   \end{cases}
   $$
3. **Các chính sách tham chiếu cố định (`ConstantRouter`):** Các baseline `B0_local` ($t=0$), `B1_flash` ($t=1$), `B2_pro` ($t=2$) luôn trả về một tầng cố định bất kể nội dung câu hỏi hay ngưỡng $\tau$, và chủ động nâng `NotImplementedError` ở `predict_proba` để không giả lập xác suất.

---

## 2. Đặc trưng thủ công và Khung mô phỏng Offline

### 2.1. Bộ 22 đặc trưng văn bản thuần câu hỏi (`src/features.py`)

Hàm `extract_question_features` ([src/features.py](../../../src/features.py), phiên bản `question-text-features-v1`) trích xuất tất định **22 đặc trưng** hoàn toàn từ chuỗi văn bản `question` (không nhận `id`, `source`, `split`, `group_id`, `gold`, `label` hay phản hồi của mô hình):

| Nhóm đặc trưng | Số lượng | Kiểu dữ liệu | Danh sách trường và ý nghĩa |
|---|---:|---|---|
| **Độ dài & cấu trúc văn bản** (`COUNT_COLUMNS`) | 4 | `int64` | `unicode_chars` (số ký tự Unicode gốc), `whitespace_units` (số đơn vị tách theo khoảng trắng), `decimal_digits` (số chữ số thập phân), `sentence_count_heuristic` (số câu ước lượng theo dấu `.!?` sau khi bỏ tiền tố phương án) |
| **Ký hiệu Toán & LaTeX** (`COUNT_COLUMNS`) | 6 | `int64` | `latex_commands` (số lệnh `\[A-Za-z]+`), `latex_frac` (`\frac`, `\dfrac`, `\tfrac`), `latex_sqrt` (`\sqrt`), `latex_integral` (`\int`, `\iint`, `\iiint`, `\oint`), `power_markers` (số ký tự `^`), `math_symbol_chars` (số ký tự trong `=+-*/×÷<>≤≥≠√∫∑^`) |
| **Cấu trúc trắc nghiệm** (`COUNT_COLUMNS` + `FLAG_COLUMNS`) | 4 | `int64` / `bool` | `option_markers` (số dòng bắt đầu bằng `A.`/`A)`..`D.`/`D)`), `distinct_option_letters` (số chữ cái phương án khác nhau), `has_labeled_options` (`bool`), `has_all_abcd_options` (`bool`) |
| **Từ khóa chuyên đề Toán tiếng Việt** (`FLAG_COLUMNS`) | 8 | `bool` | Khớp theo ranh giới từ (`(?<!\w)...(?!\w)`) trên văn bản chuẩn hóa Unicode NFC + `casefold` + gom khoảng trắng: `keyword_proof` (*chứng minh*), `keyword_extremum` (*cực trị, lớn nhất, nhỏ nhất, tối đa, tối thiểu*), `keyword_integral` (*tích phân*), `keyword_logarithm` (*logarit, lôgarit*), `keyword_probability` (*xác suất*), `keyword_combinatorics` (*tổ hợp*), `keyword_complex` (*số phức*), `keyword_pyramid` (*hình chóp*) |

**Giới hạn kỹ thuật được ghi nhận rõ trong đặc tả:**
- `whitespace_units` là số từ tách theo khoảng trắng, **không** phải số token gốc (native token count) của tokenizer LLM.
- `has_labeled_options` chỉ nhận diện nhãn `A–D` ở đầu dòng; các định dạng trắc nghiệm viết ngang trên một dòng có thể không được phát hiện.
- `sentence_count_heuristic` có thể chịu ảnh hưởng của dấu chấm thập phân, viết tắt hoặc cú pháp LaTeX.
- Sự vắng mặt của một từ khóa trong 8 cờ `KEYWORDS` không chứng minh câu hỏi không thuộc chuyên đề đó.

### 2.2. Khung mô phỏng replay offline (`eval/simulate.py`)

Hàm `simulate_router(router, rows, thresholds, measure_overhead=True)` trong [eval/simulate.py](../../../eval/simulate.py) cho phép đánh giá mọi router tuân thủ giao diện `Router` trực tiếp trên bảng log wide-join đã kiểm duyệt mà **không gọi API** và **không huấn luyện mô hình**:

- **Kiểm soát đầu vào nghiêm ngặt:** Bắt buộc `id` không trùng lặp, toàn bộ dữ liệu thuộc duy nhất một `split` hợp lệ (`train`, `val`, hoặc `test`), các giá trị `cost_usd_<tier>` và `latency_s_<tier>` hữu hạn không âm (hoặc thiếu). Nếu có cột `latency_scope_<tier>`, mọi bản ghi khác phạm vi chuẩn `generate_end_to_end_including_limiter_counting_retries` sẽ bị đặt độ trễ về `None` (`unknown`).
- **Tách bạch độ trễ mô hình và độ trễ điều phối (overhead):** Với mỗi ngưỡng $\tau$ trong lưới và từng câu hỏi $x_i$, simulator đo riêng thời gian thực thi `router.route([question], threshold)` bằng `time.perf_counter()` (kích hoạt toàn bộ dự đoán, bao gồm cả cold calls; không chia trung bình theo batch để ước lượng p50/p95). Ba chuỗi độ trễ được báo cáo độc lập:
  1. `model_latency_*`: độ trễ đã lưu từ quá trình thu thập phản hồi của tầng được chọn (bao gồm rate limiter, bộ đếm và retry).
  2. `router_overhead_*`: thời gian CPU thực tế của riêng router trên từng câu đơn lẻ.
  3. `replay_plus_router_*`: tổng cộng trực tiếp hai đại lượng trên, gắn nhãn rõ `not_deployment_latency` (không đồng nhất với độ trễ triển khai thực tế).
- **Nguyên tắc không suy diễn dữ liệu thiếu:** Khi bất kỳ quan sát nào trong phạm vi bị thiếu (`correct_missing > 0`, `cost_missing > 0`, hoặc `*_missing > 0`), các chỉ số tổng hợp chính thức trả về `None` (tách riêng với các trường `*_observed` và cờ `metrics_complete`), tuyệt đối không tự gán `0`.

### 2.3. Các chỉ số Pareto và trực quan hóa (`eval/plots.py`)

Mô-đun [eval/plots.py](../../../eval/plots.py) tính toán bộ chỉ số định tuyến chuẩn hóa (kế thừa khái niệm từ RouteLLM và mở rộng cho 3 tầng theo chi phí mô phỏng) và xuất đồ thị bằng `matplotlib` ở chế độ headless `Agg`:

1. **Đường cơ sở Oracle (`B*`, `compute_oracle_baseline`):** Với mỗi câu hỏi $x_i$, chọn tầng rẻ nhất $t \in \{0, 1, 2\}$ thỏa mãn `correct_t == True`; nếu không tầng nào đúng thì chọn `pro` ($t=2$). Đây là cận trên lý tưởng về độ chính xác–chi phí của bài toán định tuyến 3 tầng.
2. **Tỷ lệ phục hồi khoảng cách hiệu năng (PGR — *Performance Gap Recovered*):** Gọi $a_0 = \text{Acc}(B_0)$, $a_2 = \text{Acc}(B_2)$ (với $a_2 > a_0$) và tỷ lệ chi phí chuẩn hóa theo tầng Pro là $c = \text{Cost} / \text{Cost}(B_2)$ (với $\text{Cost}(B_2) > 0$). Tại một điểm vận hành đạt độ chính xác $a$:
   $$\text{PGR}(a) = \frac{a - a_0}{a_2 - a_0}.$$
3. **APGR (*Average Performance Gain Ratio*):** Từ tập các điểm $(c_k, a_k)$ khi quét ngưỡng $\tau$, ta dựng đường bao trên (*upper envelope*) $a^*(c) = \max \{a_k : c_k = c\}$ để lấy độ chính xác tốt nhất tại mỗi mức chi phí.
   - `apgr`: tính diện tích hình thang của $\text{PGR}(a^*(c))$ trên toàn miền tỷ lệ chi phí $[c_0, 1]$ (trong đó $c_0 = \text{Cost}(B_0)/\text{Cost}(B_2) = 0$, có neo hai đầu mút $(c_0, a_0)$ và $(1, a_2)$ nếu chưa vượt trội), rồi chia cho độ rộng miền $1 - c_0$:
     $$\text{APGR} = \frac{1}{1 - c_0} \sum_{j=0}^{m-1} \frac{c_{j+1} - c_j}{2}\left[\text{PGR}(a^*(c_j)) + \text{PGR}(a^*(c_{j+1}))\right].$$
   - `apgr_observed_span`: tính theo cùng công thức hình thang nhưng giới hạn chỉ trên khoảng tỷ lệ chi phí thực sự quan sát được $[c_{\min}, c_{\max}]$ của router, tránh ngoại suy tuyến tính về hai đầu mút.
4. **$\text{CPT}(50\%)$ và $\text{CPT}(80\%)$ (*Cost Performance Threshold*):** Tỷ lệ chi phí mô phỏng nhỏ nhất so với $B_2$ cần thiết để router phục hồi ít nhất $50\%$ hoặc $80\%$ khoảng cách chất lượng giữa $B_0$ và $B_2$:
   $$\text{CPT}(q) = \min \{ c_k : \text{PGR}(a_k) \ge q \}, \quad q \in \{0.50, 0.80\}.$$
   Nếu không điểm ngưỡng nào đạt mức $q$, chỉ số trả về `None` (`null` trong JSON).
5. **$\text{Acc @ } 30\%\,B_2$ (`acc_at_30pct_b2_cost`):** Độ chính xác cao nhất quan sát được trong vùng ngân sách mô phỏng không vượt quá $30\%$ chi phí của $B_2$:
   $$\text{Acc @ } 30\%\,B_2 = \max \{ a_k : c_k \le 0.30 \}.$$
6. **Phân biệt chi phí mô phỏng với chi phí thực tế:** Mọi đầu ra của `eval/simulate.py` và `eval/plots.py` đều gắn trường `cost_basis = "modeled_non_billed"` (hoặc `"logged_model_cost_not_provider_bill"`) và `billed_cost_usd = None`. Toàn bộ JSON đầu ra (`pareto_summary.json`) xuất với `allow_nan=False` để đảm bảo tính chặt chẽ khi hậu xử lý.

---

## 3. Router R1 — Rule-based và Decision Tree

### 3.1. R1-Rule: Chính sách luật cố định (`src/routers/rule.py`)

`RuleRouter` triển khai đặc tả heuristic đóng băng `r1-fixed-question-rules-v1` (chốt hoàn toàn trước khi chạy replay trên dữ liệu) dựa trên 22 đặc trưng từ `src/features.py`. Chính sách không huấn luyện, không ước lượng `predict_proba` (độc lập với ngưỡng $\tau$), và áp dụng thứ tự ưu tiên **4 luật nối tiếp**:

1. **`advanced_to_pro` $\to$ tầng `2` (`pro`):** kích hoạt nếu bất kỳ cờ nào trong 8 cờ chuyên đề nâng cao (`ADVANCED_FLAGS` gồm `keyword_proof`, `keyword_extremum`, `keyword_integral`, `keyword_logarithm`, `keyword_probability`, `keyword_combinatorics`, `keyword_complex`, `keyword_pyramid`) bằng `True` **hoặc** `latex_integral > 0`.
2. **`symbolic_or_options_to_flash` $\to$ tầng `1` (`flash`):** kích hoạt nếu `has_labeled_options == True` **hoặc** `latex_commands > 0` **hoặc** `power_markers > 0`.
3. **`short_plain_to_local` $\to$ tầng `0` (`local`):** kích hoạt nếu `whitespace_units <= 40` **và** `unicode_chars <= 250`.
4. **`default_to_flash` $\to$ tầng `1` (`flash`):** nhánh mặc định cho mọi câu hỏi còn lại.

### 3.2. R1-Tree: Ba cây quyết định nông độc lập (`src/routers/tree.py`)

`DecisionTreeRouter` huấn luyện **3 cây quyết định nhị phân độc lập** (`DecisionTreeClassifier`, độ sâu tối đa `max_depth <= 4`, mặc định `max_depth=4`, `class_weight=None`, `random_state=42`) trên đúng 22 đặc trưng văn bản từ `src/features.py`, lần lượt cho `correct_local`, `correct_flash` và `correct_pro`. Xác suất đầu ra $\hat{P}_{i,t}$ là tỷ lệ mẫu dương tại nút lá của cây thứ $t$ (điểm chưa hiệu chuẩn).

### 3.3. Tóm tắt kết quả chẩn đoán và giới hạn của R1

- **R1-Rule trên `train70` (70 IDs / 69 nhóm):** đạt **61/70** (`Local 11 / Flash 48 / Pro 11`), chi phí mô phỏng `$0,01649515` (`$0,000235645`/câu), độ trễ điều phối đơn câu mean/p50/p95 = `2,95 / 2,93 / 3,14 ms`. Kết quả này **kém hơn `B1_flash`** trên cả độ chính xác (`67/70`) lẫn chi phí mô phỏng (`$0,01571869`). Bản v1 được giữ nguyên đóng băng làm mốc đối chứng và không tinh chỉnh lại trên `train`.
- **R1-Tree trên `train70` (5-fold GroupKFold OOF, $\tau = 0.5$):** in-sample đạt **63/70**, nhưng OOF giảm xuống **50/70** (`Local 46 / Flash 23 / Pro 1`), chi phí mô phỏng `$0,00630466` (thấp hơn `B1_flash` `$0,01571869` nhưng đánh đổi lớn về độ chính xác so với `B1_flash` `67/70` và `B2_pro` `68/70`).
- **R1-Tree trên `train344` (5-fold GroupKFold OOF, 344 IDs / 335 nhóm, $\tau = 0.5$):** đạt **241/344 (70,06%)**, chi phí mô phỏng `$0,02767853` (`$0,00008046`/câu), phân bố gọi Local/Flash/Pro = `227 / 116 / 1` (`66,0% / 33,7% / 0,3%`), Local OOF ROC-AUC = `0,5757` (Brier score = `0,2787`).
- **Giới hạn chính:** Cả hai biến thể R1 chỉ quan sát 22 tín hiệu bề mặt nên không nắm bắt được độ khó suy luận ngữ nghĩa; cây quyết định nông cho phân bố xác suất rời rạc (bước nhảy thô tại các nút lá) và kém ổn định khi nhãn của `flash`/`pro` mất cân bằng mạnh.

---

## 4. Router R2 — TF-IDF + Logistic Regression (`src/routers/tfidf.py`)

### 4.1. Biểu diễn văn bản và kiến trúc mô hình

`TfidfRouter` ([src/routers/tfidf.py](../../../src/routers/tfidf.py)) xây dựng biểu diễn văn bản thuần từ trường `question` bằng `FeatureUnion` kết hợp song song hai không gian TF-IDF:
1. **`word` n-gram (1–2 gram):** `TfidfVectorizer(analyzer="word", ngram_range=(1, 2))` nắm bắt từ vựng và cụm từ toán học.
2. **`char_wb` n-gram (2–5 gram):** `TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))` nắm bắt chuỗi ký tự biên từ, rất phù hợp cho công thức LaTeX, biểu thức đại số và hình thái từ ghép tiếng Việt chưa qua tách từ.

Trên ma trận đặc trưng thưa này, `TfidfRouter` huấn luyện **3 bộ phân loại nhị phân `LogisticRegression` độc lập** cho 3 tầng `local`, `flash`, `pro` với cấu hình đóng băng ban đầu `C=1.0`, `class_weight=None`, `max_iter=1000`, `random_state=42`, ngưỡng mặc định $\tau = 0.5$. Khi một fold huấn luyện chỉ chứa một lớp duy nhất cho một tầng, mô hình lưu hằng số xác suất (`0.0` hoặc `1.0`) để đảm bảo an toàn số học. Router hỗ trợ tuần tự hóa qua `joblib` (`save`/`load`) nhằm phục vụ tích hợp proxy ở tuần 6.

### 4.2. So sánh thiết kế nhị phân độc lập (b) với đa lớp (a)

Trong kế hoạch tuần 3, có hai cách công thức hóa bài toán học giám sát cho R2:
- **Hướng (b) — Ba bộ phân loại nhị phân độc lập (được chọn làm kiến trúc chính):** Học trực tiếp $\hat{P}(y_{i,t} = 1 \mid x_i)$ cho từng tầng $t$. Cách tiếp cận này (1) tương thích trực tiếp với chính sách quét ngưỡng $\tau$ trong `Router.route` để dựng đường cong Pareto mượt theo chi phí–độ chính xác, (2) tận dụng đầy đủ tín hiệu giám sát ở cả 3 tầng thay vì chỉ giữ tầng rẻ nhất, và (3) cho phép biểu diễn trường hợp phi đơn điệu giữa các tầng.
- **Hướng (a) — Một bộ phân loại đa lớp trên nhãn `0/1/2/3` (giữ làm đối chứng bổ sung):** Học phân phối xác suất cộng bằng 1 trên nhãn `cheapest-correct`. Tuy đơn giản về số lượng đầu ra, hướng (a) không phản ánh trực tiếp xác suất đúng biên của từng tầng và đặc biệt nhạy với tình trạng khan hiếm mẫu ở nhãn `2` và `3` (trên 344 nhãn `train` hiện chỉ có `3` mẫu nhãn `2` và `1` mẫu nhãn `3`). So sánh thực nghiệm định lượng giữa (a) và (b) vẫn là hạng mục mở trong kế hoạch tuần 3.

### 4.3. Kết quả chẩn đoán 5-fold GroupKFold OOF trên 344 nhãn `train`

Đánh giá được thực hiện hoàn toàn trên `344` câu `train` `assigned` thuộc `335` nhóm `group_id` (`vimathqa: 100`, `vigsm8k: 89`, `vnhsge: 83`, `math_vi: 72`; `0` dòng `val`/`test`; `0` nhóm cắt ngang fold; `TfidfVectorizer` được fit lại bên trong từng fold train):

| Chính sách / Router | Số câu đúng / 344 | Accuracy | Modeled Total Cost (USD) | Modeled Mean Cost (USD) | Phân bố gọi Local / Flash / Pro |
|---|---:|---:|---:|---:|---|
| `B0_local` | 186 / 344 | 54,07% | $0,00000000 | $0,00000000 | 344 / 0 / 0 (100% / 0% / 0%) |
| `B1_flash` | 338 / 344 | 98,26% | $0,06737790 | $0,00019587 | 0 / 344 / 0 (0% / 100% / 0%) |
| `B2_pro` | 340 / 344 | 98,84% | $0,13936438 | $0,00040513 | 0 / 0 / 344 (0% / 0% / 100%) |
| `Oracle` (`B*`) | 343 / 344 | 99,71% | $0,03899528 | $0,00011336 | 186 / 154 / 4 (54,1% / 44,8% / 1,2%) |
| `R1_tree` (5-fold OOF, $\tau = 0.5$) | 241 / 344 | 70,06% | $0,02767853 | $0,00008046 | 227 / 116 / 1 (66,0% / 33,7% / 0,3%) |
| **`R2_tfidf` (5-fold OOF, $\tau = 0.5$)** | **256 / 344** | **74,42%** | **$0,02974982** | **$0,00008648** | **215 / 129 / 0 (62,5% / 37,5% / 0%)** |

- **ROC-AUC OOF theo từng tầng:**
  - **Local** (`186` đúng / `158` sai): **R2 = `0,6343`** (Brier `0,2361`) so với R1-tree = `0,5757` (Brier `0,2787`).
  - **Flash** (`338` đúng / `6` sai — mất cân bằng rất mạnh): R2 = `0,3368`.
  - **Pro** (`340` đúng / `4` sai — mất cân bằng rất mạnh): R2 = `0,6140`.
- **Chỉ số Pareto v1 chẩn đoán (quét 19 mốc ngưỡng $\tau$ trên OOF `train344`):**
  - `APGR` = **`0,7537`** (`apgr_observed_span` = `0,5043`).
  - `CPT(50%)` = **`0,2896`** (`28,96%` chi phí mô phỏng của `B2_pro`).
  - `CPT(80%)` = **`0,4364`** (`43,64%` chi phí mô phỏng của `B2_pro`).
  - `Acc @ 30% B2` = **`82,27%`** (`0,822674`).
- **Độ trễ điều phối đơn câu (CPU, model fit trên 344 câu train):** `mean = 1,63 ms`, `p50 = 1,50 ms`, `p95 = 2,03 ms` — không đáng kể so với độ trễ trung bình quan sát của các tầng LLM (`B0_local`: `10,17 s`, `B1_flash`: `45,85 s`, `B2_pro`: `14,99 s`, `Oracle`: `27,12 s`).
- **Kiểm chứng:** `141/141` pytest PASS (gồm 35 test cho `TfidfRouter`) và QA độc lập **PASS** (0 CRITICAL/HIGH/MEDIUM).

---

## 5. Router R3 — Embedding Router (`src/routers/embed.py`)

### 5.1. Biểu diễn ngữ nghĩa đa ngữ và cơ chế cache ngoại tuyến

Để khắc phục giới hạn khớp từ bề mặt của TF-IDF, `EmbeddingRouter` ([src/routers/embed.py](../../../src/routers/embed.py)) sử dụng vector nhúng câu đa ngữ (*dense sentence embeddings*), dự kiến đánh giá hai mô hình nền hiểu tốt tiếng Việt và ký hiệu toán: `BAAI/bge-m3` và `intfloat/multilingual-e5-base`.

Để đảm bảo khả năng tái lập và tách biệt suy luận nặng khỏi vòng lặp thực nghiệm:
- Vector nhúng được cung cấp thông qua cơ chế cắm ngoài `embedding_cache` (nạp ngoại tuyến bằng `load_embedding_cache(npy_path, ids_path)` hỗ trợ danh sách khóa `.json`, `.npy` hoặc tệp văn bản từng dòng) và/hoặc hàm `encoder(questions) -> np.ndarray`.
- Khi import hoặc chạy kiểm thử, mô-đun **không bao giờ tự động tải trọng số từ mạng**.

### 5.2. Chuẩn hóa đặc trưng và ghép 22 đặc trưng thủ công

Với mỗi câu hỏi $x_i$ có vector embedding $e_i \in \mathbb{R}^d$:
1. **Chuẩn hóa L2:** Mỗi vector được đưa về đơn vị $\tilde{e}_i = e_i / \|e_i\|_2$ (có bảo vệ số học cho vector chuẩn 0 bằng cách đặt mẫu số an toàn là `1.0`).
2. **Ghép đặc trưng thủ công (`use_manual_features=True`):** Trích 22 đặc trưng văn bản từ `src/features.py`, chuẩn hóa về trung bình 0 và phương sai 1 bằng `StandardScaler` **chỉ fit trên tập huấn luyện bên trong `fit()`**, sau đó ghép ngang:
   $$z_i = \left[\, \tilde{e}_i \;\Vert\; \text{StandardScaler}(f_{\text{manual}}(x_i)) \,\right] \in \mathbb{R}^{d + 22}.$$
   Thiết kế này ngăn rò rỉ thống kê từ tập kiểm chứng/kiểm thử vào bộ chuẩn hóa.

### 5.3. Ba đầu phân loại nhị phân độc lập

Tương tự R2, `EmbeddingRouter` huấn luyện 3 bộ phân loại nhị phân độc lập cho 3 tầng `local`, `flash`, `pro` với 3 lựa chọn đầu ra (`HEADS`):
1. **`logreg`:** `LogisticRegression(C=1.0, class_weight=None, max_iter=1000, random_state=42)` — tuyến tính, ổn định với dữ liệu cỡ vừa.
2. **`mlp`:** `MLPClassifier(hidden_layer_sizes=(hidden_dim,), alpha=mlp_alpha, max_iter=mlp_max_iter, random_state=42)` (mặc định 1 lớp ẩn `hidden_dim=128`, `mlp_alpha=1e-4`, `mlp_max_iter=500`) — nắm bắt tương tác phi tuyến giữa embedding và 22 đặc trưng thủ công.
3. **`knn`:** `KNeighborsClassifier(n_neighbors=min(n_neighbors, n_train_samples), weights=knn_weights)` (mặc định `n_neighbors=15`, hỗ trợ `weights="distance"` hoặc `"uniform"` để ước lượng trực tiếp tỷ lệ láng giềng đúng trên từng tầng).

Cả ba đầu phân loại đều hỗ trợ fallback an toàn cho fold đơn lớp, kẹp xác suất đầu ra vào $[0, 1]$, và tuần tự hóa qua `joblib` (`save`/`load`) chỉ lưu cấu hình, `estimators_`, `scaler_` và `embedding_dim_` (không pickle `encoder` hay `embedding_cache`).

### 5.4. Hiệu chỉnh xác suất nội bộ và kết quả thực tế với `BAAI/bge-m3`

- **Encode thực tế (`BAAI/bge-m3`, Kaggle Tesla T4):** Toàn bộ `2.995` câu hỏi đã được mã hóa một lần thành ma trận chuẩn hóa L2 `(2995, 1024)` `float32` (`data/processed/emb_bge-m3.npy`, SHA-256 `f551a9da...`) trong `52,02 s`. Độ trễ đơn câu đo được: GPU T4 `p50 = 20,98 ms` (`p95 = 34,14 ms`), CPU `p50 = 332,89 ms` (`p95 = 496,30 ms`).
- **Đối chiếu 8 router (5-fold `GroupKFold` OOF, `n = 358 train`, 0 `val`/`test`, `scripts/audit_r3_embed.py`):**
  - `R3_bge_knn20` (`n_neighbors=20`, không ghép 22 đặc trưng) đạt đường cong Pareto tốt nhất: `APGR = 0,7601`, `CPT-80 = 0,3699` (vượt `R2_tfidf_binary` `0,7562` / `0,4194` và `R1_tree` `0,7161` / `0,4510`).
  - `R3_bge_mlp` đạt phân biệt cao nhất trên cả 3 tầng (`AUC Local = 0,6832`, `Flash = 0,5985`, `Pro = 0,6610`) và `Acc @ tau=0,5 = 80,73%`, nhưng xác suất thô quá sắc (`ECE-10 = 0,3035`, `Brier = 0,3322`) nên không chạm được mốc `CPT-80` trong $\tau \le 0,95$.
  - Ghép 22 đặc trưng thủ công (`+feat`) làm giảm nhẹ `AUC Local` và `APGR` ở cả 3 head trên cỡ mẫu `n = 358` đồng thời tăng ~2,2–2,6 ms CPU.
- **Hiệu chỉnh xác suất (`calibration="sigmoid"` / `"isotonic"`, `n = 366 train` OOF, `scripts/audit_r3_calibration.py`):**
  - `EmbeddingRouter` hỗ trợ `CalibratedClassifierCV` lồng bên trong `fit()` dùng `StratifiedKFold(shuffle=True, random_state=42)` (tránh dịch chuyển miền theo thứ tự nguồn trong nội bộ fold và đảm bảo 0 rò rỉ dữ liệu).
  - **Platt scaling (`R3_bge_mlp_sigmoid`)** giảm Local `ECE-10` **16,4×** (`0,3035 -> 0,0185`), giảm Local Brier **29,0%** (`0,3322 -> 0,2359`), nâng `APGR` thêm `+0,0578` (`0,6861 -> 0,7439`) và mở khóa **`CPT-80 = 0,3829`** — tốt nhất trong 5 mô hình đối chiếu (so với `None` khi chưa hiệu chỉnh, `0,4204` ở `isotonic`, `0,4349` ở `R2_tfidf_binary` và `0,4390` ở `R3_bge_knn20`).
  - Kiểm thử đơn vị: `71/71` tests PASS trong [tests/test_embed_router.py](../../../tests/test_embed_router.py).

---

## 6. Router nâng cao (R4–R7), chuỗi suy luận và kiến trúc hệ thống

### 6.1. Router R6 — Cascade & Hybrid Predictive-Cascade (`src/routers/cascade.py`)

Phục vụ **RQ2** (so sánh *predictive routing* với *cascade* trên Toán tiếng Việt), `src/routers/cascade.py` triển khai khung mô phỏng cascade có cộng dồn chi phí và độ trễ thực tế qua mọi tầng đã gọi:
- **Cascade thuần (`tau_skip_local = 0`):** luôn gọi tầng 0 (`local`) trước; chấp nhận kết quả nếu trích được đáp án hợp lệ (`pred_local` không rỗng) và xác suất tin cậy $P(\text{local}) \ge \tau_{\text{local}}$; ngược lại leo thang sang `flash` (cộng dồn `cost_local + cost_flash` và `latency_local + latency_flash`), rồi sang `pro` nếu chưa đạt ngưỡng $\tau_{\text{flash}}$.
- **Cascade lai — Cách C (`tau_skip_local > 0`):** dùng bộ dự đoán (R2/R3) để bỏ qua tầng `local` đối với các câu rõ ràng khó ($P(\text{local}) < \tau_{\text{skip}}$), tránh lãng phí độ trễ CPU local cho các câu chắc chắn phải leo thang lên cloud.
- **Đánh đổi cốt lõi:** cascade có thể giữ chi phí thấp khi `local` miễn phí, nhưng chịu **độ trễ cộng dồn cao hơn** trên các câu bị leo thang nhiều tầng.

### 6.2. Router R7 — Cost-Aware Thresholding & Constrained Policy (`src/routers/threshold.py`)

Phục vụ tối ưu hóa trực tiếp theo ràng buộc vận hành:
- **Chọn ngưỡng theo ngân sách (`select_threshold_under_budget`):** tối đa hóa accuracy với ràng buộc chi phí mô phỏng $\le X$ USD / 1.000 câu.
- **Chọn ngưỡng theo mục tiêu chất lượng (`select_threshold_for_target_accuracy`):** tối thiểu hóa chi phí mô phỏng với ràng buộc accuracy $\ge$ mục tiêu (ví dụ $\ge 95\%$ accuracy của `B2_pro`).
- **Cost-sensitive utility routing (`CostAwareThresholdRouter`):** với chi phí chuẩn hóa $\tilde{c}_t = c_t / \max_k c_k$, chọn tầng tối đa hóa hàm lợi ích:
  $$\hat{t}(x) = \arg\max_{t \in \{0,1,2\}} \big[\, \hat{P}(\text{đúng}_t \mid x) - \lambda \cdot \tilde{c}_t \,\big],$$
  trong đó $\lambda \ge 0$ điều chỉnh trực tiếp mức đánh đổi giữa độ chính xác và chi phí (khi $\lambda = 0$ tối đa hóa accuracy thuần; tăng $\lambda$ dịch chuyển dần về các tầng rẻ hơn).

### 6.3. Prompt Chaining (`C0–C3`, `C2-mix` — `src/chains/`) & Math-Safe Semantic Cache (`src/cache.py`)

- **Prompt Chaining (`src/chains/chain.py`, `src/chains/prompts/`):** phục vụ **RQ3** trên các câu hỏi khó:
  - `C0` (zero-shot trực tiếp) và `C1` (CoT một lượt) dùng làm baseline chuỗi đơn.
  - `C2` (`Analyze → Solve → Verify(↺ tối đa 2)`) tách rõ bước phân tích dạng bài/kế hoạch (JSON), giải chi tiết, và kiểm tra từng bước/thế ngược (JSON `{hop_le, loi}`); khi `hop_le=false` sẽ chèn mô tả lỗi vào lượt `Solve` kế tiếp. Biến thể **`C2-mix`** dùng `flash` cho `Analyze`/`Verify` và chỉ dùng `pro` cho `Solve` để giảm chi phí.
  - `C3`/`C3-mix` thêm bước `Tutor` viết lại theo chế độ `hint` (gợi mở, không lộ đáp án) hoặc `full` (giải thích sư phạm đầy đủ). Mọi prompt render bằng `.replace(...)` để bảo toàn tuyệt đối ngoặc nhọn LaTeX (`\frac{...}{...}`).
- **Math-Safe Semantic Cache (`src/cache.py`):** kết hợp exact normalized-text lookup và tìm kiếm cosine trên vector embedding chuẩn hóa L2 ($\ge \theta$, mặc định `0,95`), đi kèm bộ lọc **bắt buộc khớp chữ ký số (`require_same_numbers=True`)** nhằm ngăn lỗi trả sai đáp án khi hai bài toán có lời văn gần giống hệt nhưng khác một con số. Đo trên 1.000 vector `BAAI/bge-m3`: độ trễ tra cứu CPU `p50 = 0,094 ms`, `p95 = 0,127 ms`.

### 6.4. Router R4 — PhoBERT CPU Inference

[Notebook huấn luyện trên Kaggle](../../../notebooks/kaggle_train_phobert_template.ipynb) sử dụng `vinai/phobert-base-v2` với ba đầu phân loại nhị phân độc lập. Hàm mất mát entropy chéo nhị phân (BCE) cho từng đầu cho phép ước lượng riêng `P(local)`, `P(flash)` và `P(pro)` theo định nghĩa ở mục 1.3. Khâu tách từ tiếng Việt giữ nguyên công thức LaTeX, số và ký tự `\$` đã thoát.

[Mô-đun suy luận trên CPU](../../../src/routers/phobert.py) chỉ nhập `torch`, `transformers` và `pyvi` khi cần, nạp checkpoint cục bộ với `local_files_only=True` và hỗ trợ hiệu chỉnh xác suất bằng *temperature scaling* trước phép sigmoid. Hàm `benchmark_latency_ms` đo độ trễ suy luận theo mili giây.

**Trạng thái.** Khung offline đã qua [57/57 kiểm thử đơn vị](../../../tests/test_phobert_router.py) (PASS). Chưa có checkpoint PhoBERT thực từ Kaggle và chưa đánh giá trên `val`.

### 6.5. Router R5 — LLM-as-Router

[R5](../../../src/routers/llm_router.py) dùng 6 ví dụ *few-shot* thuộc `train` của bản phát hành V2, với 0 ví dụ trùng `val` hoặc `test`. Phương thức `.replace` chèn câu hỏi vào prompt và giữ nguyên dấu ngoặc nhọn trong LaTeX. Prompt yêu cầu một đối tượng JSON theo mẫu `{"difficulty": 1-5, "reason": "..."}`, trong đó `difficulty` là một số nguyên từ 1 đến 5.

Ở ngưỡng `τ=0,5`, điểm khó 1–2 dẫn đến `local`, 3 đến `flash` và 4–5 đến `pro`. Nếu lời gọi mô hình thất bại hoặc không đọc được điểm hợp lệ, R5 luôn chọn `pro` ở mọi ngưỡng, kể cả `τ=0,0`. Hệ thống ghi riêng chi phí và độ trễ của lần định tuyến với các giá trị thiếu được giữ nguyên là `None`.

**Trạng thái.** Khung offline đã qua [39/39 kiểm thử đơn vị](../../../tests/test_llm_router.py) (PASS). Chưa chạy R5 trực tiếp trên `val`. [Báo cáo kiểm thử R4, R5 và runner](../../2026-12-13/reports/160719-346238-label-chunks61-63-and-week4-5-run-chains-r4-r5-offline-prep.md) ghi nhận kết quả sau khi sửa các lỗi phát hiện trong quá trình rà soát.

### 6.6. Runner chuỗi câu khó và kiến trúc hệ thống Tuần 6–7

**Thí nghiệm trên câu khó.** [Runner](../../../scripts/run_chains.py) chọn câu có nhãn 2–3 và chỉ ghi nối tiếp vào tệp JSONL để có thể tiếp tục từ lần chạy trước. Chạy trực tiếp trên `test` cần cờ `--confirm-live-test`. Khi gặp `usage_missing` hoặc `prior_attempt_usage_unknown`, runner chuẩn hóa số liệu sử dụng chưa xác định về `None`. Hai tỷ lệ cùng đếm số câu nhãn 3 mà chuỗi giải đúng. Mẫu số của `label3_rescue_rate` gồm toàn bộ câu nhãn 3, còn `label3_rescue_rate_graded` chỉ tính các câu nhãn 3 có kết quả chấm xác định.

**Luồng xử lý tại proxy.** [Pipeline](../../../proxy/pipeline.py) tra cứu `SemanticCache` riêng cho `full` và `hint` với `require_same_numbers=True`. Nếu không tìm thấy kết quả phù hợp, `Router` chọn tầng mô hình hoặc chuỗi suy luận (`C2-mix`/`C3-mix`). [RequestStore](../../../proxy/store.py) lưu bản ghi yêu cầu trong SQLite. [API tương thích OpenAI](../../../proxy/app.py) trả thông tin định tuyến trong trường `x_router` của phản hồi `POST /v1/chat/completions` và cung cấp hai điểm cuối `/stats` và `/health`.

**Trình diễn và đo lường.** [Ứng dụng Gradio](../../../demo/app.py) chỉ nạp Gradio khi cần, có 3 thẻ và 10 câu mẫu, trong đó 1 câu lặp lại để minh họa việc sử dụng kết quả đã lưu. Hàm `compare_auto_vs_pro` chạy song song hai phương án định tuyến tự động và luôn dùng Pro. [Khung benchmark trực tiếp](../../../eval/benchmark_live.py) yêu cầu xác nhận trước khi chạy trên `test` theo quy trình đánh giá một lần. Khung này ước lượng khoảng tin cậy 95% bằng bootstrap với `seed=42`, đối chiếu mô phỏng với số đo trực tiếp qua `compare_sim_vs_live` và xuất 3 đồ thị bằng backend `Agg`.

**Phân tích Tuần 7.** [Khung phân tích lỗi](../../../eval/error_analysis.py) lập ma trận nhầm lẫn giữa tầng dự đoán và nhãn thật, phân biệt chọn tầng quá thấp (*under-route*) và quá cao (*over-route*), đồng thời khảo sát tính phi đơn điệu giữa các tầng. Mẫu được chọn để xem xét thủ công có trạng thái ban đầu `not_reviewed`. [Khung ablation](../../../eval/ablation.py) hỗ trợ 5 thí nghiệm gồm đường cong học theo nhóm bài, thay đổi tập đặc trưng, so sánh 2 với 3 tầng, lần lượt giữ lại một nguồn để đánh giá (*leave-one-source-out*) và phân tích độ nhạy theo giá Pro.

---

## 7. Kiểm soát rò rỉ dữ liệu và Trạng thái hiện hành

### 7.1. Cơ chế chống rò rỉ 3 lớp

1. **Tách nhóm bài toán (`group_id`):** Bộ dữ liệu V2 (`2.995` câu / `2.932` nhóm: `2.008 train`, `493 val`, `494 test`) bảo toàn nguyên vẹn nhóm bài trong cùng một split (0 nhóm cắt ngang split). Mọi đánh giá chéo nội bộ trên `train` đều dùng 5-fold `GroupKFold` theo `group_id`, đảm bảo 0 `group_id` xuất hiện đồng thời ở fold huấn luyện và fold kiểm tra.
2. **Cách ly `val` và `test`.** Các chẩn đoán định tuyến chỉ sử dụng nhãn `train` có sẵn ở từng thời điểm. Việc mã hóa trước 2.995 câu hỏi ở mục 5.4 chỉ tạo đặc trưng. Chưa dùng nhãn `val` hoặc `test` để huấn luyện hay đánh giá router.
3. **Cách ly đặc trưng và tiền xử lý:** Chỉ chuỗi `question` được phép làm đầu vào của mọi router. Mọi bộ biến đổi phụ thuộc dữ liệu (`TfidfVectorizer`, `StandardScaler`) đều chỉ được `fit` trên tập huấn luyện của từng fold.

### 7.2. Trạng thái ngày 2026-12-13 và điều kiện nghiệm thu

| Hạng mục | Trạng thái hiện tại | Yêu cầu để khép lại |
|---|---|---|
| Thu thập nhãn `LABEL-01` | Sau chunk 95, **698 / 2.995** câu hỏi có nhãn định tuyến (`698 train`, `0 val`, `0 test`; `0: 372 / 1: 316 / 2: 7 / 3: 3`, `manual_blocked: false`, `2` slot đã defer có kiểm toán). Còn `2.297` câu chưa có nhãn xác định. | Làm mới Free-plan evidence (sau `21:50+07` ngày 13/12) và tiếp tục thu/kiểm tra nhãn cho cả ba tập. |
| Khung mã nguồn Tuần 3–7 | Toàn bộ khung đã được triển khai và kiểm thử offline. Các kết quả chẩn đoán định tuyến hiện chỉ thuộc `train`. | Đánh giá trên dữ liệu có nhãn theo từng giai đoạn. |
| Router R1–R7 | Chưa có checkpoint PhoBERT thực từ Kaggle. Chưa đánh giá trên `val`, kể cả R5 trực tiếp. | Huấn luyện R4, so sánh các biến thể và chọn siêu tham số, ngưỡng $\tau$ trên `val` khi đủ nhãn. |
| Chuỗi suy luận, proxy và benchmark | Chưa chạy trực tiếp chuỗi, proxy hoặc benchmark. | Đo trên `val`, gồm thí nghiệm chuỗi cho nhãn 2–3. Cố định cấu hình trước khi dùng `test`. |
| Đánh giá cuối và phân tích Tuần 7 | Chưa đánh giá trên `test`. Chưa có kết quả phân tích lỗi và ablation trên tập này. | Đánh giá `test` đúng một lần với khoảng tin cậy bootstrap 95%, sau đó phân tích lỗi và báo cáo kết quả. |
