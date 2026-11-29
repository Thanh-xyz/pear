# LLM Router & Prompt Chaining cho Gia sư Toán tiếng Việt

Proxy độc lập phân luồng câu hỏi Toán tới model rẻ/nhanh (Qwen local, Gemini Flash) hoặc model mạnh (Gemini Pro + chuỗi prompt), nhằm giảm chi phí và độ trễ mà vẫn giữ chất lượng.

- Kế hoạch tổng thể: [docs/PLAN.md](docs/PLAN.md)
- Kế hoạch từng tuần: [docs/weeks/](docs/weeks/)
- Tiến độ: [docs/PROGRESS.md](docs/PROGRESS.md)

## Cài đặt

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # điền GEMINI_API_KEY

curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:3b

pytest -q                          # test bộ trích đáp án
python -m scripts.check_setup      # gọi thử 3 tầng
```

## Tái tạo dữ liệu (tuần 1)

```bash
python -m scripts.translate_math --dry-run     # ước tính chi phí dịch MATH
python -m scripts.translate_math               # dịch ~900 câu MATH sang tiếng Việt
python -m scripts.build_dataset                # -> data/processed/dataset.jsonl
python -m scripts.run_models --tier flash --limit 30   # pilot
python -m scripts.run_models --tier flash --summary-only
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
scripts/
  check_setup.py   kiểm tra môi trường
  build_dataset.py gộp 4 nguồn -> định dạng chung + chia split
  translate_math.py dịch MATH bằng Gemini Flash
  run_models.py    chạy một tầng trên dataset, ghi log, thống kê
tests/             unit test
docs/              kế hoạch & tiến độ
data/              (gitignore) dữ liệu sinh ra
```
