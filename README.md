# LLM Router & Prompt Chaining cho Gia sư Toán tiếng Việt

## Giới thiệu

Đây là prototype nghiên cứu cho gia sư Toán tiếng Việt: FastAPI proxy nhận yêu cầu,
router chọn một trong ba tier `local/flash/pro`, chuỗi prompt hỗ trợ giải bài khó,
cache giữ guard cho số/ký hiệu và Gradio cung cấp giao diện demo. Repo gồm mã nguồn,
test offline, notebook và báo cáo; dữ liệu sinh ra/model weights không được bảo đảm
có trong clone. Mục tiêu là nghiên cứu cân bằng chất lượng, chi phí và độ trễ, không
phải tuyên bố benchmark production đã được xác nhận.

### Kiểm liên kết tài liệu nội bộ (offline)

```bash
.venv/bin/python scripts/check_document_links.py --repo-root . \
  --document README.md --document report/draft.md --document report/slides_outline.md
```

JSON trả findings theo path/dòng/target/reason; exit 0 = PASS, 1 = FAIL, 2 = WARN
(cú pháp/phạm vi chưa hỗ trợ). Chỉ đọc Markdown trong allowlist; không truy cập URL
ngoài hoặc đọc secret. Kiểm file tương đối và anchor Unicode, kể cả heading trùng;
bỏ qua fenced code, inline code và ảnh. Reference link/HTML/markup phức tạp chưa
được kiểm đầy đủ, WARN không chứng nhận toàn bộ tài liệu. Xem quy tắc slug, phạm vi
và giới hạn tại [hướng dẫn checker](examples/document_links_README.md). Checker
không thay kiểm số liệu/ảnh, chạy thử README hoặc nghiệm thu báo cáo cuối.

Proxy độc lập phân luồng câu hỏi Toán tới model rẻ/nhanh (Qwen local, Groq GPT-OSS20B) hoặc model mạnh (Groq GPT-OSS120B + chuỗi prompt), nhằm giảm chi phí và độ trễ mà vẫn giữ chất lượng.

- Quy chuẩn mọi phiên: [docs/WORKFLOW.md](docs/WORKFLOW.md)
- Trung tâm kế hoạch: [templates/README.md](docs/templates/README.md) · [Tiến độ](docs/templates/progress.md) · [Nhiệm vụ](docs/templates/next-steps.md)
- Kế hoạch tám tuần: [Tổng thể](docs/templates/project.md) · [Checklist tuần 8](docs/templates/weeks/week08.md)
- Báo cáo theo ngày: [docs/README.md](docs/README.md)
- Hồ sơ thực thi ngày 29/11: [chỉ mục báo cáo](docs/2026-11-29/README.md)
- Kế hoạch dữ liệu: [data-pipeline.md](docs/templates/plans/data-pipeline.md)
- Notebook kiểm dữ liệu: [00_data_quality.ipynb](notebooks/00_data_quality.ipynb)
- Notebook snapshot nguồn: [00_source_snapshots.ipynb](notebooks/00_source_snapshots.ipynb)
- Bộ 8 subagent, ownership và cách giao việc: [AGENT_TEAM.md](docs/AGENT_TEAM.md)
- Ghi chú phương pháp (Chương 5): [methods.md](docs/templates/notes/methods.md) · Nghiên cứu liên quan: [related_work.md](docs/templates/notes/related_work.md)

## Trạng thái hiện hành (2026-12-18)

