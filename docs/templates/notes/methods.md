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

## 8. Bổ sung đặc tả theo mã nguồn — AP5006

Phần này bổ sung, không thay thế hay xác nhận lại các số liệu và trạng thái lịch sử ở trên. Phạm vi là đọc mã nguồn R4–R7, chain và cache; không chạy huấn luyện, suy luận mô hình, benchmark hay chọn ngưỡng trên dữ liệu. Các con số dưới đây là **tham số hoặc hằng số trong code**, không phải kết quả thực nghiệm. Đặc biệt, ngưỡng mặc định không đồng nghĩa với ngưỡng đã được tối ưu.

### 8.1. R4 — PhoBERT: đầu ra độc lập và tham số suy luận

Nguồn: `src/routers/phobert.py`, các hàm `segment_vietnamese_for_phobert`, `_load_local_checkpoint`, `predict_proba` và lớp `PhoBERTRouter`.

- Mặc định: `max_length=256`, `batch_size=16`, `word_segment=True`, `device="cpu"`, `backend="pytorch"`, `temperature=1.0`. `max_length` tối thiểu 8, batch tối thiểu 1, nhiệt độ phải hữu hạn và dương. Code này thực hiện inference, không tự huấn luyện hoặc tự fit nhiệt độ.
- Khi bật tách từ, chỉ các đoạn văn xuôi được chuyển cho segmenter; các đoạn toán được regex nhận diện được giữ nguyên. Nếu không truyền segmenter và không nạp được `pyvi`, phần văn xuôi chỉ được chuẩn hóa khoảng trắng. Đây là cơ chế bảo toàn theo bộ nhận diện, không phải chứng minh nhận diện mọi biểu thức toán.
- Checkpoint được nạp lười từ thư mục cục bộ; khởi tạo có khóa theo instance. Có ba backend `pytorch`, `pytorch_int8` (lượng tử hóa động các lớp Linear) và `onnx` (CPUExecutionProvider); hai backend sau chỉ nhận `device="cpu"`. Tokenizer thực hiện padding/truncation theo `max_length`. Có thể tiêm `logits_fn` để kiểm thử mà không nạp checkpoint.
- Với logit $z_{i,t}$, điểm đầu ra là $p_{i,t}=\sigma(z_{i,t}/T)$, $t\in\{0,1,2\}$. Ba điểm **không qua softmax, không buộc tổng bằng 1**. `predict_proba` yêu cầu ma trận logits hữu hạn có đúng dạng `(batch, 3)`, trả ma trận `(n, 3)`; batch rỗng trả `(0, 3)`.
- R4 không có selector ngưỡng riêng trong file này: kế thừa chính sách ngưỡng đã mô tả ở mục 1.3 (tầng đầu tiên đạt $p_{i,t}\ge\tau$, nếu không có thì Pro). `temperature` thay đổi điểm, còn $\tau$ thay đổi quyết định; code không tự tìm cặp tối ưu. `benchmark_latency_ms` là công cụ đo, không phải bằng chứng đã benchmark checkpoint thật trong đợt này.

### 8.2. R5 — LLM-judge độ khó, không phải bộ chấm đáp án

Nguồn: `src/routers/llm_router.py`, `build_difficulty_prompt`, `parse_difficulty_json`, `difficulty_to_proba`, `LLMRouter.route_with_telemetry`.

- Mặc định `router_tier="flash"`; client factory có thể thay thế. Prompt yêu cầu đánh giá đề bài, **không giải bài**, sử dụng các trường `question`, `difficulty`, `reason` của ví dụ. Ví dụ được kiểm và sao chép bất biến khi khởi tạo; các trường thừa như đáp án không được render. Việc xác nhận provenance/split thuộc kiểm toán dữ liệu riêng, không được constructor tự chứng minh.
- Điểm khó hợp lệ là số nguyên 1–5, không nhận bool. Parser nhận một đối tượng JSON (có thể kèm văn xuôi hoặc một code fence), loại cấu trúc mơ hồ/khóa trùng/hằng JSON không chuẩn; `reason` không phải chuỗi được trả về `None`, nhưng không tự làm mất điểm khó hợp lệ.
- Ánh xạ heuristic cố định để quét ngưỡng, **chưa phải xác suất đã hiệu chỉnh thực nghiệm**:

