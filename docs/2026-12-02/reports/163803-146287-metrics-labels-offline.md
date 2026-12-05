# METRIC-01 và LABEL-01-PREP — kết quả offline

- Ngày2026-12-02, `Asia/Ho_Chi_Minh`; run `163803-146287-metrics-labels-offline`, sinh bằng `src.reporting.new_report_run("metrics-labels-offline")` khi bắt đầu scope mới.
- Người dùng yêu cầu tiếp tục trong lúc đợt guard đang bàn giao. Đã chốt kiểm guard trước khi làm phần metric/label độc lập; không chạy lại smoke/paid inference hoặc bước đã hoàn thành.
- **METRIC-01 / LABEL-01-PREP DONE phạm vi code/offline. LABEL-01 thực vẫn BLOCKED bởi thiếu response.**
- [Progress](../../templates/progress.md) · [Task board](../../templates/next-steps.md) · [Kế hoạch](../../templates/plans/metrics-labels.md).

## Việc thực chạy và thay đổi

Tạo `src/metrics.py`: accuracy có missingness rõ, cost tổng unknown nếu thiếu, latency quantile trên observations có đo, PGR/APGR/CPT và iid mean bootstrap có seed. Summary báo số dòng, observed/missing và known subtotal riêng, không biến unknown thành0.

Tạo `src/labeling.py` và `scripts/make_labels.py`: strict JSONL, không bỏ qua dòng đuôi hỏng; kiểm dataset/version/manifest/question hash và explicit tier/model/config contract. Scope có ID/hash và split kiểm nhất quán. Regrade bằng `src.answer_extract.grade`; khác log trở thành finding, không tự sửa ngầm. Chỉ giữ response hợp lệ cuối cùng; error/truncated/no-pred về sau không xóa response hợp lệ trước đó.

Chỉ gánlabel0/1/2/3 khi đủ ba answer hợp lệ trong thứ tựlocal/flash/pro;label3 nghĩa là đủ ba và đều sai. Lỗi/thiếu giữnullable;usage/cost thiếu hoặc retry có chi phí chưa rõ giữnull, latency không được xác nhận end-to-end giữunknown. CLI mặc định check-only; export cần chỉ địnhoutput mới, khôngoverwrite. Export thiếu cầncờallow-incomplete tườngminh. Không tạo canonical labels từlog thiếu trong đợt này.

Tạo `tests/test_metrics.py`, `tests/test_labeling.py`:59cases mới gồm ví dụ tính tay,curve thiếu/duplicate/wrongendpoint,seed,contract/model/hash mismatch,grade disagreement,valid trước error sau,JSONL hỏng,CLIcomplete export vàscope sai split. Fixture synthetic trong thư mục test tạm, không lưu thành model responses hoặc benchmark.

## Metric contract và giới hạn

- APGR dùng tích phân hình thang trên fullcall-share[0,1],điểm x duy nhất vàendpoint bằngbaseline weak/strong;không extrapolate. Đây không phải tái tạo chính xác estimator10điểm của paper.
- CPT làcallshare nhỏ nhất trong **các điểm đã đánh giá** đạt targetPGR,fraction0.5/0.8;không nội suy thành modelrun chưa đo. Không lẫnCPT80% vớiaccuracy80% hoặcUSD.
- Gap strong−weak không dương trảundefined theo convention project. PGR có thểâm/>1,không clip.
- Bootstrap làiid mean bootstrap trênobservations đã biết,có n/missing/seed;chưa thay paired/grouped design cho evaluation thực.

Các convention đối chiếu [related work đã đọc ở đợt trước](../../templates/notes/related_work.md). Không browse/research lại paper hoặc giả định chất lượng/chi phí model.

## Kết quả thực chạy