- **Dữ liệu chuẩn V2:** `2.995` câu / `2.932` nhóm (`MATH 900`, `ViGSM8K 1.000`, `ViMathQA 900`, `VNHSGE 195`; split `2.008 train / 493 val / 494 test`, `0` rò rỉ nhóm).
- **Thu thập nhãn `LABEL-01`:** đang tiếp tục theo hướng cascade trên `data/responses/resumable-labels-cascade-v1` (kế thừa từ `data/responses/resumable-labels-v1`, mốc bàn giao mới nhất xem [progress.md](docs/templates/progress.md) và [week02.md](docs/templates/weeks/week02.md)).
- **Khung mã nguồn Tuần 3–7 (đã kiểm thử offline):** Router R1–R7 (`src/routers/`), Prompt Chaining C0–C3 & C2-mix (`src/chains/`, `scripts/run_chains.py`), Math-Safe Semantic Cache (`src/cache.py`), FastAPI Proxy + SQLite (`proxy/`), Gradio Demo (`demo/app.py`), Benchmark Live (`eval/benchmark_live.py`), Phân tích lỗi (`eval/error_analysis.py`) và 5 Ablations (`eval/ablation.py`).
- **Phạm vi khoa học:** mọi chỉ số chất lượng router hiện tại là **chẩn đoán nội bộ trên `train`** (ví dụ `train419` EDA và `train438` 5-fold GroupKFold OOF); đánh giá `val`/`test` đóng băng (987 ID), trọng số PhoBERT thực trên Kaggle và live benchmark vẫn đang chờ đủ nhãn heldout. Chi phí USD là ước tính mô phỏng (`modeled_non_billed`), chi phí hóa đơn thực tế và phần cứng là `unknown`.

## Kiến trúc hệ thống & Quy trình chạy

**Bốn tầng chức năng và router:** (1) giao diện Gradio, (2) API FastAPI và
điều phối cache/router, (3) thực thi mô hình và prompt chaining, (4) lưu trữ
request/feedback SQLite và phân tích đánh giá. Đây **không phải bốn tầng mô hình**:
profile `configs/models.yaml` chỉ có ba tầng suy luận routing `local/flash/pro`.
Các tier tiện ích `reference` và `translator` không phải tầng routing thứ tư.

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
  └─ 4. SQLite request/feedback store (proxy/store.py)
Gradio Demo 3 tab (demo/app.py) ──HTTP──► FastAPI Proxy
```

Sơ đồ mô tả các thành phần khả dụng, không chứng minh router đã được huấn luyện
hoặc nạp vào server. `ProxyPipeline()` mặc định dùng `ConstantRouter(2)` (Pro),
chuỗi `C2-mix` và cache có number guard. Muốn dùng router học máy phải tạo
`ProxyPipeline(router=...)` hoặc `router_model_path=...` với artifact đã kiểm,
rồi truyền vào `proxy.app.create_app(pipeline=...)`; hiện không có cờ CLI tự chọn
R1–R7. App mặc định khởi tạo lười và lưu SQLite **trong bộ nhớ**; khởi động lại
sẽ mất lịch sử. Lưu bền cần inject `RequestStore` có đường dẫn riêng.

Luồng xử lý tách biệt: `demo/app.py` gọi HTTP, `proxy/app.py` khởi tạo app và
`proxy/pipeline.py` điều phối cache/router/tier; `src/llm_client.py` là lớp client
mô hình, `src/prompts.py` giữ prompt, còn `proxy/store.py` ghi request/feedback.
Thay biến môi trường proxy chỉ chọn cấu hình router lúc tạo app, không đổi cấu hình
provider/key hay định nghĩa ba tier. App import/health không phải kiểm tra model.

### Lệnh nhanh cho Proxy, Demo & Kiểm thử offline

```bash
# 1. Kiểm thử unit & regression offline (0 gọi API thật, 0 dữ liệu val/test)
.venv/bin/python -m pytest -q tests/test_error_analysis.py tests/test_ablation.py \
  tests/test_run_chains.py tests/test_phobert_router.py tests/test_llm_router.py \
  tests/test_demo_app.py tests/test_benchmark_live.py tests/test_proxy_pipeline.py \
  tests/test_proxy_app.py tests/test_chains.py tests/test_cache.py \
  tests/test_cascade_router.py tests/test_threshold_router.py tests/test_repo_readiness.py

# 2. Kiểm tra vệ sinh repo & quét lộ secret (read-only, không đọc .env)
.venv/bin/python -m scripts.check_repo_readiness --json

# 3. Khởi chạy FastAPI Proxy (local loopback)
.venv/bin/uvicorn proxy.app:app --host 127.0.0.1 --port 8000

# 4. Khởi chạy Gradio Demo sau khi cài Gradio (kết nối proxy, không tự bật stub)
.venv/bin/python -m demo.app

