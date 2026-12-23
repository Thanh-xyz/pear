# AP287 — notebook joint errors, offline only

[Notebook](../notebooks/self_consistency_correlated_errors_offline.ipynb) gọi
`examples.self_consistency_correlated_errors_offline.run_example()` đúng một lần.
Không đổi harness AP202, cascade, threshold hay gold. Không API/key/RNG;
seed `null`, fixture SHA-256 được hiển thị trong output. Dùng pandas đọc trực tiếp
payload `rows`, `summaries`, `fixture_sha256`; không fit tương quan.

```sh
.venv/bin/python -m pytest tests/test_self_consistency_correlated_errors_notebook.py tests/test_self_consistency_correlated_errors_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/self_consistency_correlated_errors_offline.ipynb --inplace
git diff --check
```

## Mẫu số và các view

- Hai regime, cùng tám ID `q0`–`q7`, cùng gold chuỗi. Sáu treatment, hai control.
- Mỗi vị trí local đều đúng **2/8**; ba phiếu cùng câu không là ba mẫu IID.
- Mỗi cặp vị trí cùng sai: **4/8** dispersed, **6/8** concentrated; cùng
  **đáp án sai**: **0/8** và **4/8**. Dispersed không có nghĩa độc lập.
- Accepted-wrong: **0/8** và **4/8** trên mọi câu; riêng accepted: **0/7** và
  **4/7**. Fallback q7 đúng gold nhưng không accepted-correct.
- Escalated có thể đồng thời accepted/fallback: không cộng thành partition.
- Calls **51/33**, latency **84/48 giây** cộng dồn, cost **0.564/0.384 USD**:
  tổng synthetic trên tám câu mỗi regime, không wall clock/billing đo thật.

Thay `selected_id` / `selected_regime` (`None` = mọi giá trị) trong cell filter,
chạy lại cell đó để hiển thị query/ledger tương ứng từ cache. `q0` mặc định cho
hai regime; `review_status=not_reviewed`. ID không có trả schema rỗng. Hàm
filter trả bản sao sâu cả local votes; không gây mutation payload. Ledger
chỉ group call thật từ trace, kèm tổng cộng dồn theo câu; bảng transition có
path/outcome và số câu theo regime. Không tái triển khai quy tắc consensus.

Hai figure / sáu panel có legend, trục, đơn vị, mẫu số; trục bar từ 0.
Regression chạy kernel mới cả từ repo root lẫn `notebooks/`, xóa output trước
Run All, chặn socket/DNS trước import harness, spy đúng một lần gọi; đối chiếu
bảng, trace ledger, filter và chiều cao bar với payload harness, kiểm PNG thực.

## Phạm vi được đóng và phần vẫn mở

Đóng phần **minh họa offline** của week04:39,44 về rủi ro đồng thuận và trade-off
latency cộng dồn. Không đóng đánh giá cascade thực tế hoặc ước lượng tương quan
model thật. Thiết kế đồng thời thay cùng sai và cùng đáp án sai; không tuyên bố
tách riêng hai hiệu ứng. Không confidence interval IID, không so model live.
Xem [README AP202](self_consistency_correlated_errors_README.md) để biết fixture
và định nghĩa acceptance/fallback gốc. Report, PNG và manifest của AP287 ở
`data/processed/autopilot/20261222-sol2/artifacts/AP287/`.