| difficulty | $p_{local}$ | $p_{flash}$ | $p_{pro}$ |
|---|---:|---:|---:|
| 1 | 1.0 | 1.0 | 1.0 |
| 2 | 0.75 | 1.0 | 1.0 |
| 3 | 0.25 | 0.75 | 1.0 |
| 4 | 0.0 | 0.25 | 0.75 |
| 5 | 0.0 | 0.0 | 0.5 |

- Với rating hợp lệ, `route` chọn tầng chỉ số nhỏ nhất đạt $p_t\ge\tau$; không có tầng đạt thì Pro. Vì thế ánh xạ dễ/vừa/khó sang Local/Flash/Pro ở $\tau=0.5$ không phải quy tắc bất biến khi thay $\tau$ (ví dụ điểm 4 ở $\tau=0$ có thể chọn Local). Với lỗi client hoặc parse, `route` **luôn** chọn Pro, kể cả $\tau=0$; không suy quyết định lỗi chỉ từ vector fallback `(0,0,1)` của `predict_proba`.
- Mỗi lần `predict_proba`/`route_with_telemetry` đều thực hiện rating, không có memoization câu hỏi trong lớp này. Telemetry của lời gọi trả trực tiếp theo request, tách khỏi lịch sử chẩn đoán; token/cost không biết giữ `None`. `usage_missing` làm token và cost chưa biết; `prior_attempt_usage_unknown` làm cost chưa biết dù có usage của lần hiện tại. Không quy lỗi router thành nhãn đúng/sai của bài toán.

### 8.3. R6 — Điều kiện chuyển tầng và kế toán cascade

Nguồn: `src/routers/cascade.py`, `simulate_cascade_on_logs`, `sweep_cascade_thresholds`, `run_self_consistency_cascade`, `run_self_verify_cascade`.

**Replay trên log.** Mặc định `tau_accept_local=0.5`, `tau_accept_flash=0.5`, `tau_skip_local=0.0`, `require_nonempty_pred=True`. Đặt $\epsilon=10^{-12}$ như `_TOL`. Nếu có $p_L$ và $p_L<\tau_{skip}-\epsilon$, bỏ Local và bắt đầu ở Flash. Nếu không bỏ, gọi Local và chấp nhận khi đáp án không rỗng (trừ khi tắt kiểm này) **và** $(p_L\text{ không được cung cấp}\;\lor\;p_L\ge\tau_L-\epsilon)$. Flash dùng cùng điều kiện với $p_F,\tau_F$ khi Local chưa được chọn. Nếu vẫn không được chọn, Pro là tầng cuối, không có kiểm ngưỡng chấp nhận bổ sung.

Điểm quan trọng so với mô tả rút gọn mục 6.1: **khi không truyền vector xác suất, kiểm tin cậy của tầng đó được bỏ qua**, chứ không tự suy ra $P$ từ nội dung đáp án. `correct_*` chỉ dùng tính accuracy của tầng cuối sau quyết định, không dùng làm tín hiệu chấp nhận. Hàm cộng cost và latency của **mọi tầng thực sự đi qua**; thiếu cost/latency hữu hạn không âm ở tầng đã đi qua sẽ báo lỗi, không coi là miễn phí. Cost replay mang `cost_basis="modeled_non_billed"`.

`sweep_cascade_thresholds` chỉ quét $\tau_L$; lưới mặc định $\{0,0.05,\ldots,1\}$, giữ $\tau_F=0.5$ và $\tau_{skip}$ theo đối số. Hàm trả DataFrame để so sánh, **không tự chọn ngưỡng thắng** và không đồng thời tối ưu ba ngưỡng.

**Hai cơ chế cascade gọi generator khác với replay xác suất:**

- Self-consistency mặc định `k=3`, `min_votes=2`, `temperature=0.7`: gọi đủ $k$ mẫu ở từng tầng, trích/chuẩn hóa đáp án rồi nhận nếu một đáp án đạt số phiếu tối thiểu; nếu chưa đạt thì Local → Flash → Pro. Phiếu hòa giữ đáp án gặp trước. Lời gọi có lỗi tường minh không được bỏ phiếu nhưng vẫn tính lượt gọi và telemetry. Hết Pro mà chưa đồng thuận dùng đáp án trích từ phản hồi Pro không lỗi cuối cùng, hoặc `None`; đây không phải chứng nhận đúng.
- Self-verify: ở Local và Flash, gọi giải rồi gọi kiểm ở **cùng tầng**, prompt kiểm gồm đề gốc và lời giải; chỉ chấp nhận khi parser nhận `CÓ` và đáp án không rỗng, không có lỗi tường minh. `KHÔNG`/không đọc được verdict thì chuyển tầng. Pro kết thúc không có lượt kiểm tiếp theo. Lượt kiểm vẫn được ghi ngay cả khi lượt giải lỗi/rỗng.
- Các đường generator tổng hợp cost/latency từ metadata từng lượt, gồm cả kiểm và mẫu lỗi; không phải wall-clock end-to-end. Nếu có lượt chưa biết latency thì `latency_s=None`, còn `known_latency_s` và `unknown_latency_count` giữ phần quan sát được; cost chưa biết lan truyền thành `None`.

