# LLM Router & Prompt Chaining cho Gia sư Toán tiếng Việt

Proxy độc lập phân luồng câu hỏi Toán tới model rẻ/nhanh (Qwen local, Groq GPT-OSS20B) hoặc model mạnh (Groq GPT-OSS120B + chuỗi prompt), nhằm giảm chi phí và độ trễ mà vẫn giữ chất lượng.

- Quy chuẩn mọi phiên: [docs/WORKFLOW.md](docs/WORKFLOW.md)
- Trung tâm kế hoạch: [templates/README.md](docs/templates/README.md) · [Tiến độ](docs/templates/progress.md) · [Nhiệm vụ](docs/templates/next-steps.md)
- Kế hoạch tám tuần: [weeks/](docs/templates/weeks/) · [Tổng thể](docs/templates/project.md)
- Báo cáo theo ngày: [docs/README.md](docs/README.md)
- Hồ sơ thực thi ngày29/11: [chỉ mục báo cáo](docs/2026-11-29/README.md)
- Kế hoạch dữ liệu: [data-pipeline.md](docs/templates/plans/data-pipeline.md)
- Notebook kiểm dữ liệu: [00_data_quality.ipynb](notebooks/00_data_quality.ipynb)
- Notebook snapshot nguồn: [00_source_snapshots.ipynb](notebooks/00_source_snapshots.ipynb)
- Bộ 8 subagent, ownership và cách giao việc: [AGENT_TEAM.md](docs/AGENT_TEAM.md)
- Ghi chú phương pháp (Chương 5): [methods.md](docs/templates/notes/methods.md) · Nghiên cứu liên quan: [related_work.md](docs/templates/notes/related_work.md)

## Trạng thái hiện hành (2026-12-13)

- **Dữ liệu chuẩn V2:** `2.995` câu / `2.932` nhóm (`MATH 900`, `ViGSM8K 1.000`, `ViMathQA 900`, `VNHSGE 195`; split `2.008 train / 493 val / 494 test`, `0` rò rỉ nhóm).
- **Thu thập nhãn `LABEL-01`:** đang tiếp tục theo chunk hữu hạn 8 ID trên canonical job `data/responses/resumable-labels-v1` (mốc bàn giao mới nhất xem [progress.md](docs/templates/progress.md) và [week02.md](docs/templates/weeks/week02.md)).
- **Khung mã nguồn Tuần 3–7 (đã kiểm thử offline):** Router R1–R7 (`src/routers/`), Prompt Chaining C0–C3 & C2-mix (`src/chains/`, `scripts/run_chains.py`), Math-Safe Semantic Cache (`src/cache.py`), FastAPI Proxy + SQLite (`proxy/`), Gradio Demo (`demo/app.py`), Benchmark Live (`eval/benchmark_live.py`), Phân tích lỗi (`eval/error_analysis.py`) và 5 Ablations (`eval/ablation.py`).
- **Phạm vi khoa học:** mọi chỉ số chất lượng router hiện tại là **chẩn đoán nội bộ trên `train`** (ví dụ `train419` EDA và `train438` 5-fold GroupKFold OOF); đánh giá `val`/`test` đóng băng, trọng số PhoBERT thực trên Kaggle và live benchmark vẫn ở trạng thái chờ đủ nhãn (`TODO`). Chi phí USD là ước tính mô phỏng (`modeled_non_billed`), chi phí hóa đơn thực tế và phần cứng là `unknown`.

## Kiến trúc hệ thống & Quy trình chạy

```text
Câu hỏi Toán tiếng Việt
  │
  ▼
FastAPI Proxy (proxy/app.py · proxy/pipeline.py)
  ├─ 1. Math-Safe Semantic Cache (src/cache.py · number guard)
  ├─ 2. Router R1–R7 (src/routers/: rules, TF-IDF, BGE-M3/E5, PhoBERT, LLM, Cascade, Cost-Aware)
  ├─ 3. 3 tầng mô hình:
  │     • Tier 0 (local): qwen2.5:3b (Ollama)
  │     • Tier 1 (flash): openai/gpt-oss-20b (Groq Free)
  │     • Tier 2 (pro):   openai/gpt-oss-120b (Groq Free) + Prompt Chaining C0–C3 (src/chains/)
  └─ 4. SQLite request/feedback store (proxy/store.py) ──► Gradio Demo 3 tab (demo/app.py)
```

