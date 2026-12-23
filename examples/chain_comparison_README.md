# So sánh chain ghép cặp — chỉ offline (AP055)

Không gọi model, không đọc key, không thay runner/metric cũ hoặc rubric Tutor.
Nhận logs checkpoint đã có, hai config khác nhau tường minh:

```bash
.venv/bin/python -m eval.chain_comparison existing.jsonl --left C0 --right C2-mix
```

Hoặc `compare_chain_logs(records, left_config="C0", right_config="C2-mix")`;
`compare_chain_jsonl(path, ...)` tái dùng strict loader hiện hành.
Validation public `summarize_chain_logs` kiểm **mọi** dòng trước lọc config:
schema, duplicate, error/grade và telemetry. Không tự sửa hoặc bỏ dòng hỏng.

## Identity, mẫu số và hướng delta

- Ghép `(split, id, mode)` không theo vị trí. ID giữ nguyên, không strip/coerce.
  `tutor_mode`/`mode` là alias; absent/null = `None`, **không** suy thành `full`.
  Không ghép khác split/mode. Trùng identity trong config bị từ chối, kể cả alias.
- Label có ở cả hai phía mà khác nhau thì lỗi. Label thiếu không suy từ phía kia.
  Label routing không phải correctness grade. `n_pair_graded` cần hai boolean
  `correct`, không cần routing label (label3 thì cần cả hai label=3).
- `n_left_only`, `n_right_only` là identity chỉ có một phía; output kèm danh sách.
  `n_matched = n_pair_graded + n_error + n_unknown` là số **cặp**, không số dòng.
  Error ở bất kỳ phía nào ưu tiên; unknown là cặp không lỗi nhưng thiếu grade.
  Không ép lỗi/chưa chấm thành false. `pairs` giữ grade null và trạng thái riêng.
- Bốn outcome chỉ trên cặp graded. Accuracy mỗi phía dùng cùng `n_pair_graded`;
  delta = **right − left** = (right_only_correct − left_only_correct)/n_pair_graded.
  Mẫu số rỗng cho null, không 0. Không trừ accuracy hai tập ID độc lập.
- `label3` chỉ gồm cặp có **cả hai** label=3; báo matched/error/unknown/graded,
  thiếu metadata riêng. `left/right_rescue_count` đếm correct trên cặp graded;
  `left/right_accuracy` trong block này là rescue rate trên `label3.n_pair_graded`.
  `incremental_right_rescues` = right_only_correct, `lost_left_rescues` = left_only_correct.
  Đây là cứu tương đối với config trái, không là bằng chứng routing label sai/đúng.
- Cost/latency mỗi loại dùng riêng các cặp có hai số đo hợp lệ (kể cả error/unknown).
  `n_pair_measured`, `n_missing`, coverage = measured/n_matched. Mean hai phía và
  mean_delta tính cùng subset; không dùng lower-bound cost thay cost thiếu.
  Thiếu giữ null; số 0 thực sự được chấp nhận. Không diễn giải mean trên coverage
  thấp như tổng chi phí hoặc latency toàn tập.

## Fixture synthetic tính tay

`tests/test_chain_comparison.py::fixture` tạo các dòng success có final_text
`synthetic`, split=val, label=3, config trái C0/phải C2-mix:

| ID | C0 correct | C2-mix correct | phân loại |
|---|---|---|---|
| a | true | true | both_correct |
| b | true | false | left_only_correct |
| c | false | true | right_only_correct |
| d | false | false | both_wrong |
| e | null | true | unknown |
| f | null + error, final_text=null | false | error |
| left | true | không có | left_only |
| right | không có | true | right_only |

Kết quả: mỗi phía 7, matched 6, graded 4, error 1, unknown 1, mỗi only 1.
Bốn outcome đều 1; accuracy hai phía 2/4; delta 0/4=0.
Label3: matched 6, graded 4, rescue mỗi phía 2/4, cứu mới phải 1, mất cứu trái 1.
Chỉ a có cost (1,3), latency (2,1): cost mean delta +2, latency mean delta −1,
coverage mỗi loại 1/6; năm cặp còn lại giữ delta null.
Đảo toàn bộ thứ tự dòng không đổi kết quả; test kiểm trực tiếp các số trên.

Để lập bảng C0–C2-mix sau này, gọi từng cặp config tường minh và hiển thị các
cột coverage/mẫu số cùng delta. Các cặp khác nhau có thể có common subset khác
nhau: không xếp hạng xuyên cặp khi chưa kiểm cohort chung. Helper chưa tạo đồ thị,
không chạy benchmark/resume, không kết luận hiệu quả chain trên val/test thật.
