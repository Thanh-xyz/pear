# Báo cáo: rà gold và chuẩn bị dịch MATH

- Ngày / múi giờ: 2026-11-30 / Asia/Ho_Chi_Minh; bắt đầu theo run-id `084517-838098-gold-math-preparation`, UTC bắt đầu trong [baseline](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/baseline.json).
- Run-id do `src.reporting.new_report_run` sinh; tiếp nối [kiểm bước tiếp theo](084152-582168-next-work-check.md), người dùng xác nhận làm theo [plan](../../templates/next-steps.md).
- Trạng thái: **PASS review có chủ đích, correction/revalidate, version offline, contract bản dịch, runner guard và notebook; BLOCKED hoàn thành smoke dịch do lỗi API; chưa mở rộng 900 hoặc chạy benchmark**.
- Phạm vi: thực thi local, một agent; không có QA subagent/human review độc lập trong đợt này. Chỉ các request dịch được nêu bên dưới gọi API; không gọi inference ba tầng routing.

## Đã thực hiện và artifact

1. Đọc đủ 30 dòng thuộc 15 nhóm; kiểm stem/lựa chọn/gold/lời giải, dùng 11 phép kiểm hữu tỉ chính xác cho các phép tính số. [Review theo từng ID/hash và bằng chứng](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/gold-review.json).
2. Thêm 30 quyết định có source revision/content hash/before/after/bằng chứng vào [correction](../../../configs/data_corrections.jsonl). Kết quả mới: **15 fix + 1 fix_and_revalidate + 12 review giữ nguyên + 2 quarantine** = 30 dòng. Trong 16 dòng đổi nội dung có **13 dòng đổi gold**, các dòng còn lại sửa lời giải/cấu trúc; không coi 16 là số gold sai.
3. Thêm hành động `review` và `fix_and_revalidate`: fix thường không tự release. Release chỉ cho blocker MCQ được hỗ trợ, kiểm lại choices/gold/stem/đề render và chặn hình/blocker chưa biết; mọi quyết định vẫn khớp hash/before.
4. Revalidate tường minh cả lỗi lặp nhãn C ở `vimathqa-vimathqa_train_v1-6269` và bản sửa D trùng từ đợt trước `vnhsge-MET_Math_IE_2023_23`. Dòng 6269 sau sửa trùng chính xác với 2713, được bỏ khỏi pool bằng duplicate trace, raw/staging vẫn giữ.
5. [Version cuối](../../../data/processed/versions/084517-838098-gold-math-preparation): source adapter → 37 correction → dedup/conflict → quota/grouped split → export mới. Bản `084517-838098-gold-review` là mốc kiểm thử trung gian trước tích hợp contract, giữ nguyên làm lịch sử; version bàn giao là `084517-838098-gold-math-preparation`.
6. [Contract dùng chung notebook/CLI](../../../src/math_translation.py): batch đại diện theo level/chủ đề, manifest source/prompt/model/seed/hash, log raw response + usage/latency/error, strict resume và accept/reject có bằng chứng/hash; không tự accept. Build chỉ nhận bản dịch đã duyệt đúng source còn đủ cấu trúc, giữ gold và raw tiếng Anh.
7. Runner tách log theo dataset version/hash, kiểm manifest/content khi resume, chọn pilot cố định trước resume để ba tầng dùng cùng ID; error có correct/usage/cost null. [Pilot preview 30 câu/ba nguồn, mỗi nguồn 10](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/pilot-preview.json) là offline, không có inference/nhãn routing.
8. [Notebook mới](../../../notebooks/02_gold_math_preparation.ipynb) đã Run All kernel sạch, có output, seed/hash, 2 hình đã xem trực tiếp. Notebook không gọi API hoặc tự sửa/accept dữ liệu.

## Số liệu version bàn giao

| Nguồn | Raw | Eligible | Quarantine | Duplicate | Deferred | Chọn | Train/val/test |
|---|---:|---:|---:|---:|---:|---:|---|
| ViMathQA | 8.211 | 7.951 | 55 | 205 | 0 | 900 | 603/148/149 |
| ViGSM8K | 8.792 | 8.791 | 1 | 0 | 0 | 1.000 | 670/165/165 |
| VNHSGE | 250 | 196 | 54 | 0 | 0 | 196 | 131/32/33 |
| MATH English | 7.500 | 0 | 713 | 0 | 6.787 | 0 | 0/0/0 |
| **Tổng** | **24.753** | **16.938** | **823** | **205** | **6.787** | **2.096** | **1.404/345/347** |