### Lệnh nhanh cho Proxy, Demo & Kiểm thử offline

```bash
# 1. Kiểm thử unit & regression offline (0 gọi API thật, 0 dữ liệu val/test)
.venv/bin/python -m pytest -q tests/test_error_analysis.py tests/test_ablation.py \
  tests/test_run_chains.py tests/test_phobert_router.py tests/test_llm_router.py \
  tests/test_demo_app.py tests/test_benchmark_live.py tests/test_proxy_pipeline.py \
  tests/test_proxy_app.py tests/test_chains.py tests/test_cache.py \
  tests/test_cascade_router.py tests/test_threshold_router.py

# 2. Kiểm tra vệ sinh repo & quét lộ secret (read-only, không đọc .env)
.venv/bin/python -m scripts.check_repo_readiness --json

# 3. Khởi chạy FastAPI Proxy (local loopback)
.venv/bin/uvicorn proxy.app:app --host 127.0.0.1 --port 8000

# 4. Khởi chạy giao diện Gradio Demo (kết nối proxy hoặc chế độ stub offline)
.venv/bin/python -m demo.app

# 5. Khung đánh giá live (dry-run mặc định; tập test yêu cầu cờ --confirm-live-test)
.venv/bin/python -m eval.benchmark_live --help
```

**Checkpoint lịch sử 2026-12-03:** đãthu6response thật trênQwenlocal/loopback/6requests/retry0 vàselfreview6 (3correct3incorrect); rawjoin4gradeable/30,labels0assigned/30unknown. KhôngAPItrảphí. Full652testsPASS,Notebook18 clean7cells/10bảng/1hình,visualQA PASS. [Notebook](notebooks/18_local_offline_microbatch.ipynb) · [Plan](docs/templates/plans/local-offline-pilot.md) · [Report](docs/2026-12-03/reports/110517-348223-local-offline-microbatch.md).

**Pilot V2 ngày 2026-12-05:** cùng30trainIDs đãđủvalid3tiers;Flash28/30đúng,Pro28/30đúng sauassistantselfreview. Defaultcaps3072/6144/1RPM,khôngfull2995hoặcheldoutbenchmark. [Notebook25](notebooks/25_groq_v2_qualification.ipynb) · [Report](docs/2026-12-05/reports/110654-731957-groq-v2-qualification27.md).

**Model hiện hành05/12/2026:** GroqFree đã xác minh Billing; default20B/120B, OpenRouterfree dự phòngopt-in; GPTkeyriêngđúngnhưngvendorchặnscript. [Plan/caps](docs/templates/plans/free-model-integration.md) · [Notebook22](notebooks/22_free_provider_readiness.ipynb).

## Cài đặt

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
test -f .env || cp .env.example .env  # điền key trong .env, giữ nguyên file đã có

curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:3b

pytest -q                          # test bộ trích đáp án
python -m scripts.check_setup --tiers local --max-requests 1 --deadline-seconds 75 \
  --max-total-output-tokens 256 --max-cost-usd 0 --max-output-tokens 256 \
  --request-timeout-seconds 60       # probe local hữu hạn; không tự chạy Gemini alias cũ
