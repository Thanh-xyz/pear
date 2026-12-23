# Packet → synthetic review → bound embeddings → evaluator (AP149)

Đây là **wiring provenance offline của week05:56**, không sinh 100 cặp thật,
không chứng nhận human review, không chọn hoặc thay threshold triển khai.
Không API, encoder, dataset thật hoặc thay đổi cache core; AP128 val-lock giữ nguyên.

Chạy từ repo với một output directory mới:

```bash
.venv/bin/python examples/cache_review_pipeline_offline.py --output-dir /tmp/opencode/AP149-demo
.venv/bin/python -m pytest tests/test_cache_review_pipeline_example.py tests/test_cache_pair_review.py
```

Import module không chạy ví dụ hoặc ghi packet. `run_example(output_dir)` yêu cầu
đường dẫn tường minh; test dùng `tmp_path`. File packet và results dùng exclusive
creation, không ghi đè. Không có transaction toàn directory nếu một bước thất bại;
hãy dùng directory mới cho lần chạy tiếp.

## Luồng và ranh giới tin cậy

1. DataFrame chứa hai cặp hand-authored: paraphrase và gần giống đổi số, ID `001`,
   `002`, base `0007`, tiếng Việt/Unicode và LaTeX được giữ nguyên.
2. `build_pair_packet` tạo trusted reference mặc định `not_reviewed`. Lưu riêng
   `reference_packet.json`; chỉ deep copy được ghi review mô phỏng.
3. `synthetic_review_packet.json` ghi reviewer `synthetic_fixture_AP149_not_human`
   và provenance `simulated_not_human`, không giả quyết định của người thật.
4. `validate_pair_reviews` so review với reference độc lập; `to_cache_eval_pairs`
   yêu cầu mọi cặp confirmed và vector map đúng pair_id/content_hash. Vectors
   hand-authored `[1, 0]` được lưu trong `results.json`, không phải encoder output.
5. Chỉ sau conversion thành công mới gọi `evaluate_cache_thresholds` thật.
   Sidecars giữ ID/provenance vì evaluator chỉ nhận trường đánh giá.

Ví dụ ghi bằng chứng từ chối toàn batch unreviewed/rejected, text có hash stale,
embedding hash stale và đổi chỗ entry embedding giữa hai pair_id. Test gắn spy
chứng minh evaluator chưa được gọi, kể cả khi text bị sửa rồi rehash thành packet
tự nhất quán. Source, trusted reference, review và vector input không mutate.

Hash chỉ kiểm integrity, **không xác thực reviewer** hay chứng minh vector được
tính từ text. Không được thay cả trusted reference bằng dữ liệu không đáng tin.
Đổi vector và tự gắn hash đúng có chủ đích không được ngăn bởi contract này.
Evaluator trực tiếp vẫn nhận raw pairs; cổng này chỉ áp dụng luồng ví dụ, không
tuyên bố mọi caller trong repo đều bị buộc dùng packet.

## Kỳ vọng tính tay ở theta minh hoạ cố định 0.95

Một base duy nhất, hai query cùng cosine 1; không wrong-entry hit. Guard số bật:
paraphrase đúng entry, đổi 12→13 bị miss: 1/2 query hit, correct-entry precision
`1/1 = 1`, false-hit count `0`, false-hit rate `0/1 = 0`. Guard tắt: cả hai hit,
precision `1/2 = 0.5`, false-hit count `1`, rate `1/1 = 1`.

Test negative-only bật guard cho zero evaluated hits: precision `null`, không 0;
positive-only cho zero adversarial queries: false-hit rate `null`. Không suy chất
lượng thực tế từ hai fixture. Guard số là heuristic, không chứng minh tương đương
toán học. Latency trong evaluator chỉ đo lookup local, không encoder/API/end-to-end.
