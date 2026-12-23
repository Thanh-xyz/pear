# SDK nhiều lượt — notebook offline (AP689)

## Cài đặt và thứ tự tái tạo

Từ thư mục gốc repo, dùng Python của môi trường project. Nếu chưa có môi trường:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Cài dependency có thể cần mạng; không phải một phần kiểm chứng offline. Khi đã có
`openai`, `httpx`, `pandas`, `fastapi`, `nbformat`, `nbclient`, `ipykernel`,
`nbconvert`, `pytest` trong môi trường, chạy theo thứ tự:

```bash
.venv/bin/python -m examples.proxy_multiturn_sdk_offline
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/proxy_multiturn_sdk_walkthrough_offline.ipynb
.venv/bin/python -m pytest tests/test_proxy_multiturn_sdk_walkthrough_notebook.py tests/test_proxy_multiturn_sdk_offline.py -q
git diff --check
```

Notebook: [proxy_multiturn_sdk_walkthrough_offline.ipynb](../notebooks/proxy_multiturn_sdk_walkthrough_offline.ipynb).
Harness: [proxy_multiturn_sdk_offline.py](proxy_multiturn_sdk_offline.py).
Không cần `.env`, API key thật, server hay mở cổng. SDK dùng placeholder cố định,
base_url `http://offline.invalid/v1` và HTTP client với ASGITransport in-process;
đây **không phải** chỉ đổi base_url rồi kiểm deployment thật. Base URL phù hợp
OpenAI, nhưng dependency injection của transport là yếu tố bắt buộc cho minh họa offline.

## Đọc bảng và giới hạn

8 case = 4 model (`auto`, `local`, `flash`, `pro`) × 2 mode (`full`, `hint`).
Mỗi case gửi cùng request hai lần: SDK và HTTP in-process (16 POST tổng),
đối soát toàn envelope trừ id/created. Bảng 40 message có thứ tự 0-based,
bảng 8 kết quả liên kết user cuối pipeline thực nhận, mode, ép tầng, assistant,
usage và `x_router`. Lịch sử có assistant cuối để phân biệt “message cuối” với
“user cuối”; không hàm ý backend dùng toàn lịch sử hoặc nhớ hội thoại.

Các số token là fixture; cost USD, latency ms và router ms giữ null/unknown.
Không điền missing bằng zero. Nguồn và fixture có SHA-256 trong output;
synthetic/not_reviewed, không seed ngẫu nhiên. Không có dữ liệu thật hoặc gold.
Hint dùng đúng hợp đồng disclosure hiện hành của proxy; harness không chứa
lời giải nội bộ. Test bổ sung chạy regression hint hiện có với sentinel nội bộ,
không đưa sentinel/trace full vào output notebook.

Test chạy kernel mới, chặn socket/transport ngoài ASGI, ghi request/response
thực và lời gọi backend rồi đối soát DataFrame tại display boundary. Negative
controls sửa user cuối, vai trò message, assistant, mode, cost status hoặc
x_router trong bản sao bảng đều phải bị phát hiện. Run All cũng tự chặn mạng
và thay môi trường tiến trình kernel bằng mapping rỗng (không đọc credential).

Phạm vi này hỗ trợ week06:32,36 và hướng dẫn tái tạo week08:32; chỉ hoàn tất
minh họa SDK offline. Không chứng nhận curl/server thật, demo live, khả năng
nhớ hội thoại, chất lượng hint/model, chi phí thực hay benchmark end-to-end.
