# ProxyPipeline constructor preflight — offline

AP521 bổ sung bằng chứng **offline cho week06 dòng 22**, không phải nghiệm thu
pipeline/live hay benchmark thật. Không cần checkpoint, encoder hoặc API key.

```bash
.venv/bin/python -m pytest tests/test_proxy_constructor_preflight.py tests/test_proxy_pipeline.py tests/test_proxy_control_type_preflight.py
```

Constructor yêu cầu:

- `pro_chain_config`: chuỗi thuộc `src.chains.chain.CHAIN_CONFIGS`.
- `enable_cache`: Python `bool`, không nhận số, chuỗi hoặc `numpy.bool_`.
- `client_factory`, `cascade_check`: `None` hoặc callable. Không kiểm truthiness;
  callable falsey hay có `__bool__` ném lỗi vẫn được giữ nguyên identity.

Giá trị sai gây `ValueError` có tên trường trước `joblib.load`, tạo
`SemanticCache` hay dispatch callback. Test dùng spy và chặn network/default
client; kiểm cả các cấu hình chain hợp lệ, mặc định `C2-mix`, cache bật và
callback mặc định khi truyền `None`. Tắt cache vẫn giữ hành vi tạo hai cache
như trước; thay đổi này không điều chỉnh chính sách cache hay threshold.

Ví dụ chỉ tạo đối tượng bằng dependency giả, không gọi model:

```python
from proxy.pipeline import ProxyPipeline

def fake_factory(tier):
    raise AssertionError("No inference in this constructor example")

pipeline = ProxyPipeline(client_factory=fake_factory, enable_cache=False)
assert pipeline.client_factory is fake_factory
```

Kiểm mode/force_tier, telemetry router và adapter error không thuộc thay đổi
constructor này. Chất lượng routing, latency/cost và benchmark live chưa đo
(`unknown`); coordinator không tick nghiệm thu thực nghiệm từ test mock.
