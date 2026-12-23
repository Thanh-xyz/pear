# AP103 — ảnh hưởng corpus lên correct-entry precision (offline)

Chạy từ root repo:

```sh
.venv/bin/python -m examples.cache_distractor_offline
.venv/bin/python -m pytest tests/test_cache_distractor_example.py tests/test_cache_eval.py tests/test_cache_eval_ingestion.py
```

Không API, encoder thật, tải dữ liệu hay chọn theta. Embedding **và nhãn đều
synthetic**, thiết kế tính tay, không phải benchmark semantic cache thực tế.
Ví dụ bổ sung thí nghiệm corpus; không tạo lại evaluator/notebook AP028.

## Thiết kế cố định

`THETA=0.95`, numeric guard bật. Ba corpus lồng nhau: rỗng; hai entry tính tổng;
thêm entry gây nhiễu tính tích. Cùng bốn query, vector, nhãn và threshold ở mọi
corpus; query không được chèn vào cache. Cache lưu câu trả lời/tier/embedding qua
public `put`; quan sát entry trả về chỉ qua public `get`, không truy cập nội bộ.

Các vector 4 chiều đã có norm 1:

| Entry/query | Vector |
|---|---|
| Tổng 1 và 2 | (0.96, 0, 0.28, 0) |
| Tổng 3 và 4; query paraphrase tương ứng | (0, 1, 0, 0) |
| Tích 1 và 2; query tổng 1 với 2; query đổi 1 thành 9 | (1, 0, 0, 0) |
| Query hình tròn | (0, 0, 0, 1) |

Vì 0.96² + 0.28² = 1, cosine query tổng với target là 0.96, với distractor
là 1.0: cả hai vượt theta nhưng distractor gần hơn **nghiêm ngặt**, không dựa
tie-break. Cùng signature (1, 2) không chứng minh cùng phép toán. Query đổi số
có signature (9, 2), bị guard chặn dù cosine cao. Query hình tròn có cosine 0
với mọi entry: miss, không phụ thuộc thứ tự các điểm đồng hạng dưới theta.

## Bảng dự kiến, được test xác nhận

| Corpus | Entry | Query | Đúng entry | Sai entry | False hit | Miss | Precision |
|---|---:|---:|---:|---:|---:|---:|---|
| empty | 0 | 4 | 0 | 0 | 0 | 4 | null (0 hit) |
| baseline | 2 | 4 | 2 | 0 | 0 | 2 | 2/2 = 1.0 |
| with_distractor | 3 | 4 | 1 | 1 | 0 | 2 | 1/2 = 0.5 |

`correct_hit_precision = correct_entry_hits / evaluated_hits`, mẫu số gồm
đúng entry + sai entry trên paraphrase + mọi hit trên negative; không gồm miss.
Zero-hit giữ JSON `null`, không thay bằng 0. Bảng và JSON được in bằng cùng
`run_example()`; JSON giữ chi tiết entry/answer/tier/similarity cho từng lookup.

Fixture full-corpus được đối chiếu trực tiếp bằng `evaluate_cache_thresholds`
hiện hành. Negative query hình tròn ghép với base distractor để evaluator nạp
đúng ba entry mà không thêm query. Chỉ đối chiếu corpus tương thích này: evaluator
vốn nạp mọi base của fixture, không có tham số corpus độc lập. Không nhân bản
evaluator hoặc đổi metric. Legacy `precision` vẫn 1.0 vì loại wrong-entry khỏi
mẫu số; metric cần minh họa là `correct_hit_precision=0.5`.

## Giới hạn / week05

Protocol là **shared-cache pair-target**, không phải corpus relevance hay đánh
giá tương đương đáp án. Không suy chất lượng cache/embedding thật, không đề xuất
theta triển khai, không đổi ba tầng/nhãn routing. Chỉ đóng minh họa kiểm offline
cho week05 dòng 55–56; vẫn cần cặp paraphrase/khác số thật đã duyệt và thí nghiệm
thực tế trước khi tick ô yêu cầu cặp thật. Không sửa cache, evaluator, notebook,
templates hoặc pins. Test chặn socket và gắn encoder sentinel bắt mọi lần encode.
