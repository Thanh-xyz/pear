# Tuần 2 (30/11 – 06/12): Chạy 3 tầng → Tạo nhãn → Baseline

> **GIT-02 DONE — đã push và merge vào `main` bằng Thanh-xyz.** PR #4, merge commit `e009dce`; local `main` đã đồng bộ với GitHub sau merge. Secret/diff/link checks đạt; 60 hash code/config/tests và 222 file bất biến đối chiếu read-only không lệch. Dùng lại kết quả 652 tests PASS vì code không đổi; PR không có status checks được báo cáo. Không gọi model/API trả phí. [Report](../../2026-12-03/reports/114145-154081-git-publish-merge.md).

> **PILOT-01-LOCAL-OFFLINE DONE — scope6** `110517-348223-local-offline-microbatch`:6localresponses thật/selfreview6 (3correct3incorrect),auto2unknown;rawjoin4valid/30,labels0assigned/30unknown. Notebook18 7cells/10tables/1hình/visualQA PASS;652testsPASS. Nhánhlocalriêng,full3-tiergatevẫnBLOCKED. [Report](../../2026-12-03/reports/110517-348223-local-offline-microbatch.md).


> **LABEL-01-GRADER-PREP DONE — offline** `095045-696061-grader-offline-audit`: strict-output-v2,93/93syntheticcontracts,649tests PASS;Notebook17 7cells/8tables/1hình/guard/visualQA PASS. Readiness thật0assigned/30unknown/results0; manualgraderreview chưa làm. [Report](../../2026-12-03/reports/095045-696061-grader-offline-audit.md) · [Checklist kiểm tay](../grader-pilot-checklist.md).


> **BASELINE-01-PREP DONE — offline** `092427-062762-baseline-offline-preparation`: shared B0–B3/twooracles,33tests mới/full537PASS;Notebook16 7cells/7tables/1hình synthetic,guard/visualQA PASS. Real30train readiness0assigned/30unknown/results0; chưa benchmarkmodel. [Report](../../2026-12-03/reports/092427-062762-baseline-offline-preparation.md) · [Plan](../baseline-preparation.md).


> **EDA-01-STRUCTURE DONE offline** `090305-319356-eda-structure-offline`: Notebook01 external clean kernel7code/0errors/8tables/3figures, 504tests PASS/4,15s, visualQA PASS. Người dùng chọn chỉoffline03/12; không gọi model, routing EDA/baseline thực vẫn BLOCKED. [Report](../../2026-12-03/reports/090305-319356-eda-structure-offline.md) · [Plan](../eda-structure.md).

> **MODEL-01-MIGRATE DONE preparation** `194328-259319-gemini-migration-preparation`: profile candidate, sửa countTokens/system instruction và bỏ temperature;487tests PASS;Notebook15 clean RunAll5cells/0errors. Metadata2/2/count2/2PASS,105input/model;generation0. Chờ chốt candidate +USDcap đềxuất2USD;smoke vẫn1/3,tuần vẫn PARTIAL. [Report](../../2026-12-02/reports/194328-259319-gemini-migration-preparation.md).


> **Trạng thái:** PARTIAL cho code/offline; TODO/BLOCKED cho inference/nhãn/EDA/baseline thực; input local hiện hành là `150506-226498-data-registry-v2` (2.995/MATH900, native verify/Notebook12 PASS). Human review theo xác nhận người dùng; dry-run đã pin 30 train IDs cho ba tầng, smoke local đã PASS1/3;Gemini bị chặn do alias đổimodel từ2026-12-01,pilot dataset chưa chạy. Guards và410tests đạt;Notebook13 đãlưu output. [Report mới](../../2026-12-02/reports/160510-610925-model-run-guards.md). Xem [progress](../progress.md) và [task](../next-steps.md). Cập nhật templates ngay sau mỗi kết quả mới, kể cả partial/fail/blocked. Không khởi chạy dài chỉ vì đến ngày trong lịch.

**METRIC-01 / LABEL-01-PREP DONE code/offline:**469tests PASS/3,99s;readiness0assigned/30unknown,missing30/tier;Notebook14 cleanRunAll4cells/0errors/1,347s vàvisualQA PASS. Actualinference/nhãn/EDA/baseline chưa hoàn tất. [Report](../../2026-12-02/reports/163803-146287-metrics-labels-offline.md).

**Mục tiêu:** có log đầy đủ của 3 tầng trên toàn bộ ~3.000 câu, file nhãn routing, phân tích dữ liệu (EDA) và số liệu baseline. Từ cuối tuần này **không cần gọi API cho router nữa**.