| Kiểm tra | Kết quả |
|---|---|
| Targeted tests ban đầu |57PASS/1,20s |
| Full suite cuối |**469PASS/3,99s**,thêm59cases so với410ởđợtguard |
| Native CLI readiness |Check-only trênpilot30;exit2=INCOMPLETE nhưthiếtkế |
| Scope |30trainIDs,seed42;MATH8/VG8/VM7/VNH7 |
| Nhãn đã gán /unknown |**0/30**;không ghi filelabels |
| Mỗi tầng local/flash/pro |0response records,0valid IDs,30missing IDs |
| Response findings |0records/0IDs vìkhông cólogs;không làkếtluận dataset toán sạch |
| Accuracy/cost/latency pilot |unknown;không báo0 vàkhông suy từprobe local1câu |
| Notebook14 |Clean Pythonprocess/in-processIPython,4codecells,0errors,1,347s;1embeddedPNG,visualQA PASS |
| Model generation mới |0;không Gemini/Ollama mới,không fakeproviderresponse |

[Targeted tests](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/tests-targeted.json) · [Full tests](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/tests-full.json) · [Readiness JSON](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/label-readiness.json) · [CLI execution](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/readiness-execution.json).

Fullsuite chạy sau hai integration tests bổ sung vềcompleteCLIexport vàscope split. Không rerun fulltests sau chỉ sửaprose. ReadinessCLI được chạy một lần;Notebook14 dùnglogicshared trêninputthật để read-back,không gọi lại model.

## Notebook và dữ liệu

[Notebook14](../../../notebooks/14_metrics_and_label_readiness.ipynb) làgiao diện offline,cùnglogicCLI,kiểmsource/inputhashes vàscope30. Bảng actualreadiness/metricunknown tách rõ khỏi toyAPGR/CPT/bootstrap. Hình cótitle/footer **SYNTHETIC**,đãrender vàxem trực tiếp;axespercent/zero/readability/overlap đạt. RunAll không tạo labels hoặc modelcall. Đây làIPython trongprocess sạch,không giả làexternalJupyterkernel.

[Execution](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/notebook14-execution.json) · [VisualQA](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/notebook14-visual-qa.json).

V2 vẫn2.995rows,train/val/test2008/493/494. DatasetSHA`4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`;manifestSHA`f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`. ID/goldchuỗi,kýhiệutoán,registry vàoldnotebooks giữhash;khôngfix/exclude/quarantine/split mới. Humanreview đãđược người dùng xácnhận từtrước,không tựthêmcoveragecertification.

## Bàn giao và Git

Cập nhật dashboard/progress/next-steps/metrics-labels/week02 sau57tests,readiness,469tests vàNotebook. Code metrics/labelprep DONE;actualinference/labels/EDA/baseline vẫn chưa đạt. Week02 PARTIAL code/offline;week01/modelsmoke1/3 không tựđổi thànhDONE. Gemini/pilot vẫn cầnmodelIDthật vàUSDcap theo [model-pilot](../../templates/plans/model-pilot.md);hai aliascũ bịchặn,không tự đổi config.

File mới: `src/metrics.py`, `src/labeling.py`, `scripts/make_labels.py`, `tests/test_metrics.py`, `tests/test_labeling.py`, `notebooks/14_metrics_and_label_readiness.ipynb`, `docs/templates/metrics-labels.md`;tracking vàreport/index cậpnhật. Sourcecodeguard/clients vàcác thayđổi cósẵn không bị sửa. [Tracking trước final](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/tracking-before-final.json).

Bằngchứngread-only hashes/local links/diff/read-back/Git ở [handoff-checks.json](../../../data/processed/audits/2026-12-02/163803-146287-metrics-labels-offline/handoff-checks.json). Khôngstage/commit/push/merge;branch`data/math-gold-batch02`,workspace dirty cósẵn đượcgiữ.

Kết quả kiểm bàn giao thực chạy: **PASS**, 65/65 protected baseline files giữhash;5newsource/testhash khớp;Notebook14 có4codecells/0erroroutputs/1embeddedPNG;local links0broken và`git diff --check`exit0. Không test lại sauprose.
