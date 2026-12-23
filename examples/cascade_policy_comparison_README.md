# So ghép cặp cascade A/B — chỉ offline

Chạy từ repo root:

```bash
.venv/bin/python -m examples.cascade_policy_comparison_offline
```

Module xuất JSON strict (`allow_nan=False`); `run_example()` trả payload.
`comparison_tables(payload)` trả hai bảng pandas: từng policy/ID và bảng ghép cặp.
Ví dụ tương tác: `from examples.cascade_policy_comparison_offline import run_example, comparison_tables`;
`rows, paired = comparison_tables(run_example())`; `print(paired.to_string(index=False))`.

- A gọi chính `run_self_consistency_cascade`, cố định k=3, min_votes=2,
  temperature=0.7. Không quét k, không đổi threshold/trích đáp án.
- B gọi chính `run_self_verify_cascade`, mỗi lời giải cheap tier có dispatch Verify
  riêng, Pro là fallback không Verify. Runner không bị sửa.
- Sáu câu/ID/gold synthetic dùng chung, nhưng **lịch response A/B khai báo riêng**
  trong `fixed_fixture()`, generator mới cho mỗi policy/câu. Không giả định cùng trace.
  `different_paths` minh họa A dừng local nhưng B đi Flash.
- Có local, Flash, Pro fallback, thiếu telemetry, false acceptance. Tất cả số
  cost USD/latency s đều là metadata giả theo từng dispatch (kể cả Verify), không
  phải giá thực, hóa đơn hay wall-clock Python. Không có API client/key/network.
- Ledger độc lập của generator kiểm số dispatch, thứ tự tier và tổng runner.
  Bảng có tổng đầy đủ, phần đã biết và số thiếu; một phần thiếu thì tổng vẫn null.
  Tổng policy cũng null nếu có bất kỳ call thiếu. Bảng pandas giữ None, không fill 0.
  Delta B−A chỉ tính khi cả hai giá trị đã biết; tier là cặp giá trị, không trừ tier.
- `false_acceptance`: gold `10`, A đồng thuận `11` (2/3), B trả `11` rồi `CÓ`.
  Cả hai accepted nhưng sai. `pro_fallback_wrong` cũng sai ở cả hai policy:
  fallback không phải acceptance/proof. `correct` chỉ đối chiếu đáp án synthetic
  tường minh, không phải đánh giá lời giải toán học hoặc nhãn routing.

Đây là so hai policy **trên lịch giả được chỉ định**, không ước lượng policy nào
tốt hơn ngoài thực tế. Dispatch B có thể ít hơn A trong một số lịch, nhưng B có
thể đi tầng đắt hơn (different_paths); mọi trade-off phụ thuộc lịch và telemetry
giả. Không dùng sáu câu để suy luận accuracy/latency/cost sản phẩm. SHA-256 của
fixture ràng buộc cả câu, gold, cấu hình, lịch và metadata; không cần seed vì không RNG.

Phạm vi week04:39–44 chỉ là minh họa/kiểm chứng offline. Thực nghiệm val và
đánh giá correctness độc lập vẫn pending; không thay đổi checklist hay notebook51.
