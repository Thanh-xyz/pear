# METRIC-01 / LABEL-01-PREP — triển khai offline

Run `163803-146287-metrics-labels-offline`, tuần 02. Người dùng yêu cầu tiếp tục; làm phần độc lập với lựa chọn Gemini/ngân sách. Không gọi model, không giả response, không tạo nhãn thực khi thiếu log.

## Phạm vi và tiêu chí

1. `src/metrics.py`: accuracy trên observations hợp lệ kèm mẫu số; cost tổng chỉ có khi đủ chi phí; latency quantile trên observations có đo. PGR/APGR/CPT có hợp đồng rõ, không clip PGR âm/>1. Bootstrap mean có seed và báo missing.
2. `src/labeling.py` + `scripts/make_labels.py`: strict JSONL, kiểm dataset/version/manifest/question hash và model/config contract. Lấy response hợp lệ cuối cùng, không để lỗi về sau xóa response hợp lệ trước đó. Regrade bằng cùng bộ chấm; mismatch không tự sửa ngầm.
3. Label0/1/2 là tier đúng đầu tiên trong thứ tự local/flash/pro. Label3 chỉ khi đủ ba response hợp lệ và đều sai. Error/missing/truncated/no-pred giữ unknown; usage/cost chưa biết không biến thành0. Thiếu model/config contract thì không tiêu thụ log đã có.
4. CLI mặc định check-only, output rõ incomplete; ghi file phải chỉ định output, không ghi đè. Không ghi canonical labels trên log thiếu nếu không có cờ cho phép incomplete tường minh.
5. Tests bằng ví dụ tính tay và fixtures synthetic có nhãn rõ, không ghi thành model benchmark. Notebook14 RunAll process sạch, dùng chung logic CLI; readiness trên V2/pilot30 phải phản ánh response thực đang thiếu.

## Quy ước metric

- APGR: tích phân hình thang trên curve đầy đủ strong-call share[0,1], nội suy tuyến tính; không gọi đây là tái tạo chính xác phép xấp xỉ10điểm của paper. Cần x duy nhất, không extrapolate.
- CPT: call share nhỏ nhất trong các điểm đã đánh giá đạt target PGR; không nội suy thành kết quả model chưa đo. Target dùng fraction0.5/0.8.
- PGR khi gap strong−weak không dương trả undefined; đây là convention kiểm điều kiện của project. Accuracy, call share và cost là các đại lượng khác nhau.
- Bootstrap là mean bootstrap iid của observations đã biết; chưa thay thế paired/grouped design khi đánh giá router thực. Báo n/missing/seed/CI; không suy population từ fixture.

## Trạng thái

DONE phạm vi code/offline:469tests PASS/3,99s;Notebook14 clean-process IPythonRunAll4cells/0errors/1,347s,visualQA PASS.Readiness thật0assigned/30unknown,logs0/tier;không modelcall/khôngfilelabels thực. Dữ liệu V2 và pilot IDs giữ nguyên; không sửa gold/split/quarantine/model config. Kết quả cập nhật trong [progress](../progress.md), [task board](../next-steps.md), [week02](../weeks/week02.md). Report ngày chỉ ghi việc đã thực chạy.


## CLI hiện hành

```bash
.venv/bin/python -m scripts.make_labels \
  --data data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl \
  --scope-selection data/processed/audits/2026-12-02/154927-811294-related-work-review/pilot-selection.json \
  --check-only
```

Đã chạy lần check-only trong run hiện hành,exit2=INCOMPLETE;không cần chạy lại chỉ vì prose. Summary ở [label-readiness.json](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/label-readiness.json). Khi cólogs thực cần`--contract`JSON với ba field dataset identity,tier_order local/flash/pro,vàtiers→model/generation_config_sha256 từcấu hình đãchốt. Contract giá/model không được tự lấy từ log chưa tin cậy. Outputcomplete cầnchỉđịnhpath mới;không overwrite.

[Notebook14](../../../notebooks/14_metrics_and_label_readiness.ipynb) hiển thịreadiness thật vàví dụ tính tay synthetic. Không dùngví dụ đó làmAPGR/CPT/CI của model.