### 8.4. R7 — Công thức chọn $\tau$, utility và calibration

Nguồn: `src/routers/threshold.py`, `_extract_sweep_records`, `select_threshold_under_budget`, `select_threshold_for_target_accuracy`, `CostAwareThresholdRouter`, `CalibratedRouter`.

Gọi $G$ là tập ngưỡng có metric hợp lệ trong bảng sweep được truyền vào, $A(\tau)$ là accuracy trong bảng, $C(\tau)$ là chi phí USD/1.000 câu. Các selector **không tự tạo bảng sweep, không gọi mô hình và không tự chia train/val/test**:

$$\tau_B=\arg\max_{\tau\in G:\ C(\tau)\le B+\epsilon} A(\tau),\qquad
\tau_a=\arg\min_{\tau\in G:\ A(\tau)\ge a-\epsilon} C(\tau),\quad \epsilon=10^{-12}.$$

- Với ngân sách $B$, hòa accuracy chọn cost thấp hơn, sau đó $\tau$ nhỏ hơn. Với mục tiêu $a$, hòa cost chọn accuracy cao hơn, sau đó $\tau$ nhỏ hơn. Nếu không có ứng viên, trả `feasible=False` cùng ngưỡng/metric `None`, không tự nới ràng buộc.
- `cost_mean_usd` và legacy `cost_usd` được hiểu là USD/câu; `cost_total_usd` phải chia cho `scope_rows` hoặc `n_rows` nguyên dương, rồi nhân 1.000. Nếu có nhiều cột cost, chúng phải nhất quán (dung sai tương đối `1e-9`, tuyệt đối `1e-12` USD/câu); các số dòng mâu thuẫn hoặc đơn vị cost mâu thuẫn gây lỗi. Metric không hợp lệ/không biết khiến hàng không đủ điều kiện, không thay bằng 0 hoặc âm thầm dùng cột cost khác.
- Utility router dùng $u_t=p_t-\lambda\tilde c_t$, chọn `np.argmax(u)`; hòa chọn **chỉ số tầng đầu tiên**, không sort lại theo cost người dùng truyền vào. Mặc định `tier_costs=(0.0,0.000192,0.000399)` là chi phí tham chiếu trong code, không phải giá đã xác minh hay hóa đơn; $\tilde c_t=c_t/\max c$ (mọi cost bằng 0 thì vector chuẩn hóa bằng 0). `route(..., threshold)` dùng đối số này làm **$\lambda\in[0,1]$**, không phải ngưỡng chấp nhận $\tau$; `route_with_lambda` nhận mọi $\lambda$ hữu hạn không âm.
- `CalibratedRouter` fit bộ hiệu chỉnh riêng từng tầng trên các hàng được truyền vào, không fit lại base router. Platt (mặc định) fit LogisticRegression trên logit điểm, hoặc isotonic fit trực tiếp trên điểm. Nhãn thiếu/`skipped_cascade` bị bỏ; không có nhãn hợp lệ thì giữ điểm gốc, chỉ một lớp thì trả hằng lớp đó. Metadata ghi số tổng/hợp lệ/bỏ/âm/dương và fallback. Code không tự kiểm split hoặc tự chọn giữa Platt và isotonic.

### 8.5. Chain — Hợp đồng Analyze / Solve / Verify / Tutor

Nguồn: `src/chains/chain.py`, `run_chain`, `_valid_analysis`, `_render_prompt`, `_invoke_step`, `StepTrace`, `ChainResult`.

