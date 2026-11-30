# Báo cáo: dịch trực tiếp 20 câu MATH trong phiên Codex

- Ngày: 2026-11-30, Asia/Ho_Chi_Minh; run-id `095108-694838-math-direct-translation` do `src.reporting.new_report_run` sinh.
- Điều chỉnh của người dùng: dịch trực tiếp ngay, không phụ thuộc API key/provider. Tiếp nối [batch đã chuẩn bị](084517-838098-gold-math-preparation.md) và [plan](../../templates/next-steps.md).
- Trạng thái: **PASS 20 bản dịch trực tiếp + assistant self-review + build/verify/notebook; PARTIAL bộ MATH 20/900**.
- Phương pháp: trợ lý trong phiên hiện tại viết bản dịch, sau đó tự đối chiếu EN/VI; **0 request API/provider, không đọc token đăng nhập nội bộ**. Không dùng kết quả API lỗi làm bản dịch.

## Kết quả và provenance

- Đã dịch đủ **20 ID**, đúng batch20 pinned trước đó: level2/3/4/5 mỗi loại5, đủ7 chủ đề. [Batch và toàn bộ artifacts](../../../data/interim/math-translations/095108-694838-math-direct-translation/assistant20/).
- Giữ nguyên source IDs, revision/content hash, công thức LaTeX, literal số, tên biến, điều kiện và đơn vị. Mỗi cặp EN/VI có translation hash và review accept gắn đúng source/translation/batch hash. Kiểm cơ học **0 flags/20 dòng**.
- **20 accept bởi assistant self-review, 0 reviewer độc lập/human review.** Không dùng để suy ra tỷ lệ lỗi toàn bộ hoặc chứng nhận gold. Một trường hợp giữ `436,995` và diễn đạt rõ dấu phẩy hàng nghìn để tránh hiểu nhầm locale; không sửa gold.
- `provider=assistant_session`, `model=unknown`, usage/latency/cost của generation giữ null/unknown. Field `response` trong JSONL là envelope của nội dung do trợ lý viết, **không phải HTTP response hay log inference API**. Không bịa model/version/usage hoặc báo chi phí bằng0.
- [Cặp dịch EN/VI JSONL](../../../data/interim/math-translations/095108-694838-math-direct-translation/assistant20/translation-pairs.jsonl), [reviews](../../../data/interim/math-translations/095108-694838-math-direct-translation/assistant20/reviews.jsonl), [kiểm batch](../../../data/processed/audits/2026-11-30/095108-694838-math-direct-translation/translation-validation.json).

## Version mới và giới hạn

[Version `095108-694838-math-direct-translation`](../../../data/processed/versions/095108-694838-math-direct-translation/) có **2.116 câu / bốn nguồn**:

| Nguồn | Train | Val | Test | Tổng |
|---|---:|---:|---:|---:|
| MATH dịch trực tiếp | 12 | 4 | 4 | 20 |
| ViMathQA | 603 | 148 | 149 | 900 |
| ViGSM8K | 670 | 165 | 165 | 1.000 |
| VNHSGE | 131 | 32 | 33 | 196 |
| **Tổng** | **1.416** | **349** | **351** | **2.116** |

- MATH quota mục tiêu900, đã chọn20, **còn880**; math_translation=`partial`, không phải bộ bốn nguồn đầy đủ đã chốt benchmark.
- Staging24.753 = eligible16.958 + quarantine823 + duplicate205 + deferred6.767; excluded0. Findings8.635/7.847ID giữ nguyên gồm dấu vết nguồn/lịch sử, không phải số câu sai.
- 37 correction/gold-review quyết định trước giữ nguyên; source `review_status` của20 MATH vẫn `not_reviewed`, chỉ `translation_review_status=assistant_reviewed`. Chưa chứng nhận toán/gold nguồn, chưa tạo nhãn routing hoặc pilot model.
- Dataset mới SHA-256: `02f90977d310f24147d1b3df33b7cfa359cfe945d4669c4694f8475ad603f07c`; manifest SHA-256: `bdd0c91496b8964ce489b51f8bb7dfc38d539b71a7763be3ff01a7e0b8179ffd`. Manifest giữ hash batch/responses/reviews/code/config/source; tiếng Anh ở question_en/raw và gold không đổi.