```

## Snapshot nguồn trước khi chuẩn hóa

Tải file nguồn tại commit SHA trong `configs/data.yaml`, lưu raw bytes và manifest ở `data/raw/<source>/<revision>/`. Không rebuild dataset hoặc gọi model:

```bash
python -m scripts.fetch_data --json
python -m scripts.fetch_data --verify-only --json  # offline, không ghi file
```

Snapshot đã có được kiểm hash trước khi dùng lại; file hỏng/sai scope bị từ chối ghi đè. Mở `notebooks/00_source_snapshots.ipynb`, chọn kernel `.venv/bin/python` rồi Run All để xem số dòng, revision, hash, license và vài mẫu `not_reviewed` offline. MATH trong snapshot là bản tiếng Anh gốc, chưa dịch; số dòng raw không phải số câu đạt QA. [Nguồn và giới hạn license](docs/templates/notes/source-provenance.md).

## Tái tạo dữ liệu (tuần 1)

Build đọc snapshot đã pin và bảng `configs/data_corrections.jsonl`, xử lý trùng/gold xung đột trước khi chọn mẫu/chia theo nhóm. Mỗi lần xuất một version riêng; `data/processed/dataset.jsonl` vẫn là bản legacy. Staging giữ đủ bốn nguồn; bản dịch MATH chỉ vào pool khi có review khớp hash. Phiên bản/số lượng hiện tại xem [tiến độ chung](docs/templates/progress.md). `eligible` chỉ là qua kiểm cấu trúc, chưa chứng nhận toán học toàn bộ.

```bash
python -m scripts.build_dataset --version my-new-version  # -> data/processed/versions/my-new-version/
python -m scripts.translate_math --dry-run     # chọn 900 câu pinned offline; giá chưa xác minh: unknown
```

Mở `notebooks/01_snapshot_preparation.ipynb` để xem accounting, correction trước/sau, nhóm trùng, split và kiểm hash version bằng logic dùng chung. Correction sai revision/hash/before sẽ dừng; export từ chối ghi đè. Các nhóm xung đột chưa giải quyết vào quarantine. [Kế hoạch/phạm vi](docs/templates/history/snapshot-normalization.md).

Mở `notebooks/02_gold_math_preparation.ipynb` để xem review 15 nhóm gold, version sau correction, batch MATH đại diện và trạng thái thử API. Bản dịch mặc định `not_reviewed`; build chỉ nhận khi có quyết định accept khớp source/translation/batch hash. Model tiện ích translator đã cập nhật riêng sang `gemini-3.8-flash` theo tài liệu Google/catalog ngày 30/11; ba tầng routing giữ nguyên, giá thực vẫn unknown.

```bash
python -m scripts.translate_math --limit 20 --prepare-only --output-dir data/interim/math-translations/my-smoke
# Gọi API, có thể phát sinh chi phí; resume phải dùng lại đúng batch/source/prompt/model:
python -m scripts.translate_math --limit 20 --workers 1 --request-timeout 60 --output-dir data/interim/math-translations/my-smoke
# Sau khi ghi reviews.jsonl với verdict accept/reject và bằng chứng:
python -m scripts.build_dataset --version my-reviewed-version \
  --translation-batch data/interim/math-translations/my-smoke/batch.json \
  --translation-responses data/interim/math-translations/my-smoke/responses.jsonl \
  --translation-reviews data/interim/math-translations/my-smoke/reviews.jsonl
