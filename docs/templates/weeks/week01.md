# Tuần 1 (23/11 – 29/11): Hạ tầng & Dữ liệu

> **Trạng thái thực tế: PARTIAL.** Lịch dưới đây là mục tiêu gốc, không tự đánh dấu xong theo ngày đã qua. Cập nhật [progress](../progress.md), [nhiệm vụ](../next-steps.md) và checklist này ngay sau mỗi kết quả mới, gồm PARTIAL/FAIL/BLOCKED. [Bằng chứng gần nhất về dữ liệu/gold](../../2026-11-30/reports/134215-339462-math-gold-review.md).

> Hiện có2.996 câu bốn nguồn; MATH900/900 do trợ lý dịch trực tiếp và self-review,225 mỗi level2–5. Chưa có inference/pilot đủ ba tầng hoặc human review độc lập.

**Mục tiêu:** có môi trường chạy được, gọi được cả 3 tầng model, dataset ~3.000 câu ở định dạng thống nhất, chạy thử (pilot) 30 câu cho mỗi tầng.

**Code đã có sẵn (khung tuần 1):**
`src/config.py`, `src/llm_client.py`, `src/answer_extract.py`, `src/prompts.py`, `src/io_utils.py`,
`scripts/check_setup.py`, `scripts/build_dataset.py`, `scripts/translate_math.py`, `scripts/run_models.py`, `tests/`.

---

## Ngày 1 (T2 23/11): Môi trường

- [x] Tạo venv và cài thư viện (mốc code trước: 305 test pass; không phải lượt chạy mới của mọi checkpoint):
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
- [x] Đã cấu hình key API riêng trong môi trường; không in key. Khi cần tạo `.env` lần đầu dùng `test -f .env || cp .env.example .env`, không ghi đè file có sẵn. Dịch trực tiếp trong phiên không cần gọi API.
  > Lưu ý: gói **Google AI Pro** (đăng ký trên app Gemini) **không** đi kèm quota API. API tính theo key AI Studio (free tier hoặc bật billing).
- [x] Đã kiểm catalog/tên model và cấu hình tiện ích translator; catalog không chứng minh inference/quota/giá hoặc ba tầng đã chạy được.
- [ ] Ghi lại **rate limit** thật của key (RPM/RPD cho Flash và Pro) vào `models.yaml` (`rpm`).

**Xong khi:** `pytest` pass, `ollama list` có model.

## Ngày 2 (T3 24/11): Kiểm tra client

- [ ] `python -m scripts.check_setup`: cả 3 tầng trả lời đúng câu thử (đáp án 39), in ra token/latency/cost.
- [x] Đã đọc/kiểm client, retry/rate limiter và tách reasoning token trong đợt code; phép đo inference vẫn chưa đạt.
- [ ] Đo tốc độ local: ghi `tokens/giây` của qwen2.5:3b và 1.5b trên máy (lấy `output_tokens / latency_s`).
  Từ đó **ước tính thời gian** chạy 3.000 câu (khoảng 300 token output/câu).
- [ ] Quyết định model local: 3B nếu chạy 3.000 câu mất ≤ 1 đêm (~10 giờ), ngược lại dùng 1.5B.
- [ ] Kiểm tra Gemini Pro với `thinking_budget` 1024 / 2048: chi phí/câu và độ chính xác có khác nhiều không (thử 5 câu khó).

**Xong khi:** biết rõ tốc độ và giá/câu của từng tầng. Ghi vào docs/templates/progress.md.

## Ngày 3 (T4 25/11): Dữ liệu tiếng Việt có sẵn

- [x] Build offline ba nguồn có version riêng: `python -m scripts.build_dataset --sources vimathqa vigsm8k vnhsge`
- [x] Đã rà có chủ đích khoảng 10 câu mỗi nguồn ban đầu, sau đó bổ sung review theo ID/hash; không coi là QA toàn bộ. Theo dõi bản version hiện hành thay vì sửa legacy:
  - ViMathQA: các lựa chọn A–D đúng thứ tự, `gold` đúng chữ cái?
  - ViGSM8K: `gold` là số sạch?
  - VNHSGE: câu nào còn tham chiếu "hình", "bảng" mà mất nội dung thì bổ sung từ khóa vào `_FIGURE_HINT` để lọc.
- [x] Ghi số VNHSGE eligible/chọn thực tế: 196 câu trong version hiện hành; chưa chứng nhận toán học toàn bộ.

**Xong khi:** 3 nguồn được tải và kiểm tay, không còn lỗi định dạng rõ ràng.

## Ngày 4 (T5 26/11): Dịch MATH