## Kiểm chứng đợt này

- CLI build thực tế nhận ba file batch/responses/reviews và xuất version riêng, PASS; `verify_dataset_version` trong notebook PASS **10 payload / 24.753 row hashes/accounting**, **0 nhóm phát hiện xuyên split** theo khóa hiện tại.
- So với version gold trước: đủ cùng24.753ID, **mọi gold giữ nguyên**, đúng20 content hash thay đổi theo batch; 11 raw/provenance fields của20 dòng dịch khớp và question_en bằng câu hỏi gốc.
- **66 protected file hash** trước/sau giữ nguyên, gồm28raw, mọi version có sẵn, legacy, correction/config và notebook cũ. Code build trong hai manifest có cùng hash; không sửa source code hoặc key/provider config trong đợt này.
- [Notebook mới](../../../notebooks/03_math_translation_review.ipynb): **11 cell/6 code/1 hình**, Run All kernel sạch `.venv` **8.443 giây**, 0 lỗi; hình đã xem trực tiếp, nhãn/trục rõ, không clipping. Hiển thị đủ20cặp EN/VI và bằng chứng self-review. Notebook hash `1f1bd4e62c1e833eb156f1b37186e110c7fc23a0e9e3db1104d7a726f44a2a3d`.
- [Version verification](../../../data/processed/audits/2026-11-30/095108-694838-math-direct-translation/version-verification.json), [execution](../../../data/processed/audits/2026-11-30/095108-694838-math-direct-translation/notebook-execution.json), [hình](../../../data/processed/audits/2026-11-30/095108-694838-math-direct-translation/notebook/coverage.png).
- Không rerun pytest vì không đổi logic; **305 test pass là kết quả trước**, đợt này kiểm integration trên dữ liệu thật và notebook mới.
- Kiểm link/whitespace/Git cuối ghi trong handoff-checks của đợt.

## Bước tiếp và Git

Tiếp tục880câu còn lại bằng phương pháp ghi rõ provenance như trên, giữ snapshot/ID/hash và tách self-review khỏi kiểm độc lập; kiểm thêm30bản dịch theo kế hoạch trước khi chốt bộ đầy đủ. Gemini/API là tùy chọn tự động hóa, không phải điều kiện để trợ lý dịch. Bộ gold vẫn còn1nhóm/2dòng đơn vị mơ hồ giữ quarantine; benchmark/pilot ba tầng là công việc riêng chưa chạy.

File mới: notebook03, report này, batch/pairs/reviews và version/artifact trong vùng data ignore; cập nhật README/index/progress/nextsteps. Không chỉnh source code, raw, legacy, version cũ, key/config. Giữ toàn bộ thay đổi có sẵn trên `docs/data-pipeline-plan`, không stage/commit/push/merge.

## Toàn bộ 20 cặp Anh–Việt

### 1. `math-number_theory-852` — level 5

**EN:** Three different natural numbers $x$, $y$ and $z$ each have exactly three natural-number factors. How many factors does $x^{2}y^{3}z^{4}$ have?

**VI:** Ba số tự nhiên phân biệt $x$, $y$ và $z$ đều có đúng ba ước số tự nhiên. Số $x^{2}y^{3}z^{4}$ có bao nhiêu ước số?

**Self-review:** Giữ ba số tự nhiên phân biệt, mỗi số đúng ba ước, hỏi số ước của tích lũy thừa; không thêm lời giải.

### 2. `math-intermediate_algebra-1161` — level 2

**EN:** Find the domain of the function $z(x) = \sqrt[3]{x - 1} + \sqrt[3]{8 - x}.$

**VI:** Tìm tập xác định của hàm số $z(x) = \sqrt[3]{x - 1} + \sqrt[3]{8 - x}.$

