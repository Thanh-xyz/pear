# Verify: bác bỏ không đồng nghĩa định vị lỗi

AP534 / week05. **synthetic / not_reviewed**, offline hoàn toàn; không phải
chứng nhận chất lượng Verify, không có API, nhãn thật hay sửa hợp đồng production.

- [Ví dụ/CLI](verify_error_localization_offline.py): chạy
  `.venv/bin/python examples/verify_error_localization_offline.py` từ repo root.
- [Notebook](../notebooks/verify_error_localization_offline.ipynb): Run All từ kernel sạch.
- [Test](../tests/test_verify_error_localization_offline.py).
- [Regression notebook AP579](../tests/test_verify_error_localization_notebook.py):
  khóa output `application/json` schema `ap579-verify-localization-notebook-v1`,
  hash fixture, từng verifier, count/denominator/rate và coverage; chạy cell trong
  namespace sạch dưới network deny và đối chiếu semantic output lưu. JSON giữ
  unknown là `null`; bảng pandas dùng missing/NaN, không fill thành 0. Biểu đồ
  chỉ vẽ hai verifier có annotation, ghi rõ mẫu số và lý do bỏ unannotated.

Fixture có ID chuỗi, câu hỏi, danh sách bước đánh số từ 1, tập bước sai khai báo
sẵn; bao gồm đúng hoàn toàn, sai đầu, sai giữa, sai nhiều bước. Quy ước đánh dấu
mọi phát biểu sai, kể cả hệ quả sai; không chỉ đánh dấu nguyên nhân đầu tiên.
Đây là annotation minh họa do tác giả fixture đặt, chưa được review độc lập.

`response` giữ nguyên cấu trúc `{hop_le, loi}`. `localized_steps` là sidecar
synthetic tách biệt, không phải trường production và không trích từ văn xuôi.
Không suy `loi` chứa số bước có nghĩa là đã định vị đúng. JSON lỗi/transport
error là verdict unknown. Thiếu hoặc null annotation là unknown, không phải `[]`.
Thiếu gold cũng unknown. ID/bước trùng hoặc ngoài phạm vi bị từ chối.

## Mẫu số và phản ví dụ

- Detection: số bác bỏ / số fixture sai có verdict hợp lệ.
- Any: số bác bỏ và nêu ít nhất một bước sai / số fixture sai có verdict hợp lệ
  **và annotation định vị đã biết**.
- Exact: cùng mẫu số Any, nhưng tập bước nêu ra phải đúng toàn bộ, không thừa.
- False rejection: số bác bỏ lời giải đúng / số fixture đúng có verdict hợp lệ.
- Luôn công bố tổng sai, số thiếu gold/verdict/annotation. Không so sánh tỷ lệ
  có điều kiện nếu coverage khác nhau mà bỏ qua phần unknown.

Hai verifier dựng sẵn cùng bác bỏ đúng **3/3**; precise Any **3/3**, Exact **3/3**;
imprecise Any **1/3**, Exact **0/3**. Verifier unannotated cũng detection **3/3**
nhưng Any/Exact **null, mẫu số 0**, thiếu định vị **3/3**. Empty annotation đã biết
cho lời giải sai là thất bại định vị, khác unknown. Với lời giải đúng, tập rỗng
không được cộng vào thành công định vị. Any cho phép bước thừa, Exact thì không.

Notebook hiển thị bảng kết quả và biểu đồ với mẫu số, hash fixture, không dùng
random (seed không áp dụng). Usage/cost model là unknown/null vì không đo.
Chỉ đóng công cụ chẩn đoán kiểm từng bước OFFLINE; ô 20 câu khó thật vẫn mở.
Không thay AP066/AP207 (phát hiện/chấp nhận sai), AP179/AP282 (feedback/sửa bài).