- [x] Dry-run pool pinned 900 câu, level 2–5 mỗi loại 225; giá/usage chưa xác minh giữ unknown/null.
- [x] Đã dịch trực tiếp trong phiên 20 câu đại diện, mỗi level 5 câu và đủ 7 chủ đề; self-review và import thực tế theo hash. API/script là tùy chọn, không phải điều kiện bắt buộc. Đã kiểm:
  - LaTeX còn nguyên? Thuật ngữ đúng ("số nguyên tố", "tổ hợp", "đa thức"...)?
  - Có câu nào model tự giải luôn thay vì chỉ dịch không? Nếu có thì sửa `TRANSLATE_SYSTEM`.
- [x] Dịch thêm880 câu, đủ900/900; giữ EN/VI và source/translation/review hash, assistant self-review. Build mới2.996 câu/900 MATH đã verify; không phải review độc lập.
- [x] Second-pass thêm30 bản dịch ngẫu nhiên từ880 mới, seed42:0/30 lỗi ngữ nghĩa,2 lỗi dấu câu đã sửa. Do trợ lý tự rà, chưa review độc lập; không suy chất lượng toàn900 từ mẫu nhỏ.

**Xong khi:** có khoảng 900 bản dịch đạt workflow QA trong version đã chọn; không bắt buộc filename legacy `math_vi.jsonl`. Hiện đủ900/900; notebook04 RunAllPASS0 lỗi.

## Ngày 5 (T6 27/11): Gộp dataset + đọc paper

- [x] Build offline bốn nguồn bằng hàm dùng chung `scripts.build_dataset.build_dataset` + export:2.996 câu, split2.008/493/495; verifyPASS. Notebook04 RunAllPASS0 lỗi.
- [x] Đã lưu seed/hash/manifest và tái tạo version riêng; dữ liệu/artifact không đưa vào Git. **Chính sách hiện tại chỉ local; commit/push/merge khi người dùng yêu cầu lại**, không tự coi commit là điều kiện bắt buộc của mốc này.
- [ ] Đọc **RouteLLM** (mục 3–5: bài toán, metric APGR/CPT) và **FrugalGPT** (mục cascade). Ghi tóm tắt ~1 trang vào `docs/templates/notes/related_work.md`. Phần này dùng lại cho chương 2 của báo cáo.

## Ngày 6–7 (T7–CN 28–29/11): Pilot

- [ ] Pilot 30 câu (cân bằng 4 nguồn) cho từng tầng, sau khi dữ liệu/smoke đạt; hiện mới có guard/dry-run, chưa inference. Truyền rõ version đã QA:
  ```bash
  python -m scripts.run_models --tier flash --data data/processed/versions/VERSION_DA_QA/dataset.jsonl --split train --limit 30
  python -m scripts.run_models --tier pro --data data/processed/versions/VERSION_DA_QA/dataset.jsonl --split train --limit 30
  python -m scripts.run_models --tier local --data data/processed/versions/VERSION_DA_QA/dataset.jsonl --split train --limit 30
  ```
- [ ] Với mỗi tầng: kiểm tra cột `no_pred` (không trích được đáp án). Nếu > 3% thì đọc `text` các câu đó và sửa prompt hoặc regex (thêm test case vào `tests/test_answer_extract.py`).
- [ ] Kiểm tay 20 dòng có `correct=False`: model sai thật hay do chấm sai? Nhất là nguồn `math_vi` (so khớp LaTeX). Nếu chấm sai nhiều thì `pip install math-verify`.
- [ ] Ước tính tổng chi phí và thời gian cho tuần 2 từ số liệu pilot (cost trung bình/câu × 3.000).
- [x] Đã ghi kết quả/thành phần còn thiếu trong `docs/templates/progress.md`; tiếp tục cập nhật ngay mỗi kết quả mới, không đợi cuối tuần hoặc mặc định tuần 1 đã xong.

---

## Bàn giao cuối tuần 1

| Bàn giao | Kiểm tra |
|---|---|
| `data/processed/dataset.jsonl` ~3.000 câu, 4 nguồn | Bảng phân bố in ra từ build_dataset |
| 3 tầng gọi được, có log token/latency/cost | `check_setup` OK |
| Pilot 30 câu × 3 tầng | `run_models --summary-only`; `no_pred` ≤ 3% |
| Bộ chấm đáp án đáng tin | `pytest` pass; kiểm tay 20 câu sai |
| Ước tính chi phí/thời gian tuần 2 | Ghi trong docs/templates/progress.md |
| Ghi chú related work | `docs/templates/notes/related_work.md` |

## Nếu bị trễ