**Self-review:** Giữ nguyên hai căn bậc ba và các biểu thức x-1, 8-x; yêu cầu tập xác định không thay đổi.

### 3. `math-algebra-53` — level 3

**EN:** If $m+\frac{1}{m}=8$, then what is the value of $m^{2}+\frac{1}{m^{2}}+4$?

**VI:** Nếu $m+\frac{1}{m}=8$ thì giá trị của $m^{2}+\frac{1}{m^{2}}+4$ bằng bao nhiêu?

**Self-review:** Giữ nguyên điều kiện m+1/m=8 và biểu thức m²+1/m²+4.

### 4. `math-counting_and_probability-248` — level 4

**EN:** The planning committee at school has 10 members. Exactly four of these members are teachers. A four-person subcommittee with at least one member who is a teacher must be formed from the members of the planning committee. How many distinct subcommittees are possible?

**VI:** Ban tổ chức của trường có 10 thành viên, trong đó có đúng bốn giáo viên. Cần chọn từ các thành viên của ban tổ chức một tiểu ban gồm bốn người, có ít nhất một người là giáo viên. Có thể thành lập bao nhiêu tiểu ban khác nhau?

**Self-review:** Giữ tổng 10 người, đúng bốn giáo viên, tiểu ban bốn người và điều kiện ít nhất một giáo viên; không biến thành đúng một.

### 5. `math-prealgebra-690` — level 2

**EN:** Six balls, numbered 2, 3, 4, 5, 6, 7, are placed in a hat.  Each ball is equally likely to be chosen.  If one ball is chosen, what is the probability that the number on the selected ball is a prime number?

**VI:** Sáu quả bóng được đánh số 2, 3, 4, 5, 6, 7 được đặt trong một chiếc mũ. Mỗi quả bóng có khả năng được chọn như nhau. Nếu chọn một quả bóng thì xác suất để số trên quả bóng được chọn là số nguyên tố bằng bao nhiêu?

**Self-review:** Giữ đủ sáu nhãn 2 đến 7 và xác suất đồng đều; yêu cầu số nguyên tố không đổi.

### 6. `math-precalculus-535` — level 3

**EN:** Solve
\[\arccos 2x - \arccos x = \frac{\pi}{3}.\]Enter all the solutions, separated by commas.

**VI:** Giải phương trình
\[\arccos 2x - \arccos x = \frac{\pi}{3}.\]
Nhập tất cả các nghiệm, ngăn cách bằng dấu phẩy.

**Self-review:** Giữ hai arccos, dấu trừ, hệ số 2 và pi/3; giữ yêu cầu tất cả nghiệm ngăn cách dấu phẩy.

### 7. `math-geometry-662` — level 5

**EN:** Charlyn walks completely around the boundary of a square whose sides are each 5 km long. From any point on her path she can see exactly 1 km horizontally in all directions. What is the area of the region consisting of all points Charlyn can see during her walk, expressed in square kilometers and rounded to the nearest whole number?

**VI:** Charlyn đi bộ hết một vòng dọc theo đường biên của một hình vuông có mỗi cạnh dài 5 km. Từ bất kỳ điểm nào trên đường đi, tầm nhìn theo phương ngang của cô ấy là đúng 1 km theo mọi hướng. Tính diện tích miền gồm tất cả các điểm Charlyn có thể nhìn thấy trong suốt quãng đường đi, theo ki-lô-mét vuông và làm tròn đến số nguyên gần nhất.

**Self-review:** Giữ đi hết vòng biên, cạnh 5 km, tầm nhìn ngang đúng 1 km mọi hướng, toàn bộ vùng nhìn thấy và làm tròn số nguyên gần nhất.

### 8. `math-number_theory-76` — level 4

**EN:** Find $4^{-1} \pmod{35}$, as a residue modulo 35.  (Give an answer between 0 and 34, inclusive.)

**VI:** Tìm $4^{-1} \pmod{35}$, viết dưới dạng một số dư modulo 35. (Cho đáp án từ 0 đến 34, kể cả hai đầu mút.)