python -m scripts.run_models --tier flash --data data/processed/versions/my-reviewed-version/dataset.jsonl --split train --limit 30 --dry-run
```

Runner vẫn có default input legacy trong config: phải truyền `--data` version đã chọn. Log tự tách theo dataset version/hash, từ chối resume log thiếu/sai provenance; cả ba tầng chọn cùng pilot cố định. Response lỗi có `correct=null`, không phải model trả lời sai. Không coi batch chuẩn bị hoặc test pass là bản dịch đạt QA.

Mở [09_math_source_gold_full_pass.ipynb](notebooks/09_math_source_gold_full_pass.ipynb) để xem DATA-05 rà đủ816 gold còn lại, cộng84 trước là900 ID input đã rà. Đợt mới812 giữ gold,3sửa,1quarantine;11findings/11ID gồm7ghi chú. Version `145009-472695-math-gold-full-pass` có2.995 câu/MATH899 đã tự rà hết,0MATHpending;quota900 thiếu1 sau quarantine,hai case1026/627 chưa rõ vẫn ngoài tập chọn. Ba gold sửa,0IDchungđổisplit/question/explanation/gold_raw. Notebook09 cleanRunAll0lỗi/visualQA PASS. [Báo cáo](docs/2026-11-30/reports/145009-472695-math-gold-full-pass.md) · [Tiến độ và follow-up](docs/templates/README.md). Self-review chưa thay review độc lập;chỉlocal,chưa commit/push mới. [Notebook08](notebooks/08_math_source_gold_batch03.ipynb) giữ mốc lịch sử84/900.

## Release DATA hiện hành — V2 local

[Notebook12](notebooks/12_data_registry_v2_release.ipynb) xác minh version **150506-226498-data-registry-v2**:2.995câu(MATH900/VG1000/VM900/VNH195),split2008/493/494;group leakage0. Registry1.439 quyết định;nativeverify PASS,cleanRunAll5cells/0errors,379testsPASS,visualQA PASS. SoV1:101IDvào/102ra,497commonsplitchanges. [Bàn giao](docs/2026-12-02/reports/151441-900989-data-registry-v2-handoff.md) · [Task hiện hành](docs/templates/next-steps.md). V1 giữ nguyên;humanreview đã được người dùng xác nhận.8targetedMATH giữ riêng;local smoke1/3 đãPASS,Gemini/pilot chờmodel + USDcap. Những notebook/version trước là mốc lịch sử.

## Kiểm chất lượng dữ liệu bằng notebook

```bash
source .venv/bin/activate
python -m pip install -r requirements-notebook.txt
```

Mở `notebooks/00_data_quality.ipynb` trong trình đọc notebook, chọn kernel `.venv/bin/python`, rồi **Restart Kernel → Run All**. Notebook lưu sẵn output và biểu đồ của lần audit hiện tại. Các cell có tham số cho phép đổi nguồn/loại lỗi/nhóm trùng để xem ID và đề gốc.

Notebook và CLI dùng chung logic audit, không sửa dataset. Chạy lại không cần gọi API model:

```bash
python -m scripts.audit_dataset
```

CLI trả `0` nếu không có ERROR chặn, `2` khi dữ liệu **BLOCKED** nhưng vẫn xuất báo cáo, `1` khi lệnh không chạy xong. Mã `2` không phải lỗi thực thi. Mặc định report ở `docs/YYYY-MM-DD/reports/HHMMSS-ffffff-data-audit.md`, artifact JSON/JSONL/PNG ở `data/processed/audits/YYYY-MM-DD/<run-id>/`; số findings không phải số câu sai toán học. Chi tiết bàn giao: [báo cáo notebook/audit](docs/2026-11-29/reports/03-notebook-handoff.md).

## EDA cấu trúc offline

Mở [01_eda.ipynb](notebooks/01_eda.ipynb), dùng kernel `.venv` và Run All. Notebook và CLI dùng chung [src/eda.py](src/eda.py), kiểm dataset/manifest hash, giữ ID/gold chuỗi và không sửa release. Độ dài/mẫu chỉ lấy train; ký tự và whitespace units không phải model tokens. Review metadata không chứng nhận human coverage. Accuracy/cost/latency và phân bố routing labels vẫn unknown khi chưa có responses.

```bash
.venv/bin/python -m scripts.eda_dataset \
  --data data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl
