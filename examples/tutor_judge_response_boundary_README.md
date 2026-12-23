# Tutor judge fixture response boundary (AP426)

Đây là fault matrix **offline**, không phải điểm judge thật hay bằng chứng chất lượng Tutor.
Không gọi API, không đọc key, không thay rubric hoặc schema packet.

Chạy từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest tests/test_tutor_judge_replay.py tests/test_tutor_judge_response_boundary.py
```

Regression ở `tests/test_tutor_judge_response_boundary.py` kiểm:

| Response fixture | Kết quả mong đợi |
| --- | --- |
| `text=None`, bool, integer, float, bytes chứa JSON tốt, dict điểm tốt, list | `invalid_rubric_response`, không ép kiểu hay sinh điểm |
| Chuỗi rỗng, whitespace, JSON hỏng, điểm ngoài 1–5 | `invalid_rubric_response` |
| `error` khác `None`, kể cả chuỗi rỗng/false/0/dict, và text JSON tốt | `response_error`; không gọi parser, không ghi scores/rationale hay error body |
| Chuỗi JSON tốt ở đầu và cuối | `success` của plumbing; vẫn chỉ là fixture |
| Lỗi lập trình giả lập `RuntimeError` trong parser | Truyền lỗi ra ngoài, không mở rộng catch để che bug |

Packet hỗn hợp có **15 item = 2 success + 13 error**. Kiểm đủ thứ tự, số lượt fixture,
config/id/mode/payload_hash, packet_hash, rubric_version và packet đầu vào không đổi.
Mỗi record giữ `reviewer_kind=fixture`, `review_status=not_reviewed`; usage/cost ở cấp
replay vẫn `null` (unknown), không thêm telemetry giả ở cấp record.

Parser chung đã từ chối các kiểu không phải chuỗi bằng `ValueError`; replay đã bắt
đúng lỗi này từng item. Vì vậy AP426 chỉ bổ sung regression, không sửa production code,
parser, annotation `FixtureResponse`, schema hay định nghĩa điểm. Các giá trị sai kiểu
được cố ý truyền vào dataclass trong test để kiểm boundary runtime (annotation không
tự validate dữ liệu).