# 5. Khung đánh giá & tái tạo offline (dry-run / check, không gọi API thật)
.venv/bin/python -m eval.benchmark_live --help
.venv/bin/python -m scripts.run_chains --help
.venv/bin/python -m scripts.export_eval_cascade --job-dir data/responses/resumable-labels-cascade-v1 --dry-run
.venv/bin/python -m scripts.run_heldout_eval --help
```

`--help` chỉ xem giao diện lệnh, không tái tạo kết quả. Export cascade dry-run
cần job thật tại đường dẫn nêu trên; clone mới chưa có sẽ không chạy được.
Proxy/demo ở bước 3–4 không phải kiểm thử offline: gửi câu hỏi có thể gọi model
và phát sinh chi phí. Xem các mục chạy riêng bên dưới trước khi sử dụng.

**Checkpoint lịch sử 2026-12-03:** đã thu 6 response thật trên Qwen local/loopback/6 requests/retry 0 và self review 6 (3 correct, 3 incorrect); raw join 4 gradeable/30, labels 0 assigned/30 unknown. Không API trả phí. Full 652 tests PASS, Notebook 18 clean 7 cells/10 bảng/1 hình, visual QA PASS. [Notebook](notebooks/18_local_offline_microbatch.ipynb) · [Plan](docs/templates/plans/local-offline-pilot.md) · [Report](docs/2026-12-03/reports/110517-348223-local-offline-microbatch.md).

**Pilot V2 ngày 2026-12-05:** cùng 30 train IDs đã đủ valid 3 tiers; Flash 28/30 đúng, Pro 28/30 đúng sau assistant self review. Default caps 3072/6144/1 RPM, không full 2995 hoặc heldout benchmark. [Notebook25](notebooks/25_groq_v2_qualification.ipynb) · [Report](docs/2026-12-05/reports/110654-731957-groq-v2-qualification27.md).

**Model hiện hành 05/12/2026:** Groq Free đã xác minh Billing; default 20B/120B, OpenRouter free dự phòng opt-in; GPT key riêng đúng nhưng vendor chặn script. [Plan/caps](docs/templates/plans/free-model-integration.md) · [Notebook22](notebooks/22_free_provider_readiness.ipynb).

## Cài đặt

Chạy từ thư mục gốc repo, dùng Python 3.11 (cùng phiên bản nền của Dockerfile).
Các bước cài gói/tải trọng số cần mạng; không phải lời gọi inference. Không cần
key để chạy unit test hoặc đọc `--help`. `requirements.txt` chưa bao gồm Gradio,
PyTorch, Transformers hay sentence-transformers; chỉ cài thêm khi dùng tính năng
tương ứng. Notebook dùng thêm `requirements-notebook.txt`.

```bash
python3 -m venv .venv && source .venv/bin/activate
.venv/bin/python -m pip install -r requirements.txt
test -f .env || cp .env.example .env  # điền key trong .env, giữ nguyên file đã có
```

**Tuỳ chọn local, cần Ollama được cài từ nguồn chính thức:** lệnh tải model và
probe sau cần dịch vụ Ollama đang chạy. Probe có gọi inference local; không chạy
trong kiểm tra tài liệu/offline. Cloud cần key của đúng provider trong `.env`
hoặc môi trường; không đưa key vào README, command line hoặc Git.

```bash
ollama pull qwen2.5:3b

# Tạo thư mục riêng mỗi lần chạy; journal bên trong phải chưa tồn tại.
SETUP_RUN_DIR="$(mktemp -d)"
.venv/bin/python -m scripts.check_setup --tiers local --max-requests 1 --deadline-seconds 75 \
  --max-total-output-tokens 256 --max-cost-usd 0 --max-output-tokens 256 \
  --request-timeout-seconds 60 \
  --auxiliary-journal "$SETUP_RUN_DIR/auxiliary.jsonl" --max-auxiliary-requests 1
