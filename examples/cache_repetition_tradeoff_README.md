# AP215 — replay tần suất lặp offline

Chạy `.venv/bin/python -m examples.cache_repetition_tradeoff_offline`;
kiểm `.venv/bin/python -m pytest tests/test_cache_repetition_tradeoff_offline.py -q`.
Output JSON chứa fixture đầy đủ, SHA-256 canonical JSON UTF-8 (`sort_keys=True`,
`ensure_ascii=False`), schedule, trace từng request, generation ledger và summary.

Mỗi ô dùng **SemanticCache và ProxyPipeline thật**, cache/router/client mới,
encoder và solver synthetic, threshold cố định 0.90, number guard bật.
Cache bật/tắt chạy cùng lịch đã khóa; ba bài đầu luôn sum → product → difference.
Sau đó có một exact repeat sum đúng và 1/4/12 repeat product. Product có vector
gần sum nhưng gold khác, cùng chuỗi số (2, 3), nên number guard không ngăn
collision. Không pre-seed, không preflight, không sửa module dùng chung.
Cache đứng trước router/chain: mỗi hit có một cache_hit trace, không gọi router
hay generation. Mỗi miss có một solve_cot và một call trong ledger.

| mức | requests | hit bật | true/false hit | generation tắt/bật | correctness request bật | correctness unique bật |
|---|---:|---:|---:|---:|---:|---:|
| low | 5 | 3 | 1/2 | 5/2 | 3/5 | 2/3 |
| medium | 8 | 6 | 1/5 | 8/2 | 3/8 | 2/3 |
| high | 16 | 14 | 1/13 | 16/2 | 3/16 | 2/3 |

Correctness so đáp án với **oracle theo request**, không dùng cached flag làm gold.
True/false hit đánh giá danh tính bài nguồn; fixture này không có paraphrase nên
khác ID là khác bài. Request-weighted là trung bình tất cả request;
unique-question-weighted là trung bình correctness trong từng question ID rồi
trung bình đều các ID, không bỏ request lặp khỏi phép tính trong nhóm.
Cache tắt đạt 1 ở cả hai cách tính. Hit rate cao (87.5%) vẫn có correctness thấp
(18.75%). Extra repeat cố ý thiên về collision; kết luận không khái quát cho mọi
phân bố lặp hay workload thực, không phải lợi ích/thiệt hại nhân quả tổng quát.

Cost quan sát là `null` khi bất kỳ generation nào thiếu metadata; hit có cost/token
0 vì không generation. Giá provider, usage generation, model latency và tiết kiệm
USD thật giữ `null`, không cộng riêng các số 0 đã biết. Chỉ **số generation tránh
được** và tỷ lệ giảm generation là phép đếm xác minh, không phải tiền tiết kiệm thực.
`lookup_host_ms` và `pipeline_host_ms` chỉ là thời gian host chạy fixture giả,
biến thiên theo máy, không benchmark latency model thật hoặc SLA hit/miss.

Network/socket và default client bị chặn trong mỗi entry point replay; không đọc
key, không download encoder. Không chọn threshold, không đề xuất traffic model
triển khai, không đổi cache/pipeline/routing. Chỉ hoàn tất phân tích workload
offline cache→pipeline của week05:55–58 và week06:22–28/:34; nghiệm thu semantic
cache/latency/chất lượng/chi phí trên model và dữ liệu thật vẫn mở.
