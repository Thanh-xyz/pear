# AP367 — hợp đồng payload của SemanticCache.put

Phạm vi: phần **lưu (embedding câu hỏi, câu trả lời, tier)** tại
[`week05.md:55`](../docs/templates/weeks/week05.md#L55), không phải nghiệm thu
toàn bộ Semantic Cache hay đánh giá paraphrase thật ở dòng 56.

`put` kiểm tra payload trước encoder và trước khi tạo/publish entry:

- `answer` phải là chuỗi có ít nhất một ký tự không phải khoảng trắng.
- `tier` chỉ nhận chính xác `local`, `flash`, `pro`; không tự strip/đổi hoa thường.
- Payload sai gây `ValueError`, không gọi encoder, không chèn hoặc thay entry cũ.
- `answer` hợp lệ được giữ nguyên, kể cả khoảng trắng hiển thị, xuống dòng và LaTeX.
- Không đổi exact key, threshold, cosine, number guard hoặc pipeline.

Bằng chứng offline: [`test_cache_payload_validation.py`](../tests/test_cache_payload_validation.py)
gồm ma trận payload sai × insert rỗng/insert cạnh entry cũ/replacement × có/không
embedding, spy encoder, kiểm snapshot và exact/semantic hit, cùng các ca hợp lệ
cho cả ba tầng, có encoder, embedding tường minh và exact-only.

Lệnh kiểm:

AP6021: phạm vi giao lại đã bao gồm `tests/test_cache_entry_isolation.py`.
Hai fixture case-preserving mà AP367 đã sửa (`Sum 7` trong helper exact;
` seed   7 ` trong upsert) được giữ nguyên, không thay validator/assertion.
Baseline AP6021 chạy lại toàn bộ test isolation và payload không có failure
trong hai module này. Coordinator vẫn là bên xác nhận ownership lịch sử.

```bash
.venv/bin/python -m pytest tests/test_cache.py tests/test_cache_upsert.py tests/test_cache_consistency.py tests/test_cache_entry_isolation.py tests/test_cache_payload_validation.py
git diff --check
```

Kết quả chạy và hash nằm tại
[`AP367/report.md`](../data/processed/autopilot/20261222-sol2/artifacts/AP367/report.md).
Vector và câu hỏi trong test là synthetic; không có API/live inference hoặc bằng
chứng chất lượng cache trên paraphrase thật. Coordinator vẫn cần review độc lập
và cập nhật templates; không đóng toàn bộ checklist cache từ bộ test này.