Mặc định `config="C2"`, `solve_tier="pro"`, `aux_tier="flash"`, `tutor_mode="full"`, `max_verify_retries=2`. C0/C1 là một lời gọi zero-shot/CoT ở solve tier. C2/C3 dùng solve tier cho Analyze/Solve/Verify; C2-mix/C3-mix chỉ chuyển Analyze và Verify sang aux tier. Tutor luôn ở solve tier. Tham số và prompt file cần dùng được kiểm/nạp trước dispatch; template được giữ cục bộ trong suốt invocation.

| Bước | Đầu vào, đầu ra và điều kiện chuyển tiếp trong code |
|---|---|
| Analyze | Nhận đề bài; JSON phải có **đúng** ba khóa `dang_bai`, `kien_thuc`, `ke_hoach`. Khóa đầu là chuỗi không trắng; hai khóa còn lại là danh sách không rỗng các chuỗi không trắng. Lỗi transport/JSON/schema kết thúc chuỗi, không gọi Solve. Schema chỉ kiểm cấu trúc hữu ích, không chứng nhận kế hoạch toán đúng. |
| Solve | Nhận đề bài, JSON Analyze đã serialize và feedback của lần Verify trước nếu có; trả văn bản lời giải không rỗng. Lỗi giải kết thúc, không kiểm nội dung lỗi hoặc dùng lại lời giải của lần trước. |
| Verify | Nhận đề gốc và lời giải hiện tại; cần `hop_le` là bool thực. Nếu có `loi`, giá trị phải là chuỗi. `true` kết thúc thành công; `false` đưa `loi` hoặc thông báo mặc định vào lượt Solve kế tiếp. Verdict thiếu/sai kiểu, JSON không hợp lệ hoặc lỗi transport cho trạng thái chưa biết và dừng retry. |
| Tutor | Chỉ C3/C3-mix và chỉ khi Verify là `True`: nhận đề, lời giải và mode `full`/`hint`, trả bản viết lại. Lỗi Tutor làm `final_text=None`, mode đã áp dụng trở về `None`. Việc không lộ đáp án ở hint là yêu cầu prompt, không có bộ chứng minh/ngăn lộ đáp án độc lập trong engine. |

`max_verify_retries=r` cho tối đa $r+1$ cặp Solve/Verify sau một Analyze (mặc định tối đa 3 cặp, **không phải tổng cộng 2 lượt Verify**). `verify_loops` đếm số lượt Verify thực sự, còn `total_calls=len(traces)` đếm cả lời gọi lỗi đã ghi. C2 có thể trả lời giải cuối dù Verify false/unknown; caller phải đọc `verify_passed`. C3 khi chưa Verify thành công giữ `solved_text` cho chẩn đoán nhưng `final_text` là thông báo chưa thể tạo hướng dẫn, không gọi Tutor.

Khác mô tả lịch sử `.replace(...)` ở mục 6.3, `_render_prompt` hiện dùng regex thay đúng các slot có tên **trong template gốc một lần**, không thay tiếp nội dung vừa chèn; giữ dấu ngoặc LaTeX/JSON và backslash trong dữ liệu. Mỗi `StepTrace` giữ step/tier/attempt/text/JSON/error và token/cost/latency tùy chọn; `ChainResult` phân biệt lời giải gốc với văn bản cuối, trạng thái Verify và traces. Tổng từng trường telemetry chỉ xác định khi mọi thành phần hợp lệ, nếu thiếu thì `None`. Không đồng nhất Verify thành công với correctness theo gold hoặc nhãn routing.

### 8.6. Cache — Cơ chế dùng $\theta$ và giới hạn việc chọn ngưỡng

Nguồn: `src/cache.py`, `SemanticCache.__init__`, `put`, `get`, `_exact_math_key`, `extract_number_signature`, `_l2_normalize`.