```

Metadata Ollama (`/api/tags`) bắt buộc có journal mới, mở độc quyền, không dùng
lại journal cũ. `--max-auxiliary-requests 1` cấp tối đa một HTTP metadata request,
**nằm trong** tổng `--max-requests 1`, không phải thêm một request ngoài ngân sách.
Giữ nguyên giới hạn bảo thủ này thì metadata có thể dùng hết tổng lượt; lệnh
không bảo đảm còn lượt để sinh đáp án. Đây không phải bằng chứng inference thành
công; muốn smoke cả metadata và generation cần hợp đồng ngân sách riêng đã duyệt.

## Tái tạo kết quả: thứ tự và điều kiện đầu vào

1. **Cài môi trường** theo mục trên. Chạy nhóm pytest và readiness trong mục
   “Lệnh nhanh” để kiểm mã offline; test pass không phải chất lượng model.
2. **Chuẩn bị dữ liệu nguồn** bằng `scripts.fetch_data` ở mục snapshot bên dưới
   (tải mạng), sau đó `--verify-only` để đối chiếu hash offline. Build version mới
   bằng `scripts.build_dataset`; cần correction đã xác minh và batch dịch có review
   khớp hash nếu đưa MATH tiếng Việt vào tập. Không sửa gold hoặc chia lại release
   đã chốt chỉ để chạy demo.
3. **Audit và EDA** bằng các lệnh ở mục kiểm chất lượng/EDA bên dưới. Các đường
   dẫn `data/processed/versions/...` là artifact local không được cung cấp bởi
   clone Git; phải có đúng version và manifest trước khi chạy. Dùng version mới
   thì thay đường dẫn nhất quán, không coi nó là tái tạo byte-for-byte release cũ.
4. **Response và nhãn thật** phải được thu trong job có hợp đồng riêng, đúng
   dataset hash/model/config. Không có lệnh tự động thu nhãn trong quickstart này.
   Thiếu response, nhãn hoặc key thì dừng ở readiness, không điền số giả.
5. **Replay baseline** bằng `scripts.run_baselines --check-only` ở mục baseline;
   cần đủ dataset, response-contract, pilot-selection và responses đúng provenance.
   Với cascade đã có job, dùng export `--dry-run` ở mục lệnh nhanh trước khi xuất.
6. **Heldout**: xem CLI dưới đây. Chế độ `check` bắt buộc có `--labels` trỏ tới
   export đã xác minh và `--dataset` đúng release. Chưa có đầu vào thì chỉ xem
   help; không chạy `val`/`test`, không mở khóa test-once để kiểm README.

```bash
.venv/bin/python -m scripts.run_baselines --help
.venv/bin/python -m scripts.export_eval_cascade --help
.venv/bin/python -m scripts.run_heldout_eval --help
```

**Kết quả chính và giới hạn:** các mốc được báo cáo là kết quả lịch sử, không phải
kết quả chạy lại từ hướng dẫn này. DATA V2 ghi nhận 2.995 câu/2.932 nhóm và split
2.008/493/494; chi tiết/provenance ở [báo cáo release](docs/2026-12-02/reports/151441-900989-data-registry-v2-handoff.md).
Local microbatch có 6 response, raw grader 2 đúng/2 sai/2 chưa rõ, không đại diện
chất lượng toàn model ([báo cáo](docs/2026-12-03/reports/110517-348223-local-offline-microbatch.md)).
Pilot V2 dùng 30 train IDs: Flash 28/30 và Pro 28/30 trong phạm vi pilot
([báo cáo](docs/2026-12-05/reports/110654-731957-groq-v2-qualification27.md)).
Không suy số đo production từ unit test, fixture, dry-run hay mô phỏng; accuracy,
cost và latency heldout/triển khai trong lần kiểm tài liệu này vẫn **unknown**.

## Chạy proxy

Sau khi cài dependencies, mở terminal tại gốc repo:

Mặc định proxy dùng policy `ConstantRouter(2)` (Pro). Để bật router PhoBERT đã
được chuẩn bị, đặt các biến trong môi trường của tiến trình proxy (không đưa key
vào command line): `PROXY_ROUTER_DIR` là thư mục artifact router; nếu chỉ đặt thư
mục thì backend mặc định `pytorch_int8`. `PROXY_ROUTER_BACKEND` nhận `pytorch`,
`pytorch_int8` hoặc `onnx`; khi đặt biến này bắt buộc phải có `PROXY_ROUTER_DIR`.
`PROXY_THRESHOLD` là số hữu hạn trong `[0,1]`, mặc định `0.5`. Các biến này không
tải/huấn luyện router và đường dẫn phải trỏ tới artifact tương thích đã có sẵn.
Ví dụ dưới đây dùng shell export; thay đường dẫn bằng thư mục artifact đã kiểm.

```bash
export PROXY_ROUTER_DIR=/path/to/verified/router
export PROXY_ROUTER_BACKEND=pytorch_int8
export PROXY_THRESHOLD=0.5
```

Nếu muốn policy mặc định, bỏ cả ba biến. Sai backend/threshold hoặc thiếu router
dir sẽ làm app khởi tạo lỗi thay vì âm thầm fallback.

```bash
.venv/bin/python -m uvicorn proxy.app:create_app --factory --host 127.0.0.1 --port 8000
```

Ở terminal khác, kiểm server mà không gửi câu hỏi tới model:

```bash
curl --fail http://127.0.0.1:8000/health
curl --fail http://127.0.0.1:8000/stats
```

Gọi hỏi đáp bằng `curl` (tầng local, cần Ollama đang chạy `qwen2.5:3b`):

```bash
curl --fail http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"local","messages":[{"role":"user","content":"Tính 12 x 8."}]}'
```

Bằng SDK `openai` (chỉ đổi `base_url`; `api_key` là chuỗi giữ chỗ, proxy không xác thực):

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="local-unused", timeout=180)
r = client.chat.completions.create(
    model="local", messages=[{"role": "user", "content": "Tính 17 + 25."}]
)
print(r.choices[0].message.content)
print(r.model_extra["x_router"])
```

