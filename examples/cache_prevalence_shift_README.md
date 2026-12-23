# Demo tuần 5–6: semantic-cache prior shift (AP297)

Chạy từ root repo, không cần key, encoder, model hay tải dữ liệu:

```bash
.venv/bin/python -m examples.cache_prevalence_shift_offline
.venv/bin/python -m pytest tests/test_cache_prevalence_shift_offline.py
```

Fixture synthetic cố định: 3 entries theo thứ tự sum, other_sum, distractor;
4 query theo thứ tự wrong-entry paraphrase, correct-entry paraphrase,
adversarial false hit cùng số, adversarial miss. `theta=0.95`, number guard bật.
Demo gọi `evaluate_cache_thresholds` thật với đúng một cấu hình, sau đó đối chiếu
quan sát `SemanticCache.get`. Không tune theta, không thêm entry sau query.
Hash corpus (gồm thứ tự, answer, vector), fixture và kết quả lookup có trong JSON.

## Công thức và diễn giải hit đúng/sai

Với p là tỷ lệ paraphrase, c = P(correct-entry hit | paraphrase),
w = P(wrong-entry hit | paraphrase), f = P(false hit | adversarial):

- Khối lượng correct hit kỳ vọng/request = p*c.
- Khối lượng wrong-entry paraphrase hit/request = p*w.
- Khối lượng adversarial false hit/request = (1-p)*f.
- Mẫu số hit kỳ vọng/request H = p*(c+w) + (1-p)*f.
- Correct-entry precision = p*c/H, trả JSON `null` nếu H=0.

Ở fixture này c=w=f=0.5, prevalence gốc p=0.5 cho precision 1/3,
khớp `correct_hit_precision` của evaluator. Legacy `precision=1/2` bỏ qua
wrong-entry hit nên **không dùng**. Wrong-entry paraphrase thuộc FN trong
confusion matrix evaluator, không phải adversarial FP; cả hai vẫn nằm trong H.
"Đúng entry" là đúng normalized base theo nhãn pair-target, không chứng minh
đáp án toán đúng hay relevance của toàn corpus.

| p paraphrase | trọng số adversarial | H/request | precision |
|---:|---:|---:|---:|
| 0 | 1 | 0.5 | 0 |
| 0.1 | 0.9 | 0.55 | 0.090909 |
| 0.25 | 0.75 | 0.625 | 0.2 |
| 0.5 | 0.5 | 0.75 | 0.333333 |
| 0.75 | 0.25 | 0.875 | 0.428571 |
| 0.9 | 0.1 | 0.95 | 0.473684 |
| 1 | 0 | 1 | 0.5 |

Phân tích chỉ đổi trọng số hai quần thể; conditional rates, corpus, theta,
thứ tự và kết quả lookup giữ nguyên. Các kiểm nhân bản nguyên mỗi query
(paraphrase/adversarial: 1/3, 3/1, 2/3) đếm lại lookup đã đóng băng.
Test còn chạy evaluator trên các bản nhân này và kiểm corpus/thứ tự không đổi.
Hai biên được tính bằng trọng số, không xóa quần thể khỏi corpus evaluator.

## Giới hạn

Giả định **chỉ prior thay đổi**: phân bố query/embedding có điều kiện theo
quần thể không đổi. Không mô phỏng repetition, arrival order hoặc replay pipeline
AP215; không đo latency/cost hay gọi Flash. Giá/usage triển khai: unknown.
Number guard không phải chứng minh tương đương ngữ nghĩa. Bảng là sensitivity
synthetic, không có CI hoặc ước lượng prevalence thực tế; không suy thành bảo đảm
triển khai, không chọn/tune lại theta theo bảng. Test chặn socket/DNS; module
chỉ dùng vector đã nhúng. Coordinator cần review độc lập trước khi đóng checklist.