# Tùy chọn export vào thư mục mới, không ghi đè:
# thêm --output-dir data/processed/audits/my-new-eda --figures
```

## Baseline offline và readiness

[Notebook16](notebooks/16_baseline_offline_readiness.ipynb) dùng chung [src/baselines.py](src/baselines.py) với CLI. Fixture được đánh dấu synthetic; số liệu không phải benchmark model. Saved responses phải qua shared label join/hash/model/config/regrade. Thiếu một response trong scope sẽ block so sánh, không loại câu thiếu để tính accuracy. Cost chưa biết giữ null; tier-order và min-USD Oracle tách riêng, cả ba sai vẫn tính fallback local.

Lệnh sau chỉ đọc readiness của 30 train IDs đã pin, không gọi model hoặc ghi labels; exit2 là INCOMPLETE khi thiếu response:

```bash
.venv/bin/python -m scripts.run_baselines \
  --data data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl \
  --contract data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/response-contract.candidate.json \
  --responses-dir data/responses/gemini3-candidate-20261202 \
  --split train --allow-train-pilot \
  --scope-selection data/processed/audits/2026-12-02/154927-811294-related-work-review/pilot-selection.json \
  --check-only
```

CLI chỉ ghi summary khi chỉ định `--summary-output` mới và từ chối overwrite. B3 sử dụng seed+ID cố định, tách realization khỏi analytic expectation; latency replay chưa bao gồm router/oracle overhead.

## Audit bộ chấm offline

[Notebook17](notebooks/17_grader_offline_audit.ipynb) dùng chung [src/grader_audit.py](src/grader_audit.py) và fixture ID/hash tại [grader_cases.jsonl](tests/fixtures/grader_cases.jsonl). Các ca là synthetic, không phải model accuracy hoặc audit toàn bộ gold. Dùng kernel `.venv`, Run All để xem trước–sau và giới hạn.

`grade` hiện trả `(pred, True/False)` cho verdict đã kiểm và **`(None, None)` khi ungraded**; dùng `grade_detailed` để xem candidate/status/method/version. Output numeric được so exact rational và canonicalize thành chuỗi số/phân số; không lấy tiền tố, không tolerance ngầm hoặc đoán locale/unit. Symbolic equivalence chưa kiểm chứng giữ unknown. Parser nguồn `parse_number` giữ nguyên để không tự diễn giải lại gold release.

```bash
.venv/bin/python -m scripts.audit_grader --cases tests/fixtures/grader_cases.jsonl
```

CLI mặc định chỉ đọc; `--output-dir` phải là thư mục mới. Log cũ khác canonical pred/verdict mới cần regrade/review có trace trước labels; không overwrite raw logs hoặc tự gọi lại model để sửa parser. Runner báo denominator `graded` riêng và ghi grader version. [Checklist kiểm tay pilot](docs/templates/checklists/grader-pilot-checklist.md) đã được thực hiện trên pilot V2, effective90 valid response records; không chứng nhận human/independent review hoặc toàn dataset.

## Evidence thật từ local microbatch

[Notebook18](notebooks/18_local_offline_microbatch.ipynb) đọc6response thật ở namespace riêng, kiểm ID/hash/model/config, đối chiếu ledger derivations và manualreview. Run All **không inference**, chặn network trong execution QA. Đây là6prefixtrainIDs của30ID đãpin; gatefullthree-tierpilot vẫn chưađạt.

Rawgrader2correct/2incorrect/2unknown; assistantself-review3correct/3incorrect trên6case. Không suy chấtlượng toànmodel từmicrobatch hoặc coi review làhuman/independent. Rawlogs/gold/receipt khôngsửa; haiunknown chưaoverlay vàosharedjoin nênlocalgradeable4/30, assigned0/unknown30.

Run thật dùng6localrequests/retry0/52,321s,814input/470outputtokens. APIfee0USD; chi phíđiện/phầncứng chưađo. Modeldigest trước/sau khớp; seed42 chọnmẫu, khônghứa deterministicinference. [Findings vàreview](docs/2026-12-03/reports/110517-348223-local-offline-microbatch.md).

Runner từnay ghi `initial_pending_ids` riêng và cập nhật `pending_ids` sau requestkhônglỗi; ungraded hoànthànhgeneration vẫnchờreview. Receipt microbatchgốc cófieldpending6banđầu; derivedreconciliation xácnhậnpendingmicrobatch0, còn24localtrongpilot30. Khôngrerunmodel đểsửareceipt.

## Key và model tham chiếu

Key thật nằm trong `.env` (Git ignore); `.env.example` chỉ có placeholder. Client hiện nạp `GROQ_API_KEY` cho cloud mặc định, `OPENROUTER_API_KEY` cho profilefree; Gemini dùng `GEMINI_API_KEY`/`GOOGLE_API_KEY` khi opt-in. Không nạp key thật từ template.

Có thể cấu hình model `reference` qua provider tương thích Responses API bằng `OPENAI_COMPATIBLE_API_KEY`, `OPENAI_COMPATIBLE_BASE_URL` và `OPENAI_COMPATIBLE_MODEL`. Adapter dùng token của đúng provider, không đọc thông tin đăng nhập nội bộ Codex/ChatGPT. Ba tầng routing hiện tại vẫn là local/Flash/Pro.

Giá provider tham chiếu chưa được xác minh nên `cost_usd` là `null`/`unknown`, không phải0. Catalog truy cập được không đồng nghĩa đã kiểm inference/quota/chất lượng. Bounded runner hiện yêu cầu native input-token counting cho paid inference; adapter reference chưa hỗ trợ nên không dùng `check_setup --tiers reference` để gọi unbounded. Reference không tham gia smoke/pilot ba tầng hiện tại.

## Cấu trúc

```
configs/           models.yaml (tầng, giá, rate limit) · data.yaml (nguồn, số mẫu, split)
src/
  config.py        đọc config + .env
  llm_client.py    client thống nhất Ollama/Groq/Gemini/OpenRouter: retry, rate limit, token, latency, cost
  answer_extract.py trích & chấm đáp án (A-D / số / LaTeX)
  prompts.py       prompt giải bài & dịch
  io_utils.py      JSONL có resume
  cache.py         Math-Safe Semantic Cache (number guard chặn false hit đổi số)
  routers/         R1–R7 (base, rules, tfidf, embedding, phobert, llm_router, cascade, threshold)
  chains/          Prompt Chaining C0–C3 & C2-mix + 4 template tiếng Việt (analyze/solve/verify/tutor)
  data_sources.py  snapshot raw pinned, verify offline, reader/inventory pandas
  data_adapters.py staging bốn nguồn, ID/gold string, raw locator/content hash
  data_quality.py  correction có hash, quarantine/dedup/grouped split, version verifier