`/health` chỉ chứng minh HTTP app sống, không kiểm key, router, quota hay model.
API hỏi đáp là `POST /v1/chat/completions`; schema xem tại `/docs` của server.
`model` nhận `auto/local/flash/pro`, `mode` nhận `full/hint`. Gửi yêu cầu thật cần
dịch vụ local hoặc key cloud; `auto` mặc định chọn Pro như lưu ý kiến trúc trên.
Server không có lớp xác thực triển khai trong hướng dẫn này: chỉ bind loopback,
không công khai cổng hoặc coi đây là production deployment an toàn.

## Chạy demo Gradio

Cần cài gói tuỳ chọn rồi chạy trong terminal riêng, giữ proxy đang hoạt động:

```bash
.venv/bin/python -m pip install gradio
.venv/bin/python -m demo.app
```

Mở URL local do Gradio in ra. Demo mặc định kết nối
`http://127.0.0.1:8000`; ba tab là hỏi đáp, so sánh Auto/Pro và thống kê.
Nút giải/so sánh có thể gọi model thật (so sánh gửi nhiều yêu cầu); không phải
chế độ stub. Stub chỉ dùng khi lập trình inject `ProxyDemoClient`/client riêng
vào `build_demo`, không có cờ CLI offline. Gói Gradio cài thêm chưa pin phiên bản
nên cần kiểm tương thích trước buổi trình bày; chưa chứng nhận clean-clone UI.

Timeout HTTP của demo đọc từ `DEMO_TIMEOUT_S` (giây), mặc định `120`; phải là số
hữu hạn dương. Đặt biến trước khi khởi chạy demo, ví dụ `export DEMO_TIMEOUT_S=240`
khi chuỗi Pro dự kiến lâu hơn, rồi khởi động lại process. Tăng timeout chỉ kéo dài
thời gian chờ UI, không thay timeout/rate limit của provider, không retry request
và không giới hạn chi phí.

## Docker (proxy, không kèm demo hoặc dữ liệu)

Dockerfile hiện có dùng Python 3.11, user không đặc quyền, cổng 8000 và healthcheck
`/health`; chỉ copy `proxy/`, `src/` và `configs/models.yaml`. Image không kèm
Gradio, model weights, snapshot, responses hoặc router học máy. `.dockerignore`
loại file môi trường khỏi build context; không thêm key vào image/build args.

