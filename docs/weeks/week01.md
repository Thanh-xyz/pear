# Tuần 1 (23/11 – 29/11): Hạ tầng & Dữ liệu

**Mục tiêu:** có môi trường chạy được, gọi được cả 3 tầng model, dataset ~3.000 câu ở định dạng thống nhất, chạy thử (pilot) 30 câu cho mỗi tầng.

**Code đã có sẵn (khung tuần 1):**
`src/config.py`, `src/llm_client.py`, `src/answer_extract.py`, `src/prompts.py`, `src/io_utils.py`,
`scripts/check_setup.py`, `scripts/build_dataset.py`, `scripts/translate_math.py`, `scripts/run_models.py`, `tests/`.

---

## Ngày 1 (T2 23/11): Môi trường

- [ ] Tạo venv và cài thư viện:
  ```bash
  cd project
  python3 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  pytest -q                       # unit test trích đáp án phải pass hết
  ```
- [ ] Cài Ollama và tải model local:
  ```bash
  curl -fsSL https://ollama.com/install.sh | sh
  ollama pull qwen2.5:3b          # ~1.9GB; thử thêm qwen2.5:1.5b
  ollama run qwen2.5:3b "Tính 48 chia 2 cộng 15"     # thử tay
  ```
- [ ] Lấy API key tại https://aistudio.google.com/apikey. Chạy `cp .env.example .env` rồi điền key.
  > Lưu ý: gói **Google AI Pro** (đăng ký trên app Gemini) **không** đi kèm quota API. API tính theo key AI Studio (free tier hoặc bật billing).
- [ ] `python -m scripts.check_setup --list-models`: xem tên model thật, sửa `configs/models.yaml` nếu cần.
- [ ] Ghi lại **rate limit** thật của key (RPM/RPD cho Flash và Pro) vào `models.yaml` (`rpm`).

**Xong khi:** `pytest` pass, `ollama list` có model.

## Ngày 2 (T3 24/11): Kiểm tra client

- [ ] `python -m scripts.check_setup`: cả 3 tầng trả lời đúng câu thử (đáp án 39), in ra token/latency/cost.
- [ ] Đọc `src/llm_client.py` để hiểu: retry, rate limiter, cách tính tiền (thinking token tính giá như output).
- [ ] Đo tốc độ local: ghi `tokens/giây` của qwen2.5:3b và 1.5b trên máy (lấy `output_tokens / latency_s`).
  Từ đó **ước tính thời gian** chạy 3.000 câu (khoảng 300 token output/câu).
- [ ] Quyết định model local: 3B nếu chạy 3.000 câu mất ≤ 1 đêm (~10 giờ), ngược lại dùng 1.5B.
- [ ] Kiểm tra Gemini Pro với `thinking_budget` 1024 / 2048: chi phí/câu và độ chính xác có khác nhiều không (thử 5 câu khó).

**Xong khi:** biết rõ tốc độ và giá/câu của từng tầng. Ghi vào PROGRESS.md.

## Ngày 3 (T4 25/11): Dữ liệu tiếng Việt có sẵn

- [ ] `python -m scripts.build_dataset --sources vimathqa vigsm8k vnhsge`
- [ ] Mở `data/processed/dataset.jsonl`, đọc tay ~10 câu mỗi nguồn:
  - ViMathQA: các lựa chọn A–D đúng thứ tự, `gold` đúng chữ cái?
  - ViGSM8K: `gold` là số sạch?
  - VNHSGE: câu nào còn tham chiếu "hình", "bảng" mà mất nội dung thì bổ sung từ khóa vào `_FIGURE_HINT` để lọc.
- [ ] Ghi số câu hợp lệ thật của VNHSGE (dự kiến ~200).

**Xong khi:** 3 nguồn được tải và kiểm tay, không còn lỗi định dạng rõ ràng.

## Ngày 4 (T5 26/11): Dịch MATH

- [ ] `python -m scripts.translate_math --dry-run`: xem số câu và chi phí ước tính.
- [ ] `python -m scripts.translate_math --limit 20`, rồi đọc kỹ 20 bản dịch:
  - LaTeX còn nguyên? Thuật ngữ đúng ("số nguyên tố", "tổ hợp", "đa thức"...)?
  - Có câu nào model tự giải luôn thay vì chỉ dịch không? Nếu có thì sửa `TRANSLATE_SYSTEM`.
- [ ] Dịch toàn bộ: `python -m scripts.translate_math` (chạy tiếp được nếu bị ngắt).
- [ ] Kiểm tay thêm 30 câu ngẫu nhiên; ghi tỉ lệ bản dịch lỗi (mục tiêu < 5%).

**Xong khi:** `data/interim/math_vi.jsonl` có ~900 câu.

## Ngày 5 (T6 27/11): Gộp dataset + đọc paper

- [ ] `python -m scripts.build_dataset` (tất cả nguồn) để ra ~3.000 câu, xem bảng phân bố train/val/test.
- [ ] Commit `configs/` và code. **Không** commit `data/` (đã có trong .gitignore). Lưu lại `seed` để tái tạo được.
- [ ] Đọc **RouteLLM** (mục 3–5: bài toán, metric APGR/CPT) và **FrugalGPT** (mục cascade). Ghi tóm tắt ~1 trang vào `docs/notes/related_work.md`. Phần này dùng lại cho chương 2 của báo cáo.

## Ngày 6–7 (T7–CN 28–29/11): Pilot

- [ ] Pilot 30 câu (cân bằng 4 nguồn) cho từng tầng:
  ```bash
  python -m scripts.run_models --tier flash --split train --limit 30
  python -m scripts.run_models --tier pro   --split train --limit 30
  python -m scripts.run_models --tier local --split train --limit 30
  ```
- [ ] Với mỗi tầng: kiểm tra cột `no_pred` (không trích được đáp án). Nếu > 3% thì đọc `text` các câu đó và sửa prompt hoặc regex (thêm test case vào `tests/test_answer_extract.py`).
- [ ] Kiểm tay 20 dòng có `correct=False`: model sai thật hay do chấm sai? Nhất là nguồn `math_vi` (so khớp LaTeX). Nếu chấm sai nhiều thì `pip install math-verify`.
- [ ] Ước tính tổng chi phí và thời gian cho tuần 2 từ số liệu pilot (cost trung bình/câu × 3.000).
- [ ] Viết tổng kết tuần 1 vào `docs/PROGRESS.md`.

---

## Bàn giao cuối tuần 1

| Bàn giao | Kiểm tra |
|---|---|
| `data/processed/dataset.jsonl` ~3.000 câu, 4 nguồn | Bảng phân bố in ra từ build_dataset |
| 3 tầng gọi được, có log token/latency/cost | `check_setup` OK |
| Pilot 30 câu × 3 tầng | `run_models --summary-only`; `no_pred` ≤ 3% |
| Bộ chấm đáp án đáng tin | `pytest` pass; kiểm tay 20 câu sai |
| Ước tính chi phí/thời gian tuần 2 | Ghi trong PROGRESS.md |
| Ghi chú related work | `docs/notes/related_work.md` |

## Nếu bị trễ

- Chưa dịch xong MATH: tuần 2 vẫn chạy được trên 3 nguồn tiếng Việt, dịch MATH chạy song song.
- Ollama quá chậm: chuyển sang `qwen2.5:1.5b`, hoặc chạy tầng local trên Kaggle (cài Ollama trong notebook hoặc dùng `transformers`).