**Code đã kiểm:** `scripts/make_labels.py`, `src/labeling.py`, `src/metrics.py` và `notebooks/14_metrics_and_label_readiness.ipynb`. `notebooks/01_eda.ipynb` đã có EDA cấu trúc offline; EDA routing và số liệu baseline model thực vẫn chưa làm.

---

## Ngày 1 (T2 30/11): Khởi động các lượt chạy dài

- [x] Nhánh PILOT-01-LOCAL-OFFLINE: thu6prefixIDs local/loopback/cap6; dữliệuthật, không phải chạytoànbộ hoặc fullthree-tierpilot.

- [ ] **Tối:** chạy tầng local qua đêm (chạy nền, có log):
  ```bash
  nohup python -m scripts.run_models --tier local > logs/local.log 2>&1 &
  ```
- [ ] Chạy Flash toàn bộ (nhanh, rẻ): `python -m scripts.run_models --tier flash`
- [ ] Bắt đầu Pro theo từng split để kiểm soát quota: `--split test` → `--split val` → `--split train`.
  Nếu quota theo ngày (RPD) thấp thì rải ra nhiều ngày. Lệnh chạy tiếp được nên cứ chạy lại mỗi ngày.

## Ngày 2 (T3 01/12): Bộ metric

- [x] Viết `src/metrics.py` (code đã kiểm;không phải metricbenchmark thực):
  - `accuracy`, `total_cost`, `latency_p50/p95`
  - `pgr(acc_router, acc_weak, acc_strong) = (acc_router - acc_weak) / (acc_strong - acc_weak)`; gap không dương thì undefined theo convention project. Không clip giá trị âm/>1.
  - `apgr(curve, acc_weak, acc_strong)`: diện tích PGR theo strong-model call share [0,1], cần cả curve; ghi rõ grid/interpolation. Đối chiếu paper trong [related_work.md](../notes/related_work.md).
  - `cpt(curve, target_pgr, acc_weak, acc_strong)`: share nhỏ nhất trong các điểm đã quan sát đạt target fraction0.5/0.8; không nội suy, không đạt thì trảNone. CPT(80%) không phải accuracy80%; USD vàlatency tính riêng.
  - `bootstrap_ci(values, n=1000)`
- [x] Unit tests metric bằng ví dụ tính tay,coverage/missing/invalidcurve/seed;fullsuite469PASS.

## Ngày 3 (T4 02/12): Tạo nhãn

- [x] LABEL-01-GRADER-PREP offline:93fixture contracts/112newtests/full649PASS, diagnostics nullable; giữ parser dữ liệu legacy và unknown propagation. Đây chưa phải nghiệm thu grader trên pilot thật.
- [ ] LABEL-01-GRADER-MANUAL PARTIAL: đãassistantself-review6/6localmicrobatch theo [checklist](../grader-pilot-checklist.md),3correct3incorrect; khônghuman/independent/toàn30×3tier. Haiungradedmanualoverlay chưaáp vàojoin.

- [x] Viết `scripts/make_labels.py` +shared`src/labeling.py` (code/fixtures/CLIreadiness đạt;actual labels0):
  - StrictJSONL +dataset/version/manifest/question hash +explicitmodel/configcontract;dùng response hợp lệ cuối cùng vàregrade bằng bộchấm dùngchung. Error/truncated/no-pred không xóa response hợp lệ trước đó;grading mismatch đưa finding,không tự sửa ngầm.
  - Join theoID/hash;nullable`correct_{tier}`,`cost_usd_{tier}`,`latency_s_{tier}`,`input_tokens_{tier}`,`output_tokens_{tier}`,`thinking_tokens_{tier}`;không nhận latency legacy làend-to-end.
  - Chỉ khi đủ response hợp lệ cho phạm vi ba tầng: `label` = tầng rẻ nhất đúng (0/1/2), `3` nếu không tầng nào đúng. Response lỗi/thiếu giữ unknown/chưa gán nhãn, không coi là sai.
  - Nhãn nhị phân phụ: `need_strong = label >= 2` (dùng cho router 2 tầng).
  - Chỉ ghi khi chỉ định`--output`,không overwrite;missingthì check-only hoặc`--allow-incomplete` tườngminh. Đợt này không tạo filelabels thực.
- [ ] Kiểm tra tính hợp lý: câu local đúng mà Pro sai có nhiều không? (Hiện tượng này gọi là *non-monotonic*: model yếu đúng, model mạnh sai.) Ghi tỉ lệ lại, đây là một quan sát thú vị cho báo cáo.

## Ngày 4 (T5 03/12): EDA