```bash
docker build -t nlp-math-proxy:local .
docker run --rm -p 127.0.0.1:8000:8000 nlp-math-proxy:local
```

Container trên đủ để kiểm HTTP health, chưa cấu hình inference. Nếu đã chuẩn bị
`.env` local với key đúng provider, có thể dùng biến thể sau **thay vì** lệnh run
trước (không chạy đồng thời cùng cổng):

```bash
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 nlp-math-proxy:local
```

Không in/chia sẻ nội dung `.env`. Ollama mặc định ở `localhost:11434` bên trong
container, không phải máy host; muốn local inference cần cấu hình mạng/host phù
hợp và profile riêng đã kiểm. Request store mặc định ở memory, chưa có volume
lưu bền chỉ bằng lệnh run này. Docker build/run chưa được thực thi trong lần kiểm
tài liệu; sức khoẻ HTTP không chứng nhận inference hoạt động.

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

Mở `notebooks/02_gold_math_preparation.ipynb` để xem review 15 nhóm gold, version sau correction, batch MATH đại diện và trạng thái thử API. Bản dịch mặc định `not_reviewed`; build chỉ nhận khi có quyết định accept khớp source/translation/batch hash. Tier tiện ích `translator` trong profile mặc định `configs/models.yaml` dùng provider `groq`, model `openai/gpt-oss-20b` và `GROQ_API_KEY`; khi chọn profile khác, translator dùng cấu hình của profile đó. Ba tầng routing giữ nguyên, giá thực vẫn unknown.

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

Mở [09_math_source_gold_full_pass.ipynb](notebooks/09_math_source_gold_full_pass.ipynb) để xem DATA-05 rà đủ 816 gold còn lại, cộng 84 trước là 900 ID input đã rà. Đợt mới 812 giữ gold, 3 sửa, 1 quarantine; 11 findings/11 ID gồm 7 ghi chú. Version `145009-472695-math-gold-full-pass` có 2.995 câu/MATH 899 đã tự rà hết, 0 MATH pending; quota 900 thiếu 1 sau quarantine, hai case 1026/627 chưa rõ vẫn ngoài tập chọn. Ba gold sửa, 0 ID chung đổi split/question/explanation/gold_raw. Notebook 09 clean Run All 0 lỗi/visual QA PASS. [Báo cáo](docs/2026-11-30/reports/145009-472695-math-gold-full-pass.md) · [Tiến độ và follow-up](docs/templates/README.md). Self-review chưa thay review độc lập; chỉ local, chưa commit/push mới. [Notebook08](notebooks/08_math_source_gold_batch03.ipynb) giữ mốc lịch sử 84/900.

## Release DATA hiện hành — V2 local

[Notebook12](notebooks/12_data_registry_v2_release.ipynb) xác minh version **150506-226498-data-registry-v2**: 2.995 câu (MATH 900/VG 1000/VM 900/VNH 195), split 2008/493/494; group leakage 0. Registry 1.439 quyết định; native verify PASS, clean Run All 5 cells/0 errors, 379 tests PASS, visual QA PASS. So V1: 101 ID vào/102 ra, 497 common split changes. [Bàn giao](docs/2026-12-02/reports/151441-900989-data-registry-v2-handoff.md) · [Task hiện hành](docs/templates/next-steps.md). V1 giữ nguyên; human review đã được người dùng xác nhận. 8 targeted MATH giữ riêng; local smoke 1/3 đã PASS, Gemini/pilot chờ model + USD cap. Những notebook/version trước là mốc lịch sử.

## Kiểm chất lượng dữ liệu bằng notebook

```bash
source .venv/bin/activate
python -m pip install -r requirements-notebook.txt
```

Mở `notebooks/00_data_quality.ipynb` trong trình đọc notebook, chọn kernel `.venv/bin/python`, rồi **Restart Kernel → Run All**. Notebook lưu sẵn output và biểu đồ của lần audit hiện tại. Các cell có tham số cho phép đổi nguồn/loại lỗi/nhóm trùng để xem ID và đề gốc.