- $\theta$ chính là `threshold` do caller truyền, mặc định `0.95`, phải là số thực hữu hạn trong `[0,1]`, không nhận bool. `require_same_numbers=True` mặc định. **File này không có hàm fit, sweep, hàm mục tiêu hay selector tự chọn $\theta$**: cách chọn đang có trong implementation là nhận cấu hình hoặc dùng mặc định. Vì vậy không thể gọi `0.95` là ngưỡng tối ưu trên val, không có $\theta^*$ thực nghiệm để báo trong ghi chú này. Việc chọn và khóa ngưỡng dựa trên một đánh giá riêng chưa được thực hiện trong AP5006.
- Tra cứu exact trước bằng khóa chỉ gộp khoảng trắng, **giữ hoa/thường** và ký hiệu; exact hit bỏ qua encoder và ngưỡng semantic. `normalize_math_text` có lowercase là trường legacy, không phải khóa exact an toàn đang dùng. Đây là chi tiết cần phân biệt với cách gọi rút gọn “exact normalized-text” ở mục 6.3.
- Nếu exact miss và có vector/có encoder cùng các hàng semantic, chuẩn hóa L2 vector thực hữu hạn khác 0, tính $s_j=\langle\hat e(x),\hat e(q_j)\rangle$. Duyệt giảm dần theo điểm thô, chấp nhận ứng viên đầu thỏa $s_j\ge\theta-10^{-12}$ và (nếu bật guard) chữ ký số bằng nhau. Nếu ứng viên điểm cao khác số, tiếp tục thử ứng viên sau, không kết luận miss ngay. Điểm công bố được clip về `[-1,1]`, nhưng xếp hạng/quyết định dùng điểm tính gốc. Không quy định tie-break ngữ nghĩa riêng ngoài thứ tự `np.argsort(...)[::-1]`.
- Chữ ký số là tuple theo thứ tự xuất hiện, nhận cả số gắn vào định danh/chỉ số dưới; đổi dấu phẩy thập phân thành chấm, giữ khác biệt dấu `-` và `−`. Đây là guard từ vựng, không phân tích phép trừ hay chứng minh tương đương toán. **Cùng số và cosine cao vẫn có thể khác bài/khác đáp án**; không nên suy “math-safe” là bảo đảm không có false hit.
- Không có vector để so khớp thì miss; `put` thay toàn bộ payload theo cùng khóa exact, dùng snapshot copy-on-write để lookup đồng thời thấy dữ liệu nhất quán. Khóa hiện không chứa model/config/tutor mode; caller phải tự cách ly namespace nếu cần. Cache không kiểm correctness của đáp án và không chống nhiều request miss đồng thời cùng chạy inference (không có single-flight). `hit_rate` chưa có lookup trả `None`, không phải số đo 0.


## R4–R7: ghi chú phương pháp (nháp 27/12/2026, nguồn `docs/2026-12-27/reports/AP12002-methods-r4-r7.md`, gate PASS/review WARN)

_Trạng thái bằng chứng: R4 có AUC val từ Kaggle Version 5 (local 0,7053 / flash 0,6577 / pro 0,5923; pro chỉ 23 mẫu; checkpoint chọn theo chính val). R5–R7 mới có mã và fixture synthetic AP033 (`not_reviewed`), **chưa có đánh giá thực**. Độ trễ R4 trên Kaggle CPU: `report/results/phobert-latency-kaggle-20261227/`._

#### R4 — PhoBERT

- **Cơ chế / đầu vào / đầu ra:** nhận chuỗi `question`; tùy cấu hình có tách từ tiếng Việt, giữ các đoạn toán được nhận diện; tokenizer padding/truncation với `max_length` mặc định 256, xử lý theo batch. Checkpoint cục bộ được nạp lười bằng PyTorch, PyTorch int8 hoặc ONNX CPU. Ba logit độc lập theo thứ tự `local`, `flash`, `pro` được biến đổi thành `p_t = sigmoid(logit_t / temperature)`. Đây không phải softmax; tổng ba điểm không bị ép bằng 1. Chính sách chọn tầng là tầng rẻ nhất có điểm đạt ngưỡng; nếu không có tầng đạt thì Pro.
- **Huấn luyện / nhãn:** việc huấn luyện nằm ngoài router, trong notebook Kaggle dùng `vinai/phobert-base-v2`, ba đầu BCE độc lập với các cột `correct_local`, `correct_flash`, `correct_pro`; nhãn thiếu/skipped được mask, không đổi thành 0. Notebook có kiểm tra tách `group_id`, không overlap train–val, cấm final training khi thiếu val hoặc có nhãn test. `phobert_checkpoint.py` yêu cầu manifest, backbone/tokenizer cục bộ, `label_order` đúng và kiểm finite state.
- **Bằng chứng:** theo kết quả coordinator cung cấp: AUC val local **0,7053**, Flash **0,6577**, Pro **0,5923**. Pro chỉ có **23 mẫu hợp lệ** trong phép đo được nêu. Checkpoint được chọn theo chính val nên các AUC này có nguy cơ lạc quan; chưa có bằng chứng độc lập trên test trong task này. Artifact AP033 chỉ là **4 mẫu synthetic**, không phải latency/checkpoint/val thực; không dùng để chứng nhận chất lượng. Trạng thái: **ĐÃ ĐO** cho AUC val được coordinator cung cấp; **CHƯA XÁC MINH ĐỘC LẬP** trong artifact task cho từng con số.
- **Rò rỉ có thể có:** chọn checkpoint/siêu tham số theo val làm AUC val bị dùng để chọn mô hình và có thể lạc quan. Group-safe split và cấm test trong notebook giảm rò rỉ ID/group, nhưng provenance/hash của bundle Kaggle và chi tiết số mẫu theo từng head chưa được kiểm lại trong report này. Nếu tách từ/tiền xử lý hoặc bundle không khớp lúc huấn luyện–suy luận, có thể gây lệch phân phối.
- **Giới hạn:** Pro có mẫu số 23 nên AUC không ổn định; chưa có latency CPU thực, calibration/threshold tối ưu độc lập, chi phí hoặc bảng đầy đủ R4 trên val/test. `benchmark_latency_ms` chỉ là công cụ đo. Không suy rộng AUC Pro từ 23 mẫu ra toàn bộ val.