**Self-review:** Giữ nghịch đảo modulo và khoảng đáp án từ 0 đến 34, gồm cả hai đầu mút.

### 9. `math-counting_and_probability-429` — level 5

**EN:** Consider polynomials $P(x)$ of degree at most $3$, each of whose coefficients is an element of $\{0, 1, 2, 3, 4, 5, 6, 7, 8, 9\}$. How many such polynomials satisfy $P(-1) = -9$?
$\textbf{(A) } 110 \qquad \textbf{(B) } 143 \qquad \textbf{(C) } 165 \qquad \textbf{(D) } 220 \qquad \textbf{(E) } 286$

**VI:** Xét các đa thức $P(x)$ có bậc không vượt quá $3$, mỗi hệ số là một phần tử của $\{0, 1, 2, 3, 4, 5, 6, 7, 8, 9\}$. Có bao nhiêu đa thức như vậy thỏa mãn $P(-1) = -9$?
$\textbf{(A) } 110 \qquad \textbf{(B) } 143 \qquad \textbf{(C) } 165 \qquad \textbf{(D) } 220 \qquad \textbf{(E) } 286$

**Self-review:** Giữ bậc không vượt quá 3, tập chữ số làm hệ số, P(-1)=-9 và nguyên vẹn cả năm lựa chọn A–E.

### 10. `math-precalculus-575` — level 4

**EN:** In triangle $ABC,$ $\sin A = \frac{3}{5}$ and $\cos B = \frac{5}{13}.$  Find $\cos C.$

**VI:** Trong tam giác $ABC,$ biết $\sin A = \frac{3}{5}$ và $\cos B = \frac{5}{13}.$ Tính $\cos C.$

**Self-review:** Giữ quan hệ tam giác, sin A=3/5, cos B=5/13 và mục tiêu cos C; dấu câu bên trong LaTeX giữ nguyên.

### 11. `math-intermediate_algebra-105` — level 3

**EN:** Find all real numbers $x$ such that \[\frac{x^3+2x^2}{x^2+3x+2} + x = -6.\]Enter all the solutions, separated by commas.

**VI:** Tìm tất cả các số thực $x$ thỏa mãn
\[\frac{x^3+2x^2}{x^2+3x+2} + x = -6.\]
Nhập tất cả các nghiệm, ngăn cách bằng dấu phẩy.

**Self-review:** Giữ miền số thực, tử/mẫu phân thức và vế phải của phương trình bằng -6; không rút gọn hoặc bỏ điều kiện xác định.

### 12. `math-algebra-1366` — level 2

**EN:** What is the sum of the roots of $x^2 - 4x + 3 = 0$?

**VI:** Tổng các nghiệm của phương trình $x^2 - 4x + 3 = 0$ bằng bao nhiêu?

**Self-review:** Giữ yêu cầu tổng các nghiệm, không đổi thành từng nghiệm hoặc tích nghiệm; phương trình giữ nguyên.

### 13. `math-prealgebra-999` — level 4

**EN:** If $15\%$ of $N$ is $45\%$ of 2003, what is the value of $N$?

**VI:** Nếu $15\%$ của $N$ bằng $45\%$ của 2003 thì $N$ bằng bao nhiêu?

**Self-review:** Giữ đúng 15% của N bằng 45% của 2003; không đảo hai tỷ lệ phần trăm.

### 14. `math-geometry-499` — level 2

**EN:** A sphere is inscribed in a cube. Given that one edge of the cube is 6 inches, how many cubic inches are in the volume of the inscribed sphere? Express your answer in terms of $\pi$.

**VI:** Một khối cầu nội tiếp một hình lập phương. Biết một cạnh của hình lập phương dài 6 inch, hãy tính thể tích khối cầu nội tiếp, theo inch khối. Biểu diễn đáp án theo $\pi$.

**Self-review:** Giữ khối cầu nội tiếp lập phương, cạnh 6 inch, thể tích inch khối và đáp án theo pi; không đổi đơn vị.

