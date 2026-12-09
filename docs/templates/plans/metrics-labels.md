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

## Tiếp tục đóng đầu ra ngày07/12/2026

Run `140503-319987-partial-task-closeout`. Coordinator dùng CLI export hiện có, không sửa runtime logic: pin input từ diagnostic audit; xuất nhãn70train vào run folder mới, giữ attribution/21findings vàkhông ghi canonicalfull labels; đối chiếu toàn bộ210targets/70labels với response_observations độc lập, stringID/gold và provenance. Notebook42 đọc/parity/RunAll/visual; hash/link/diff/readback. Đồng thời sửa trạng thái task kỹ thuật đã xong và ghi blocker chính xác; không tăng coverage hoặc đổi giới hạn API.

Kết quả continuation: export70READY/0unknown,210targets/70labels khớp;Notebook42clean4code/0errors/4tables/1,889s vàvisualPASS. [Report](../../2026-12-07/reports/140503-319987-partial-task-closeout.md).

## LABEL toàn bộ được ưu tiên trước router

Run `141759-054742-full-dataset-labels`. User: “gắn label cho toàn bộ trước đi”. Target2.995rows/train2008/val493/test494; giữ model/prompt/config/gold/split, không tune heldout. NativeCLI export toàn bộ với allow-incomplete tường minh, rồi kiểm70labels có sẵn giữ nguyên/2925null; ghi missing-ID/tier queue và source/splitstats. Notebook43 dùng CLI/sharedlogic, cleanRunAll/visual/hash. Status tổng thể chỉ DONE khi2995labels thực; full-row export chưa thay nghiệm thu đó. Không gọi generation khi quota gate chưa đạt, không reset spent caps.

Kết quả fullscope: export2995rows chỉ70assigned/2925null;queue8775slots. Notebook43clean4code/0errors/4tables/2,243s, parity/visualPASS. Goal all-labels vẫnPARTIAL/BLOCKED theo provider proof; không phát sinhmodel/API hoặc thay caps.

## Chẩn đoán blocker ngày07/12

[Report](../../2026-12-07/reports/143733-169579-labeling-blocker-diagnosis.md):điều kiệnexactremaining/nativeframing/exclusivity làguardtrongrunner, chưaphảiproviderdeny mới. Cần hướngrunnerchunks/checkpoint/resume/stop429/cumulativecaps rõ trước fullcollection; khônglặpmetadatađểthayproof, khôngbypassguardhiệnhành. Chẩnđoánkhôngđồngnghĩađãsửacode/launch.
