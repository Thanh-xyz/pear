# Tuần 2 (30/11 – 06/12): Chạy 3 tầng → Tạo nhãn → Baseline

> **Trạng thái:** TODO cho inference/labels/metrics/EDA/baseline; đang ở lịch tuần2 nhưng dữ liệu tuần1 đã build2.996/MATH900; smoke/pilot ba tầng chưa đạt. Xem [progress](../progress.md) và [task](../next-steps.md). Cập nhật templates ngay sau mỗi kết quả mới, kể cả partial/fail/blocked. Không khởi chạy dài chỉ vì đến ngày trong lịch.

**Mục tiêu:** có log đầy đủ của 3 tầng trên toàn bộ ~3.000 câu, file nhãn routing, phân tích dữ liệu (EDA) và số liệu baseline. Từ cuối tuần này **không cần gọi API cho router nữa**.

**Code cần viết:** `scripts/make_labels.py`, `src/metrics.py`, `notebooks/01_eda.ipynb`.

---

## Ngày 1 (T2 30/11): Khởi động các lượt chạy dài

- [ ] **Tối:** chạy tầng local qua đêm (chạy nền, có log):
  ```bash
  nohup python -m scripts.run_models --tier local > logs/local.log 2>&1 &
  ```
- [ ] Chạy Flash toàn bộ (nhanh, rẻ): `python -m scripts.run_models --tier flash`
- [ ] Bắt đầu Pro theo từng split để kiểm soát quota: `--split test` → `--split val` → `--split train`.
  Nếu quota theo ngày (RPD) thấp thì rải ra nhiều ngày. Lệnh chạy tiếp được nên cứ chạy lại mỗi ngày.

## Ngày 2 (T3 01/12): Bộ metric

- [ ] Viết `src/metrics.py`:
  - `accuracy`, `total_cost`, `latency_p50/p95`
  - `apgr(acc_router, acc_weak, acc_strong)`: diện tích dưới đường cong / khoảng cách (theo RouteLLM)
  - `cpt(curve, pct)`: % lượt gọi model mạnh tối thiểu để đạt pct% khoảng cách hiệu năng
  - `bootstrap_ci(values, n=1000)`
- [ ] Unit test cho metrics bằng ví dụ tính tay.

## Ngày 3 (T4 02/12): Tạo nhãn

- [ ] Viết `scripts/make_labels.py`:
  - Đọc 3 log cùng dataset version/hash trong `data/responses/<version>-<hash>/{local,flash,pro}.jsonl`, lấy **dòng không lỗi cuối cùng** của mỗi id (dùng `latest_ok` trong run_models).
  - Join với dataset. Mỗi câu có: `correct_{tier}`, `cost_{tier}`, `latency_{tier}`, `tokens_{tier}`.
  - Chỉ khi đủ response hợp lệ cho phạm vi ba tầng: `label` = tầng rẻ nhất đúng (0/1/2), `3` nếu không tầng nào đúng. Response lỗi/thiếu giữ unknown/chưa gán nhãn, không coi là sai.
  - Nhãn nhị phân phụ: `need_strong = label >= 2` (dùng cho router 2 tầng).
  - Ghi `data/processed/labels.jsonl`.
- [ ] Kiểm tra tính hợp lý: câu local đúng mà Pro sai có nhiều không? (Hiện tượng này gọi là *non-monotonic*: model yếu đúng, model mạnh sai.) Ghi tỉ lệ lại, đây là một quan sát thú vị cho báo cáo.

## Ngày 4 (T5 03/12): EDA

`notebooks/01_eda.ipynb`:
- [ ] Accuracy, chi phí và latency trung bình của từng tầng theo từng nguồn (bảng + bar chart).
- [ ] Phân bố nhãn 0/1/2/3 theo nguồn (stacked bar). Kỳ vọng: ViMathQA chủ yếu nhãn 0, MATH L5 chủ yếu nhãn 2–3.
- [ ] Quan hệ độ dài câu hỏi với nhãn; quan hệ MATH level với nhãn.
- [ ] Phân bố số output token theo tầng (Pro có thinking nên tốn hơn nhiều?).
- [ ] Xem tay 10 câu mỗi nhãn để hiểu cảm tính "câu khó" trông như thế nào. Ý tưởng feature cho R1.

## Ngày 5 (T6 04/12): Baseline + Oracle

- [ ] Tính trên **val** và **test**:
  - B0 luôn local, B1 luôn Flash, B2 luôn Pro
  - B3 ngẫu nhiên: gửi p% sang Pro với p = 0, 10, …, 100% (ra một đường thẳng trên đồ thị Pareto)
  - **B\* Oracle:** chọn tầng rẻ nhất đúng. Đây là giới hạn trên về chất lượng/chi phí.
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