- So với version 29/11: conflict **15 → 1 nhóm**, quarantine **852 → 823**, duplicate **204 → 205**, selected **2.095 → 2.096** do release thêm một VNHSGE. Không exclude vĩnh viễn.
- **8.635 findings / 7.847 ID**; gồm 7.500 ghi chú chưa dịch cùng dấu vết lịch sử/correction, không phải số câu sai. Eligible 16.938 = selected 2.096 + not_selected 14.842.
- Staging **24.716 not_reviewed / 37 assistant_reviewed**; selected **2.092 not_reviewed / 4 assistant_reviewed**. Không suy chất lượng toàn bộ từ 30 mẫu có chủ đích hoặc schema/test pass.
- Còn **1 nhóm / 2 dòng** `vimathqa-vimathqa_train_v1-1772` và `...-4567`: chu vi 46 cm, hai lựa chọn 46 và 46 cm gây mơ hồ cách chấm đơn vị; giữ quarantine, không tự chốt gold. Các quarantine khác ngoài phạm vi review vẫn giữ.
- Bộ MATH raw 7.500 vẫn tiếng Anh, 713 quarantine và 6.787 deferred. **0 bản dịch được chấp nhận**, chưa có dataset MATH tiếng Việt hoặc nhãn routing.

## Batch MATH và kết quả API thực tế