- Chưa dịch xong MATH: tuần 2 vẫn chạy được trên 3 nguồn tiếng Việt, dịch MATH chạy song song.
- Ollama quá chậm: chuyển sang `qwen2.5:1.5b`, hoặc chạy tầng local trên Kaggle (cài Ollama trong notebook hoặc dùng `transformers`).

## Checkpoint bắt buộc

Mỗi khi có kết quả mới, coordinator cập nhật progress/next-steps/tuần ngay kèm bằng chứng và phần chưa đạt; subagent gửi templates_delta, không tự ghi file tracking chung. Lỗi API/response thiếu không phải model sai hoặc nhãn 3.

DATA-01:900/900, build2.996 verifyPASS; notebook04 đã RunAllPASS. Chưa test Ollama.

Checkpoint QA:900/900 bản dịch; mẫu30 mới seed42 được second-pass bằng trợ lý,0 lỗi ngữ nghĩa,2 dấu câu đã sửa. Không phải human/independent review; build mới đãPASS2.996 câu; notebook04 đã RunAllPASS.

Bàn giao DATA-01/04:322 test pass/2,24 giây;126 protected hash không đổi; notebook04 RunAll12,307 giây/0 lỗi và visual QA đạt. Tuần1 vẫn PARTIAL vì smoke/pilot/notes chưa hoàn tất.

## Checkpoint QA hiện hành

- [x] DATA-02 đợt hữu hạn:120 mẫu phân tầng mới +8 replacement được review;14+2 dòng sửa,1 goldD→C;2 targeted46/46cm được rà,tiếp tục quarantine. Không đánh dấu toàn bộ QA/review độc lập hoàn tất.
- [x] DATA-04: `114217-630176-data-qa-expansion-v2`,2.996 câu,quarantine838,registry135,verifyPASS;Notebook05 clean RunAll0 lỗi/visualQA PASS.
- [x] Kiểm bàn giao QA:331 test pass/2,09 giây,143 baseline hash giữ nguyên/5 thay đổi có chủ đích;link/hash/version/Git PASS.
- [ ] DATA-05 toàn pool:28/900 gold đã self-review,còn872 not_reviewed;review độc lập/human chưa có.
- [x] DATA-05 batch28:7/level,4/topic,split10/9/9;28 gold khớp,3 NOTE/3 ID,0 sửa gold/content;registry163,version riêng verifyPASS,347 test vàNotebook06 cleanRunAll/visualQA PASS.
- [ ] Review độc lập và các note/quarantine chưa có evidence mới; DATA-02/03 PARTIAL.

Người dùng ưu tiên data trước model. Không Ollama/API/pilot/nhãn routing ở đợt QA. Các checkpoint tiến trình cũ bảo toàn trong [snapshot](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/templates-before-final-summary.json). Tuần1 vẫn PARTIAL.

## Checkpoint DATA-05 hiện hành

Version `134215-339462-math-gold-review`,2.996 câu;ID/split/content hash giữ nguyên,chỉ28 metadata review đổi. Selected122 assistant_reviewed/2.874 not_reviewed;MATH28/872. Semantic quality not_certified;không API/Ollama/inference/nhãn routing. Batch28 DONE,task/tuần vẫnPARTIAL. [Plan](../math-gold-review.md) · [Report](../../2026-11-30/reports/134215-339462-math-gold-review.md) · [Checkpoint trước hợp nhất](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/templates-checkpoints-before-consolidation.json). **Kiểm bàn giao cuối PASS** ([bằng chứng](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json)).


Checkpoint GIT-01/DATA-05 batch02:người dùng yêu cầu tạoPR vào main rồi tiếp tục batch mới. GIT-01 IN_PROGRESS;hash bàn giao28/900 vàcredential-pattern scan117file PASS,347test là lượt đã xác minh trước đó,chưa chạy lại. Chuẩn bị commit/push/PR phần hiện có trên docs/data-pipeline-plan;không merge. Batch02 sẽ chạy trên nhánh local riêng từ872câu chưa rà.

GIT-01 checkpoint staged-diff FAIL:report lịch sử095108 có1 dòng trống thừa ởEOF,mới lộ khi đưa file untracked vào index. Chỉ bỏ newline thừa,giữ nguyên wording/số liệu/kết luận;kiểm staged-diff tiếp,không rerun test do chỉ whitespace.

GIT-01 checkpoint:staged-diff PASS sau sửa1 newlineEOF;111file thay đổi thuộc pipeline/notebook/docs hiện có. Hash code/test vàkết quả347test giữ nguyên;chuẩn bị commit/push vàmởPR vào main theo yêu cầu người dùng,không merge.