`notebooks/01_eda.ipynb`:
- [x] EDA-01-STRUCTURE: nguồn/split/answer-type/MATH-level, độ dài train, group integrity; 8 bảng/3 hình từ dữ liệu thật, external clean RunAll/visual QA/504tests PASS. Đây chỉ là EDA cấu trúc, không thay năm tiêu chí EDA routing bên dưới.
- [ ] Accuracy, chi phí và latency trung bình của từng tầng theo từng nguồn (bảng + bar chart).
- [ ] Phân bố nhãn 0/1/2/3 theo nguồn (stacked bar). Kỳ vọng: ViMathQA chủ yếu nhãn 0, MATH L5 chủ yếu nhãn 2–3.
- [ ] Quan hệ độ dài câu hỏi với nhãn; quan hệ MATH level với nhãn.
- [ ] Phân bố số output token theo tầng (Pro có thinking nên tốn hơn nhiều?).
- [ ] Xem tay 10 câu mỗi nhãn để hiểu cảm tính "câu khó" trông như thế nào. Ý tưởng feature cho R1.

## Ngày 5 (T6 04/12): Baseline + Oracle

- [x] BASELINE-01-PREP: code/fixtures/CLI/Notebook16 offline đã kiểm; full537tests/cleanRunAll/visualQA PASS. Mọi kết quả minh họa là synthetic; các tiêu chí baseline thực dưới đây chưa đạt.

- [ ] Tính trên **val** và **test**:
  - B0 luôn local, B1 luôn Flash, B2 luôn Pro
  - B3 ngẫu nhiên local→Pro với p = 0, 10, …, 100%; kỳ vọng là hỗn hợp tuyến tính, realization hữu hạn có thể dao động. Báo requested/realized share và metric hai curve riêng.
  - **B\* Oracle:** báo tier-order Oracle theo nhãn hiện hành và min observed-USD Oracle riêng khi biết đủ cost của các tầng đúng. Cảba sai fallbacklocal, không bỏ dòng/cho cost0. Đây là hindsight benchmark, không phải router triển khai được hoặc latency đo cả overhead.
- [ ] Vẽ đồ thị Cost–Accuracy đầu tiên chỉ với baseline + oracle → `report/figures/pareto_baselines.png`.
- [ ] Viết 1 đoạn nhận xét: khoảng cách giữa B2 và B\* lớn cỡ nào, tức là router có thể tiết kiệm tối đa bao nhiêu.

## Ngày 6–7 (T7–CN 05–06/12): Hoàn tất + dọn dẹp

- [ ] Rà/retry các câu lỗi API trong giới hạn lượt/thời gian/chi phí được giao; mục tiêu phủ≥99% trong phạm vi đã chốt, không lập vòng lặp vô hạn.
- [ ] **Đóng băng test set:** ghi số dòng và hash `sha256sum data/processed/labels.jsonl` vào docs/templates/progress.md.
- [x] Đã có README tái tạo pipeline hiện hành; version đầy đủ/response thí nghiệm vẫn cần cập nhật sau khi chạy thật.
- [ ] Tổng kết tuần vào docs/templates/progress.md.

---

## Bàn giao cuối tuần 2

| Bàn giao | Tiêu chí |
|---|---|
| `responses/{local,flash,pro}.jsonl` | Phủ ≥ 99% câu |
| `labels.jsonl` | Đủ cột cho cả 3 tầng |
| `src/metrics.py` + test | APGR/CPT đúng trên ví dụ tay |
| EDA notebook | ≥ 5 bảng/hình |
| Bảng baseline B0–B3, B\* | Trên val + test |

## Nếu bị trễ / hết quota

- Có thể lập phạm vi chạy Pro trên Flash sai và một mẫu Flash đúng, nhưng response chưa chạy phải giữ thiếu/unknown. Không giả định Pro đúng để tạo nhãn hoặc điểm benchmark. Phân tích giả định nếu có phải tách riêng khỏi số đo/nhãn thực và nêu bằng chứng/mẫu số.
- Local chưa xong: làm router 2 tầng Flash/Pro trước, tầng local bổ sung sau.

## Checkpoint

Sau mỗi kết quả mới, coordinator cập nhật checklist/tiến độ/task chung ngay; subagent trả templates_delta. Truyền rõ --data version đã QA và dùng cùng pilot ID; không suy nhãn từ lỗi/thiếu response. Commit/push/merge chỉ theo yêu cầu lại của người dùng.

Localmicrobatch launcherimportFAIL trướcgeneration0; đãlưu receipt vàsửaROOT, cap6khôngđổi. Run`110517-348223-local-offline-microbatch`.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:1/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:2/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:3/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:4/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:5/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.

Localoffline checkpoint`110517-348223-local-offline-microbatch`:6/6rawresponses,manualreviewpending,paid0/fullgateBLOCKED.