proxy/             FastAPI proxy (app.py, pipeline.py, store.py — SQLite request/feedback logging)
demo/              Gradio UI 3 tab (app.py — Hỏi đáp, So sánh 3 tầng, Thống kê & chi phí)
eval/              simulate.py, plots.py, benchmark_live.py, error_analysis.py, ablation.py
scripts/
  check_setup.py   kiểm tra môi trường
  check_repo_readiness.py kiểm tra vệ sinh repo, secret scan & placeholder báo cáo (read-only)
  build_dataset.py snapshot -> staging/QA -> version ba nguồn tiếng Việt + grouped split
  fetch_data.py    tải/verify nguồn theo revision, không build dataset hoặc gọi model
  translate_math.py chọn mẫu pinned offline; dịch bằng tier translator của profile khi chạy thật
  run_models.py    chạy một tầng trên dataset, ghi log, thống kê
  run_chains.py    resumable runner chạy chuỗi C0–C3 cho câu khó (nhãn 2–3)
  collect_labels_extended.py thu thập nhãn resumable theo chunk hữu hạn
report/            draft.md (bản nháp báo cáo 8 chương), slides_outline.md (16 slide + Q&A)
notebooks/         00_data_quality.ipynb; 00_source_snapshots.ipynb; 01_eda.ipynb; ...
tests/             unit & regression tests (offline, 0 gọi API thật)
docs/              WORKFLOW, AGENT_TEAM; templates/{project,progress,next-steps,weeks,notes}; YYYY-MM-DD/reports
data/              (gitignore) dữ liệu sinh ra, responses, audits
```
