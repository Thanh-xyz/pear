# MODEL-01-MIGRATE — phương án thay Gemini 2.5

- Task / tuần / writer: **MODEL-01-MIGRATE**, tuần 01–02, coordinator. Chỉ làm local, không delegate hoặc commit/push/merge.
- Ngày kiểm: **02/12/2026**, Asia/Ho_Chi_Minh. Run `194328-259319-gemini-migration-preparation`.
- **DONE phần chuẩn bị**. MODEL-01 vẫn **PARTIAL, smoke 1/3**; pilot 0/90 responses, nhãn 0/30. Chưa nghiệm thu inference của cặp model mới.
- [Progress](../progress.md) · [Task board](../next-steps.md) · [Report](../../2026-12-02/reports/194328-259319-gemini-migration-preparation.md) · [Notebook15](../../../notebooks/15_gemini_migration_readiness.ipynb).

## Kết luận và candidate

Gemini vẫn có model phục vụ. Hai alias `gemini-2.5-flash/pro` tự chuyển sang model khác từ **01/12/2026**; giữ tên cũ sẽ làm mất identity thí nghiệm. Candidate dưới đây theo đúng đường migration Google chỉ định, chưa được benchmark.

Nguồn chính thức: [deprecations](https://aistudio.google.com/docs/deprecations), [migration 3.8](https://aistudio.google.com/docs/whats-new-gemini-3.8#migrate-to-gemini-3-8-flash), [migration 3.5](https://aistudio.google.com/docs/whats-new-gemini-3.6#migrate-to-gemini-3-5-flash-lite), [pricing](https://aistudio.google.com/docs/pricing). [Bằng chứng và ngày kiểm](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/official-sources.json).

| Routing role | Candidate model | Thinking | Public Standard USD/1M input/output | Trạng thái |
|---|---|---|---|---|
| local | qwen2.5:3b | như cũ | API fee 0; chưa đo điện/phần cứng | Smoke trước đã PASS; không gọi lại |
| flash | gemini-3.5-flash-lite | minimal | 0.30 / 2.50 | Metadata/count PASS; generation chưa chạy |
| pro | gemini-3.8-flash | medium | 0.75 / 3.75 đến 31/12/2026 | Metadata/count PASS; generation chưa chạy |

`pro` là vai trò routing; model vật lý trong candidate là Flash 3.8. Thứ tự accuracy/cost thực chưa được chứng minh. `minimal` không bảo đảm 0 thinking tokens. Gemini 3 bỏ sampling temperature, nên không thể tuyên bố inference deterministic hoặc temperature=0 như kế hoạch cũ.

Giá công khai không chứng minh account billing/free tier/quota; các mục đó vẫn unknown. Từ **01/01/2027**, giá 3.8 công bố là **1.50 / 7.50 USD/Mtokens**; phải kiểm lại trước chạy. `rpm: 2` chỉ là giới hạn dispatch thận trọng, chưa phải quota thật.

## Thay đổi đã làm và kiểm

1. [Profile opt-in](../../../configs/models.gemini3-candidate.yaml) qua `NLP_MODELS_CONFIG`: đường tương đối tính từ project ROOT; không sửa `.env` hoặc default. Client cache tách theo profile để notebook không dùng nhầm client cũ. Profile thiếu sẽ fail, không fallback. Candidate chỉ có ba tầng, không có reference/translator; không dùng profile này để dịch data.
2. Client bỏ temperature khi `supports_temperature=false`. Kiểm effective thinking config trước counting/network: 3.8 không nhận minimal; Gemini 3 không nhận thinking budget. Fingerprint thêm cờ sampling và ghi temperature=null khi bỏ tham số. Đổi model/thinking/cap/prompt cần contract và response namespace riêng.
3. Phát hiện SDK 2.33 từ chối `CountTokensConfig.system_instruction` trên Developer API trước khi gửi HTTP. Sửa REST `countTokens` dùng `generateContentRequest`, gồm exact system + prompt, nested model ID, key trong header, timeout và không redirect. Count HTTP không tự retry.
4. Metadata **2/2 PASS** và REST counting **2/2 PASS**, **105 input tokens/model** cho đề probe + system. Đây chưa phải phép kiểm generation hoặc hóa đơn; pre-count có thể khác lượng input thực tính phí. Artifact SDK failure và correction được giữ.
5. Full suite **487 PASS / 3,80s**, 18 test mới. Notebook15 Run All trong process sạch/IPython: **5 code cells / 0 lỗi / 0,487s**, 5 bảng HTML; network bị chặn khi thực thi. Không tạo response giả.
6. Contract và dry-run ba tầng cùng **30 train IDs / seed42 / nguồn 8/8/7/7** đã pin.

[Contract](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/response-contract.candidate.json) · [Dry-run](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/dry-run-three-tiers.json) · [Counts](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/count-rest-preflight.json) · [Tests](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/tests-full.json) · [Notebook execution](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/notebook15-execution.json).

## Hợp đồng chạy tiếp — đề xuất, chưa phát sinh chi tiêu

Chốt candidate và trần tổng đề xuất **2 USD** trước generation. [bounded-run-plan.json](../../../data/processed/audits/2026-12-02/194328-259319-gemini-migration-preparation/bounded-run-plan.json) chứa năm lệnh cụ thể, chưa chạy:

| Bước | Tier | Max requests | Output reserve cap | USD cap / invocation |
|---|---|---:|---:|---:|
| Smoke | flash | 2 | 2048 | 0.02 |
| Smoke | pro | 2 | 8192 | 0.04 |
| Pilot30 sau smoke 3/3 | local | 30 | 30720 | 0.00 |
| Pilot30 sau smoke 3/3 | flash | 60 | 61440 | 0.30 |
| Pilot30 sau smoke 3/3 | pro | 60 | 245760 | 1.50 |

Tổng cap các lệnh chạy một lần là **1.86 USD**, không phải ước tính hóa đơn. Retry=0, workers=1; smoke deadline 120s, pilot deadline 3600s/tier, request timeout 90s. Request budget paid tính cả count + generation. Local smoke đã PASS, không lặp lại.

Chỉ chạy pilot sau smoke 3/3. Nếu đáp án sai, truncated, usage unknown hoặc model_version khác dự kiến thì dừng và kiểm; không tự chạy lại để reset cap. Phải đối soát receipts và tổng ngân sách trước một lượt mới. Guard hoạt động theo process, không cam kết hóa đơn provider hoặc hủy request đã tới server.

Response root riêng: `data/responses/gemini3-candidate-20261202`; runner thêm dataset version + SHA prefix. Contract khớp output caps **1024/2048/8192**. Dùng đúng 30 train IDs đã pin, không val/test. Đủ ba response hợp lệ mới gán nhãn; thiếu/lỗi/truncated vẫn unknown.

Ví dụ kiểm offline profile, không generation:

```bash
NLP_MODELS_CONFIG=configs/models.gemini3-candidate.yaml .venv/bin/python -m scripts.run_models \
  --tier flash --data data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl \
  --split train --limit 30 --workers 1 --responses-dir data/responses/gemini3-candidate-20261202 --dry-run
```

Candidate đã cụ thể để chốt, không cần yêu cầu người dùng tìm model ID từ đầu. Nếu cần giữ model vật lý Pro, catalog có `3.1-pro-preview`, nhưng đó là profile khác, chưa kiểm giá/inference. Chuyển provider là phương án riêng cần counting/telemetry/price contract mới; reference hiện tại không tự thay ba tầng.