#### R5 — LLM-as-router

- **Cơ chế / đầu vào / đầu ra:** nhận `question`, gửi prompt yêu cầu **đánh giá độ khó chứ không giải bài**, trả JSON `difficulty` nguyên từ 1 đến 5 và `reason`. Parser fail-closed với khóa trùng, JSON không chuẩn, cấu trúc mơ hồ hoặc rating không hợp lệ. Mapping heuristic cho điểm tầng là cố định, chưa calibration thực nghiệm; ở ngưỡng 0,5, difficulty 1–2 → Local, 3 → Flash, 4–5 → Pro. Lỗi client hoặc parse luôn fallback về Pro. Telemetry ghi token/cost/latency; thiếu usage/cost giữ `None`.
- **Huấn luyện / nhãn:** không huấn luyện trong `LLMRouter`. Prompt mặc định dùng 6 ví dụ few-shot có `question`, `difficulty`, `reason`, được khai báo từ train release `150506-226498-data-registry-v2`; các trường thừa (như đáp án) không render. Nhãn là difficulty 1–5, không phải nhãn `correct_<tier>` và không trực tiếp chấm đáp án toán.
- **Bằng chứng:** chưa có đánh giá R5 trực tiếp trên val, chưa có AUC/accuracy/cost/latency đại diện. AP033 chỉ inject **8** lời gọi synthetic để kiểm tra runner (1 parse error, 1 client error; cost tổng `null` do có usage unknown), không phải kết quả model. Trạng thái: **CHƯA CHẠY** cho đánh giá R5 thực.
- **Rò rỉ có thể có:** cần xác minh độc lập 6 ví dụ thật sự chỉ thuộc train và không trùng ID/group với val/test; code constructor không tự chứng minh provenance. `reason`/difficulty có thể mang bias chủ quan hoặc dấu hiệu độ khó theo nguồn. LLM thấy câu hỏi nguyên bản, nên mọi thông tin ngoài nhãn difficulty vẫn có thể ảnh hưởng rating; không có leakage test được chứng minh từ code alone.
- **Giới hạn:** heuristic `difficulty_to_proba` không phải xác suất hiệu chỉnh; thay đổi ngưỡng có thể làm mapping dễ/vừa/khó khác dự kiến. Mỗi lần route lại gọi model, không memoization. Fallback Pro an toàn về chất lượng chi phí nhưng có thể tăng cost; cost unknown không được ghi thành 0.

#### R6 — Cascade / self-consistency / self-verify

