# Đối soát báo cáo offline (AP166)

Ví dụ này chỉ tạo dữ liệu **synthetic**, không gọi API, không đọc key, không chạy
pipeline hay sửa draft/slide/results của repo. Import module không tạo file.

## Tái tạo từ repo root

Dùng Python của repo; root đầu ra phải là **đường dẫn mới chưa tồn tại**, nằm
trong thư mục tạm truyền rõ. Hàm từ chối root đã tồn tại thay vì ghi đè báo cáo.

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from examples.report_reconciliation_offline import run_walkthrough

with TemporaryDirectory(prefix="ap166-", dir="/tmp/opencode") as temporary:
    root = Path(temporary) / "scratch"
    checks = run_walkthrough(root)
    for name, check in checks.items():
        reconciliation = check["reconciliation"]
        print(name, check["overall_status"], reconciliation["checked_count"],
              reconciliation["mismatch_count"], check["pending"]["total"])
    print((root / "report/draft.md").read_text(encoding="utf-8"))
PY
```

Kết quả mong đợi: `clean PASS 8 0 6`, `tampered FAIL 8 1 6`,
`strict FAIL 8 0 6`. Thư mục tạm được tự xóa sau khi in. Không subprocess;
ví dụ gọi trực tiếp `scripts.check_report_numbers.run_report_check`.

## Luồng artifact → bảng → kiểm

1. Tạo `report/results/observations.csv` với bốn quan sát hoàn toàn bịa đặt.
2. Đọc lại CSV bằng pandas, tổng hợp `summary.csv`: n, accuracy dạng tỷ lệ,
   tổng cost USD; `telemetry.json` chứa mean latency giây và held-out null.
3. Đọc CSV/JSON tổng hợp để render hai bảng trong `report/draft.md` và
   `report/slides_outline.md` **bên trong scratch root**, không điền metric tay.
   Accuracy là correct/n × 100; cost là tổng/n quan sát chứ không cost mỗi câu;
   latency là trung bình trên cùng n, không phải p50. Scope ghi ngay cạnh bảng.
   Ô latency dùng suffix liền số (`3.000s`), đúng định dạng checker hiện hỗ trợ;
   không chèn khoảng trắng trước `s` (`3.000 s` không parse được).
4. `metrics_map.json` ánh xạ n và ba metric cho mỗi tài liệu (8 ô).
   Accuracy scale=100; sai số cho phép lần lượt n=0, accuracy=0.005 điểm phần
   trăm, cost=0.00005 USD, latency=0.0005 s theo độ làm tròn hiển thị.
5. Chạy checker trên bản sạch; thay đúng một số accuracy trong scratch draft
   tăng một điểm phần trăm; chạy lại để thấy `number_mismatch`; khôi phục
   draft trong `finally`. `walkthrough_checks.json` lưu cả kết quả tamper.
6. Kiểm strict: FAIL vì pending, dù số synthetic vẫn khớp. File Markdown cuối
   cùng là bản sạch, không giữ số bị sửa tay.

Held-out không có số đo: JSON giữ `null`, Markdown giữ nguyên ba ô
`[PENDING_TEST_RESULT]` ở mỗi tài liệu; n là `unknown`, không thay bằng 0.
Các ô này **không có mapping nguồn số**: checker hiện đòi nguồn numeric trước
khi đối soát, vì vậy không dựng nguồn giả chỉ để tăng `pending_skipped_count`.
Chúng được kiểm qua bộ quét pending (6 tag), không tính vào 8 ô đã đối soát.
Test còn kiểm JSON null và tag không bị thay đổi qua các lần chạy.

## Giới hạn và kiểm thử

```bash
.venv/bin/python -m pytest tests/test_report_reconciliation_offline.py tests/test_check_report_numbers.py
git diff --check
```

PASS chỉ chứng minh **arithmetic consistency giữa ô có mapping và artifact**,
không xác minh quan sát nguồn là đúng, chất lượng model, split/leakage, khoảng
tin cậy hay nghiệm thu khoa học. Số trong prose không mapping không được bảo
chứng. Không tuyên bố hoàn tất báo cáo/slide hoặc có kết quả held-out. Mọi cost
ở đây là dữ liệu giả có đơn vị USD, không phải giá provider đã xác minh.