### 15. `math-intermediate_algebra-133` — level 5

**EN:** Find all values of $k$ for which the positive difference between the solutions of
\[5x^2 + 4x + k = 0\]equals the sum of the squares of these solutions.  Enter all possible values of $k,$ separated by commas.

**VI:** Tìm tất cả các giá trị $k$ sao cho hiệu dương giữa hai nghiệm của phương trình
\[5x^2 + 4x + k = 0\]
bằng tổng bình phương của hai nghiệm đó. Nhập tất cả các giá trị có thể của $k,$ ngăn cách bằng dấu phẩy.

**Self-review:** Giữ hiệu dương giữa hai nghiệm (không đổi thành hiệu có hướng hoặc cho phép hiệu bằng 0), bằng tổng bình phương và tất cả giá trị k.

### 16. `math-counting_and_probability-428` — level 3

**EN:** Two different integers from 1 through 20 inclusive are chosen at random. What is the probability that both numbers are prime? Express your answer as a common fraction.

**VI:** Chọn ngẫu nhiên hai số nguyên khác nhau từ 1 đến 20, kể cả hai đầu mút. Xác suất để cả hai số đều là số nguyên tố bằng bao nhiêu? Viết đáp án dưới dạng phân số.

**Self-review:** Giữ hai số nguyên khác nhau, chọn ngẫu nhiên từ 1 đến 20 gồm hai đầu, yêu cầu cả hai nguyên tố; không thêm điều kiện phân số tối giản.

### 17. `math-algebra-1308` — level 5

**EN:** What is the least positive integer value of $x$ such that $(2x)^2 + 2\cdot 37\cdot 2x + 37^2$ is a multiple of 47?

**VI:** Tìm giá trị nguyên dương nhỏ nhất của $x$ sao cho $(2x)^2 + 2\cdot 37\cdot 2x + 37^2$ là bội của 47.

**Self-review:** Giữ nguyên dương nhỏ nhất của x, nguyên vẹn biểu thức có 37 và điều kiện bội của 47.

### 18. `math-geometry-148` — level 3

**EN:** Circle $C$ has radius 6 cm. How many square centimeters are in the area of the largest possible inscribed triangle having one side as a diameter of circle $C$?

**VI:** Đường tròn $C$ có bán kính 6 cm. Trong các tam giác nội tiếp đường tròn $C$ có một cạnh là đường kính, diện tích lớn nhất bằng bao nhiêu xăng-ti-mét vuông?

**Self-review:** Giữ bán kính 6 cm, tam giác nội tiếp có một cạnh là đường kính và mục tiêu diện tích lớn nhất, đơn vị cm vuông.

### 19. `math-number_theory-538` — level 4

**EN:** The product of two positive three-digit palindromes is 436,995. What is their sum?

**VI:** Tích của hai số nguyên dương đối xứng có ba chữ số là 436,995, với dấu phẩy phân tách hàng nghìn. Tổng của hai số đó bằng bao nhiêu?

**Self-review:** Giữ số nguyên dương đối xứng ba chữ số, tích nguyên 436,995; làm rõ dấu phẩy hàng nghìn theo ngữ cảnh nguồn tiếng Anh, không biến thành số thập phân hoặc đổi literal.

### 20. `math-precalculus-610` — level 2

**EN:** Find the numerical value of
\[\frac{\sin 18^\circ \cos 12^\circ + \cos 162^\circ \cos 102^\circ}{\sin 22^\circ \cos 8^\circ + \cos 158^\circ \cos 98^\circ}.\]

**VI:** Tính giá trị của biểu thức
\[\frac{\sin 18^\circ \cos 12^\circ + \cos 162^\circ \cos 102^\circ}{\sin 22^\circ \cos 8^\circ + \cos 158^\circ \cos 98^\circ}.\]

**Self-review:** Giữ nguyên toàn bộ công thức lượng giác, mọi góc/dấu/cấu trúc phân số; chỉ dịch câu yêu cầu tính giá trị.