- **Cơ chế / đầu vào / đầu ra:** cascade nhận `prompt` và callback sinh đáp án theo tier. Replay log có thể dùng `p_local`, `p_flash`, ngưỡng accept local/flash mặc định 0,5 và `tau_skip_local` mặc định 0. Nếu đáp án không rỗng và đạt ngưỡng thì dừng; nếu không, leo Flash rồi Pro. `correct_*` chỉ dùng **sau quyết định** để tính accuracy replay, không phải tín hiệu chấp nhận. Cost/latency cộng theo mọi call thực tế; thiếu telemetry là unknown, cost replay được ghi là modeled non-billed.
- **Self-consistency:** lấy `k` mẫu mỗi tier (mặc định `k=3`, `min_votes=2`, temperature 0,7), chuẩn hóa đáp án và dừng khi đủ đa số; lỗi/đáp án không trích xuất được không được bỏ phiếu. Nếu hết tầng, dùng đáp án Pro không lỗi cuối cùng nếu có.
- **Self-verify:** sinh đáp án rồi gửi prompt xác minh riêng cho Local/Flash; chỉ verdict `CÓ` hợp lệ và đáp án không rỗng mới cho phép dừng. Pro là tầng cuối. Cả generation và verification call đều nằm trong trace và kế toán cost/latency.
- **Huấn luyện / nhãn:** không huấn luyện trong `cascade.py`; không cần nhãn để thực thi. Nhãn `correct_local/flash/pro` chỉ cần cho replay/evaluation. Self-consistency/verify tạo tín hiệu đồng thuận/verdict từ model, không phải gold label.
- **Bằng chứng:** chưa có bảng R6 thực nghiệm riêng trong artifact được giao. AP033 có **4** kịch bản cascade synthetic, tổng **24** model-call giả lập; `review_status=not_reviewed`, nên chỉ xác nhận đường đi/telemetry của fixture. Trạng thái: **CHƯA CHẠY** cho R6 trên val/test; các số accuracy/cost/latency đại diện là `unknown`.
- **Rò rỉ có thể có:** nếu dùng nhãn val để chọn ngưỡng/cascade rồi báo lại cùng val, kết quả sẽ lạc quan; việc cascade bỏ qua tầng làm correctness quan sát có điều kiện và gây mẫu số lệch. AP12001 ghi nhận các cặp với Pro chỉ có 23 mẫu hợp lệ; không được coi đó là bằng chứng đơn điệu toàn bộ dữ liệu. Verification tự chấm có thể đồng thuận sai, không thay thế adjudication/gold.
- **Giới hạn:** nhiều call làm tăng cost/latency; majority vote không đảm bảo đúng nếu các mẫu cùng sai. Parser/answer extraction, response error và telemetry missing có thể làm kết quả null. Replay là modeled, không phải bill thực; chưa có phép đo R6 độc lập.

#### R7 — Hybrid cascade

- **Cơ chế / đầu vào / đầu ra:** `run_hybrid_cascade` nhận một router, `prompt`, threshold và hai callback. Router trả một tier 0/1/2. Chỉ dự đoán Pro (2) mới đi thẳng Pro; dự đoán Local hoặc Flash đều giao cho cascade callback. Kết quả trả answer, final tier, predictive tier, branch, trace, số call, cost và latency; latency router được đo riêng rồi cộng với latency model khi telemetry đầy đủ.
- **Huấn luyện / nhãn:** R7 không tự huấn luyện và không tạo nhãn. Nó tiêu thụ điểm/quyết định từ router (R4/R5 hoặc router khác) và trace từ cascade/self-consistency/self-verify. Nhãn correctness chỉ dùng ở lớp đánh giá bên ngoài. Không có policy/threshold được chọn trong file này; caller chịu trách nhiệm cung cấp threshold.
- **Bằng chứng:** chưa có benchmark R7 thực với router/checkpoint/callback thật trong artifact task. AP033 chỉ có fixture synthetic cho các thành phần, không phải kết quả hybrid val. Trạng thái: **CHƯA CHẠY**; accuracy, cost, latency, tỷ lệ direct-Pro và cascade là `unknown`.
- **Rò rỉ có thể có:** nếu threshold hoặc router được chọn trên cùng val rồi báo lại trên val, kết quả lạc quan. Nhánh cascade có correctness/coverage phụ thuộc các tầng đã được gọi; direct-Pro và cascade không có cùng mẫu quan sát nếu nhãn tầng bị skipped. Callback có thể đã gọi model trước khi phát sinh exception; code không tự retry hay dựng telemetry.
- **Giới hạn:** R7 chỉ là adapter điều phối, không chứng minh router tốt hay cascade đúng. Dự đoán tier 0/1 không chọn trực tiếp tier đó mà luôn chạy cascade; vì vậy diễn giải phải dùng branch/trace, không chỉ cột predictive tier. Cost/latency thiếu ở bất kỳ bước nào trở thành unknown; direct-Pro có error thì answer bị vô hiệu hóa, không fallback cascade.
