# AP322 — self-consistency: calls không phải output-token budget

Chạy từ repo root, hoàn toàn offline:

```bash
.venv/bin/python -m examples.self_consistency_token_budget_offline
.venv/bin/python -m pytest tests/test_self_consistency_token_budget_offline.py
```

Fixture `synthetic-token-budget-v1` khóa trước 3 câu, bảng correctness **synthetic/assumed**,
hai tape có cùng đáp án và thứ tự nhưng metadata độ dài khác nhau. Độ dài là số token
khai báo synthetic, không phải số token đo bằng tokenizer hay đếm ký tự đáp án hiển thị.
SHA-256 trong output ràng buộc cả correctness, tape, cấu hình và giá giả định.
Không API, key, tải tokenizer/model hay dữ liệu thu nhãn. Dùng `majority_consensus`
hiện có, không sửa cascade, production k, ngưỡng hoặc nhãn routing.

| Đối chứng / lịch | Calls | Output tokens | Coverage | Đúng synthetic / covered |
|---|---:|---:|---:|---:|
| k=3 / short | 9 | 90 | 3/3 | 2/3 |
| k=3 / long | 9 | 270 | 3/3 | 2/3 |
| Ngưỡng 30 token/câu / short | 9 | 90 | 3/3 | 2/3 |
| Ngưỡng 30 token/câu / long | 3 | 90 | 0/3 | unknown (mẫu số 0) |

Giữ min_votes=2, không dừng sớm theo đồng thuận, call cap k=3. Ngân sách reset
cho từng câu, cùng tập câu theo thứ tự khóa trước. Consensus sai ở q2 minh họa
coverage/đồng thuận không phải correctness. Không có đáp án được chấp nhận là abstain,
không ghi là model sai. Báo cả correct/all và accuracy trên covered với mẫu số rõ.

## Chính sách ngân sách chỉ dùng prefix

**Soft stop-after-completion**, không phải hard token cap: dispatch nếu tổng token
đã quan sát nhỏ hơn 30 và chưa chạm k. Chỉ đọc response/usage sau dispatch, tính toàn bộ
call và cho phiếu của nó tham gia đồng thuận, kể cả call khiến tổng vượt 30. Dừng trước
call kế tiếp. Nhân chứng 8 rồi 27 token: dispatch call thứ hai ở prefix 8, tổng 35,
overshoot 5; không nhìn trước 27 để từ chối call. Sổ cái lưu prefix trước dispatch,
token/cost từng call và tổng tích lũy. Test generator sẽ fail nếu đọc suffix sau dừng.

Metadata token thiếu giữ `null`, cộng riêng phần known, tăng unknown count; token-budget
replay dừng fail-closed sau call đó. Fixed-k vẫn có thể tiếp tục nhưng tổng token/cost
vẫn unknown. Giá không cung cấp thì cost unknown. Giá fixture **assumed** $2/triệu
output token chỉ minh họa phép nhân, không phải giá provider, không phải tổng chi phí
(input/reasoning token unknown). Real latency/cost là null. Không suy luận tốc độ thật.

## Ánh xạ checklist và giới hạn

- [week04 dòng 39](../docs/templates/weeks/week04.md#ngày-4-t5-1712-r6-cascade):
  bổ sung đối chứng ngân sách cho ô self-consistency k=3, không thay thử nghiệm val/mẫu 200.
- [week04 dòng 44](../docs/templates/weeks/week04.md#ngày-4-t5-1712-r6-cascade):
  bổ sung phân tích trade-off calls/tokens/coverage/correctness và chi phí giả định;
  latency cộng dồn thực vẫn chưa đo. Không tuyên bố tick xong hai ô thực nghiệm thật.

Kết quả chỉ chứng minh cơ chế accounting trên tape cố định. Ngưỡng token giống nhau
không bảo đảm tổng bằng nhau nói chung vì overshoot; bảng này bằng nhau do độ dài
được chọn chia hết 30. Không khẳng định phương pháp nào tốt hơn trên model thật.