Notebook và CLI dùng chung logic audit, không sửa dataset. CLI cần `--data` trỏ đúng phiên bản vừa build (ví dụ `my-new-version` ở trên); bỏ cờ này sẽ dùng `data/processed/dataset.jsonl` legacy. Với notebook, cũng kiểm tra input trỏ đúng version cần audit. Chạy lại không cần gọi API model:

```bash
python -m scripts.audit_dataset --data data/processed/versions/my-new-version/dataset.jsonl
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

Thư mục `data/responses/gemini3-candidate-20261202` là artifact cục bộ, không có trong clone sạch. Muốn tái tạo baseline cần khôi phục bộ responses/manifest đã duyệt, đúng contract và scope, rồi dựng lại baseline; nếu chưa có, lệnh dưới chỉ kiểm readiness, không tái tạo được kết quả baseline.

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

CLI mặc định chỉ đọc; `--output-dir` phải là thư mục mới. Log cũ khác canonical pred/verdict mới cần regrade/review có trace trước labels; không overwrite raw logs hoặc tự gọi lại model để sửa parser. Runner báo denominator `graded` riêng và ghi grader version. [Checklist kiểm tay pilot](docs/templates/checklists/grader-pilot-checklist.md) đã được thực hiện trên pilot V2, effective 90 valid response records; không chứng nhận human/independent review hoặc toàn dataset.

## Evidence thật từ local microbatch

[Notebook18](notebooks/18_local_offline_microbatch.ipynb) đọc 6 response thật ở namespace riêng, kiểm ID/hash/model/config, đối chiếu ledger derivations và manual review. Run All **không inference**, chặn network trong execution QA. Đây là 6 prefix train IDs của 30 ID đã pin; gate full three-tier pilot vẫn chưa đạt.

Raw grader 2 correct/2 incorrect/2 unknown; assistant self-review 3 correct/3 incorrect trên 6 case. Không suy chất lượng toàn model từ microbatch hoặc coi review là human/independent. Raw logs/gold/receipt không sửa; hai unknown chưa overlay vào shared join nên local gradeable 4/30, assigned 0/unknown 30.

Run thật dùng 6 local requests/retry 0/52,321s, 814 input/470 output tokens. API fee 0 USD; chi phí điện/phần cứng chưa đo. Model digest trước/sau khớp; seed 42 chọn mẫu, không hứa deterministic inference. [Findings và review](docs/2026-12-03/reports/110517-348223-local-offline-microbatch.md).

Runner từ nay ghi `initial_pending_ids` riêng và cập nhật `pending_ids` sau request không lỗi; ungraded hoàn thành generation vẫn chờ review. Receipt microbatch gốc có field pending 6 ban đầu; derived reconciliation xác nhận pending microbatch 0, còn 24 local trong pilot 30. Không rerun model để sửa receipt.

## Key và model tham chiếu

Key thật nằm trong `.env` (Git ignore); `.env.example` chỉ có placeholder. Client hiện nạp `GROQ_API_KEY` cho cloud mặc định, `OPENROUTER_API_KEY` cho profilefree; Gemini dùng `GEMINI_API_KEY`/`GOOGLE_API_KEY` khi opt-in. Không nạp key thật từ template.

Có thể cấu hình model `reference` qua provider tương thích Responses API bằng `OPENAI_COMPATIBLE_API_KEY`, `OPENAI_COMPATIBLE_BASE_URL` và `OPENAI_COMPATIBLE_MODEL`. Adapter dùng token của đúng provider, không đọc thông tin đăng nhập nội bộ Codex/ChatGPT. Ba tầng routing hiện tại vẫn là local/Flash/Pro.

Giá provider tham chiếu chưa được xác minh nên `cost_usd` là `null`/`unknown`, không phải 0. Catalog truy cập được không đồng nghĩa đã kiểm inference/quota/chất lượng. Bounded runner hiện yêu cầu native input-token counting cho paid inference; adapter reference chưa hỗ trợ nên không dùng `check_setup --tiers reference` để gọi unbounded. Reference không tham gia smoke/pilot ba tầng hiện tại.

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
