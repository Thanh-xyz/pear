# LLM Router & Prompt Chaining cho Gia sư Toán tiếng Việt

Proxy độc lập phân luồng câu hỏi Toán tới model rẻ/nhanh (Qwen local, Gemini Flash) hoặc model mạnh (Gemini Pro + chuỗi prompt), nhằm giảm chi phí và độ trễ mà vẫn giữ chất lượng.

- Quy chuẩn mọi phiên: [docs/WORKFLOW.md](docs/WORKFLOW.md)
- Trung tâm kế hoạch: [templates/README.md](docs/templates/README.md) · [Tiến độ](docs/templates/progress.md) · [Nhiệm vụ](docs/templates/next-steps.md)
- Kế hoạch tám tuần: [weeks/](docs/templates/weeks/) · [Tổng thể](docs/templates/project.md)
- Báo cáo theo ngày: [docs/README.md](docs/README.md)
- Hồ sơ thực thi ngày29/11: [chỉ mục báo cáo](docs/2026-11-29/README.md)
- Kế hoạch dữ liệu: [data-pipeline.md](docs/templates/data-pipeline.md)
- Notebook kiểm dữ liệu: [00_data_quality.ipynb](notebooks/00_data_quality.ipynb)
- Notebook snapshot nguồn: [00_source_snapshots.ipynb](notebooks/00_source_snapshots.ipynb)
- Bộ 8 subagent, ownership và cách giao việc: [AGENT_TEAM.md](docs/AGENT_TEAM.md)

## Cài đặt

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
test -f .env || cp .env.example .env  # điền key trong .env, giữ nguyên file đã có

curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:3b

pytest -q                          # test bộ trích đáp án
python -m scripts.check_setup      # gọi thử 3 tầng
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

Mở [06_math_source_gold_review.ipynb](notebooks/06_math_source_gold_review.ipynb) để xem DATA-05:28/900 gold MATH đã self-review,còn872 chưa rà;28 gold khớp,3 NOTE/3 ID,0 sửa gold/content. Version hiện hành `134215-339462-math-gold-review` có2.996 câu;Notebook06 cleanRunAll/visualQA PASS. [Notebook05](notebooks/05_data_qa_review.ipynb) và[Notebook04](notebooks/04_math900_translation_review.ipynb) giữ snapshot QA120+8+2/dịch900 đợt trước. Reviewer độc lập/human chưa có;không suy toàn dataset sạch. Mỗi kết quả mới cập nhật templates ngay;ngày chỉ giữ report thực chạy.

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

## Key và model tham chiếu

Key thật nằm trong `.env` (Git ignore); `.env.example` chỉ có placeholder. Client nạp `GEMINI_API_KEY` hoặc `GOOGLE_API_KEY` từ môi trường, không nạp key thật trong template.

Có thể cấu hình model `reference` qua provider tương thích Responses API bằng `OPENAI_COMPATIBLE_API_KEY`, `OPENAI_COMPATIBLE_BASE_URL` và `OPENAI_COMPATIBLE_MODEL`. Adapter dùng token của đúng provider, không đọc thông tin đăng nhập nội bộ Codex/ChatGPT. Ba tầng routing hiện tại vẫn là local/Flash/Pro.

Giá provider tham chiếu chưa được xác minh nên `cost_usd` là `null`/`unknown`, không phải 0. Catalog truy cập được không đồng nghĩa đã kiểm inference, quota hay chất lượng. Khi chủ động muốn gọi thử (có thể phát sinh chi phí):

```bash
python -m scripts.check_setup --tiers reference
```

## Cấu trúc

```
configs/           models.yaml (tầng, giá, rate limit) · data.yaml (nguồn, số mẫu, split)
src/
  config.py        đọc config + .env
  llm_client.py    client thống nhất Ollama/Gemini: retry, rate limit, token, latency, cost
  answer_extract.py trích & chấm đáp án (A-D / số / LaTeX)
  prompts.py       prompt giải bài & dịch
  io_utils.py      JSONL có resume
  data_sources.py  snapshot raw pinned, verify offline, reader/inventory pandas
  data_adapters.py staging bốn nguồn, ID/gold string, raw locator/content hash
  data_quality.py  correction có hash, quarantine/dedup/grouped split, version verifier
scripts/
  check_setup.py   kiểm tra môi trường
  build_dataset.py snapshot -> staging/QA -> version ba nguồn tiếng Việt + grouped split
  fetch_data.py    tải/verify nguồn theo revision, không build dataset hoặc gọi model
  translate_math.py chọn mẫu pinned offline; dịch MATH bằng Gemini Flash khi chạy thật
  run_models.py    chạy một tầng trên dataset, ghi log, thống kê
notebooks/         00_data_quality.ipynb; 00_source_snapshots.ipynb; 01_snapshot_preparation.ipynb
tests/             unit test
docs/              WORKFLOW, AGENT_TEAM; templates/{project,progress,next-steps,weeks,notes}; YYYY-MM-DD/reports
data/              (gitignore) dữ liệu sinh ra
```