- Pool 900 ID pinned, seed 42; batch mới **20 ID / level 2–5 mỗi loại 5 / đủ 7 chủ đề**. Subject: algebra 3, counting_and_probability 3, geometry 3, intermediate_algebra 3, number_theory 3, precalculus 3, prealgebra 2.
- [Batch hiện hành](../../../data/interim/math-translations/084517-838098-gold-math-preparation/smoke20-gemini38/batch.json), [response attempts](../../../data/interim/math-translations/084517-838098-gold-math-preparation/smoke20-gemini38/responses.jsonl) và [reviews rỗng](../../../data/interim/math-translations/084517-838098-gold-math-preparation/smoke20-gemini38/reviews.jsonl). Reviews rỗng là chưa review/accept, không phải đạt QA.
- Cấu hình translator cũ `gemini-2.5-flash`: **1 request, 404 NOT_FOUND**, provider nói model không còn khả dụng cho người dùng mới. Giữ batch/response gốc trong `smoke20/`.
- Catalog tài khoản trả 65 model, có `models/gemini-3.8-flash` hỗ trợ generateContent. Đối chiếu [trang model chính thức](https://aistudio.google.com/docs/models/gemini-3.8-flash) và [thinking chính thức](https://aistudio.google.com/docs/thinking): dùng model 3.8 với thinking level low, không gửi thinking_budget của 2.5.
- Chỉ cập nhật tiện ích `translator` sang 3.8, output limit 4.096, thinking low, giá null; **không đổi ba tầng routing**. Đường generateContent được catalog xác nhận, không tự migrate API khi chưa có lý do kỹ thuật ngoài timeout.
- 3.8: lần đầu **504 DEADLINE_EXCEEDED**, thử lại đúng manifest một lần với request timeout 60 giây vẫn **504**. Mỗi lần chỉ gửi một request, zero automatic retries, dừng wave sau lỗi.
- Tổng **3 request / 1 câu duy nhất được thử / 0 bản dịch thành công / 19 câu batch hiện hành chưa thử**. Không gọi tiếp 900. Token usage và chi phí thực **unknown/null**, không phải 0; log lỗi cũ không cung cấp latency hữu ích nên không dùng để ước tính tốc độ/chi phí tuần 2.
- [Tổng hợp API](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/api-attempt-summary.json) và [xác minh model/catalog](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/model-verification.json). Catalog không chứng minh inference/quota/giá hoặc độ ổn định; chưa xác định nguyên nhân gốc của 504.

## Kiểm chứng

- `.venv/bin/python -m pytest -q`: **305 passed / 1,89 giây**. Bao phủ no-op review, explicit release, blocker chưa biết/hình/stem trống/render lệch, sampler đại diện, source/prompt/model/response/review hash cũ, duplicate/malformed log, fail-fast sau wave lỗi, unknown usage, accept-gated ingest, grouped build/export và pilot resume theo version.
- `verify_dataset_version`: **PASS 10 payload / 24.753 row hashes/accounting**, 0 nhóm phát hiện xuyên split theo khóa hiện tại. [Kết quả](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/version-verification.json).
- Đối chiếu riêng toàn bộ **24.753 ID × 11 raw/provenance fields** giữa version cũ/mới; content hash mọi dòng kiểm lại. Đúng **16 dòng đổi nội dung** của review mới; các raw field/locator vẫn giữ nguyên. [Bằng chứng](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/handoff-data-verification.json).
- **40 file protected** (28 raw + 11 file version 29/11 + legacy) hash trước/sau không đổi. Dataset legacy vẫn `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.
- Dataset mới SHA-256 `63bd9f74b22ee7644deb6b253f09f20e57f22e47e170d30b3a8b8e03676cff50`; manifest SHA-256 `8b73582a8786bb996b2a879396ee6b3202220cf1b81f7883c51181f36541dbaf`. Manifest có config/correction/code/source hashes; `translation_inputs=null` vì chưa nhập bản dịch thật.
- Notebook **17 cell / 10 code / 2 hình**, Run All `.venv` từ kernel sạch **8.033 giây**, 0 cell lỗi; hash raw/legacy/prior-version/current-version/code trước/sau khớp. Hai PNG đã xem trực tiếp, nhãn/trục rõ, không clipping. [Execution](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/notebook-execution.json), [verification/hình](../../../data/processed/audits/2026-11-30/084517-838098-gold-math-preparation/notebook/090334-919217-gold-math-notebook). Notebook SHA-256 `1ef6720c8556b7475dc39b333490623c63ca9e7891fbcc7257194f7d1d83be01`.
- Ba lệnh `run_models --tier local|flash|pro --data <version>/dataset.jsonl --split train --limit 30 --dry-run` trả cùng 30 ID, log path tách theo tier/version/hash, không gọi API. Đây chưa phải pilot thật và hiện chỉ ba nguồn.
- Lượt sinh notebook ban đầu gặp NameError ở lệnh in metadata sau khi đã ghi file; đọc lại/validate toàn bộ 17 cell và compile code trước khi thực hiện Run All thành công. Không chạy lại tạo notebook hoặc ghi đè mù.
- Kiểm 59 link local trong tài liệu cập nhật/notebook: không target thiếu; `git diff --check` PASS. Scan exact project API key trên code/config/docs/notebook/artifact/response: không phát hiện literal secret (không in giá trị). Hash 40 protected file và notebook read-back vẫn khớp.

## File thay đổi và giới hạn

Sửa: `configs/data_corrections.jsonl`, `configs/models.yaml`, `src/data_quality.py`, `src/llm_client.py`, `scripts/build_dataset.py`, `scripts/translate_math.py`, `scripts/run_models.py`, hai test quality/translate, `README.md`, tài liệu ngày/index/progress/next steps. Thêm module translation, hai file test mới, notebook và report này. Artifact/version/raw response ở vùng data ignore, không commit dữ liệu hoặc key.

Chưa có human/independent math review; chưa rà ngẫu nhiên rộng theo nguồn, mọi paraphrase, toàn bộ 823 quarantine hoặc toàn bộ gold. Chưa xác minh license thêm so với snapshot trước. Acceptance/build path đã kiểm bằng fixture, **chưa được chứng minh bằng bản dịch live thành công**. Notebook chỉ đọc/kiểm, không tự duyệt.

## Bước tiếp theo và Git

1. Khi API trả lời ổn định, resume đúng batch 20 đã pin theo lệnh bên dưới; đọc từng cặp EN/VI và ghi review khớp hash. Không đổi prompt/model rồi resume vào batch cũ.
2. Smoke QA đạt mới mở rộng pool 900, kiểm thêm 30, build/verify version bốn nguồn và Run All notebook với phiên bản mới.
3. Rà bằng chứng bổ sung cho nhóm đơn vị 46/46 cm và mở rộng mẫu QA theo nguồn. Chuẩn bị ba tầng trước pilot thật: Ollama chưa có executable trong PATH; inference/giá/quota local/Flash/Pro chưa xác minh đợt này.
4. Runner đã có guard version và pilot selection cố định; output cũ thiếu provenance phải review/migrate tường minh, không resume chỉ theo ID.

```bash
.venv/bin/python -m scripts.translate_math --limit 20 --workers 1 --max-retries 0 --request-timeout 60 \
  --output-dir data/interim/math-translations/084517-838098-gold-math-preparation/smoke20-gemini38
```

Nhánh `docs/data-pipeline-plan` có nhiều thay đổi từ trước được bảo toàn; toàn bộ đợt này local, **không stage/commit/push/merge**. Không đánh dấu hoàn thành mốc dịch/pilot chỉ vì có code, test và batch manifest.
