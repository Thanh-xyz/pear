# AP465 — cấu hình tách từ PhoBERT (offline)

Liên hệ checklist: [tách từ week04:21](../docs/templates/weeks/week04.md#L21)
và [inference CPU week04:26](../docs/templates/weeks/week04.md#L26).
Đây là kiểm cấu hình offline, **không phải latency hoặc AUC thực**, không đủ
đánh dấu hoàn tất huấn luyện hay inference bằng checkpoint CPU thật.

`word_segment` chỉ nhận Python `True`/`False`. Chuỗi `"false"`, `"true"`, số
`0`/`1`, `None`, list và `numpy.bool_` gây `ValueError` có tên trường ngay khi
khởi tạo. Không ép kiểu vì `bool("false")` là `True`.
`segmenter` chỉ nhận `None` hoặc callable, kể cả khi `word_segment=False`.
Constructor không gọi segmenter để kiểm đầu ra; hợp đồng đầu ra AP407 vẫn
được kiểm khi tiền xử lý, bảo toàn nguyên công thức và các vùng toán.

Ví dụ giả chạy hoàn toàn offline từ thư mục gốc repo:

```python
import numpy as np
from src.routers.phobert import PhoBERTRouter

seen = []

def segment(prose):
    seen.append(prose)
    return prose.replace(" ", "_")

for enabled in (True, False):
    seen.clear()
    router = PhoBERTRouter(
        word_segment=enabled, segmenter=segment, device="cpu",
        logits_fn=lambda batch: np.zeros((len(batch), 3)),
    )
    assert router.predict_proba([r"Học sinh tính $x^2  + y$"]).tolist() == [[0.5] * 3]
    assert bool(seen) is enabled

try:
    PhoBERTRouter(word_segment="false")
except ValueError as error:
    assert "word_segment" in str(error)
else:
    raise AssertionError("Cấu hình sai phải bị từ chối")
```

Kiểm bằng `.venv/bin/python -m pytest -q tests/test_phobert_preprocessing_config.py`.
Fixture chặn import backend và nạp model/tokenizer, dùng logits/segmenter giả;
không tải model hoặc truy cập mạng. `segmenter=None` giữ cơ chế lựa chọn mặc
định trước đây khi inference thực được bật. Chi phí API, latency checkpoint và
AUC chưa đo: `unknown`.
