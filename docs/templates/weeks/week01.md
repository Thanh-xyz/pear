# Tuần 1 (23/11 – 29/11): Hạ tầng & Dữ liệu

**Đối soát task 07/12:** [report](../../2026-12-07/reports/140503-319987-partial-task-closeout.md). DATA follow-up BLOCKED_INPUT_EVIDENCE: thiếu8ID/scopehash; không có queue local đã biết còn chưa review. Không chứng nhận hoàn tất DATA tổng thể.

<!-- CONTINUOUS-BEGIN -->
**DATA-OPEN-ITEMS/RECONCILE — DONE có phạm vi, 07/12/2026.** Đã kiểm 18 evidence pins / 4 manifests; 2.995 rows / 2.932 groups; split 2.008/493/494, group cross-split 0. Hai MATH cases đã excluded trong release; 8 IDs còn thiếu, hồ sơ human scope/ID/hash chưa pin và source ambiguity vẫn unresolved. DATA overall PARTIAL. [Report](../../2026-12-07/reports/084327-005290-data-open-items-reconciliation.md) · [Plan](../plans/offline-continuation.md).

Bước tiếp theo cho DATA chỉ mở khi có ID/evidence mới; không lặp queue/review đã đóng.
<!-- CONTINUOUS-END -->


<!-- FREE-INTEGRATION-BEGIN -->
*Checkpointintegrationlịchsửtrướcpilot;trạngtháiGroq hiện hànhxem [tuần02](week02.md) và [progress](../progress.md).*
**MODEL-01-FREE-INTEGRATION DONE — technical/config/setup scope**, `094318-106472-free-model-plan-integration` (05/12/2026). **Default: local Qwen2.5:3B → Groq GPT-OSS20B → Groq GPT-OSS120B**, Groq Billing Free/$0/CurrentPlan đã xác minh. Hai cloud native setup PASS39; reuse local evidence với fingerprintkhớp, không rerun. OpenRouterfree Lightning/Ultra nativePASS39, còn46/50lượtngày/balance0USD; profile opt-in riêng, không autođổi model. GPT key được userxácnhậngiữnguyên; credit2032.1078353USD của provider, nhưng403`client_not_allowed` chặnscript/SDK. **759testsPASS/6.06s;Notebook22 clean6code/0errors/6tables/visualPASS;dryrun30IDs/tier,labels0**, chưa datasetpilot. Public-list modeled cost tách billedfeeunknown; giữcácguard. Tuần01/02 vẫnPARTIAL, review24/multisource còn dở. [Plan](../plans/free-model-integration.md) · [Report](../../2026-12-05/reports/094318-106472-free-model-plan-integration.md).
<!-- FREE-INTEGRATION-END -->

<!-- PROVIDER-AUDIT-BEGIN -->
**MODEL-01-PROVIDER-AUDIT DONE — API scope; Groq/Gemini USD unknown** (2026-12-05, `092923-998071-provider-key-credit-audit`). Auth3/3;7GET +8bounded generation attempts/4PASS/4FAIL trên6models, không benchmark. Gemini Flash-Lite3.5 PASS;3.8=503→timeout. Groq GPT-OSS20B/120B PASS,headers1000RPD/8000TPM. OpenRouter balance0USD/keycap100USD/free49/50còn;Nemotron Ultra freePASS/Gemma free429×2. Key mới chuyển từ`.env.example` sang`.env`,sample placeholders. Đềxuất Groq20B→120B, chưa đổi tiers;bounded CLI thiếu native count hook, integration TODO;review24/labels giữ nguyên. [Report](../../2026-12-05/reports/092923-998071-provider-key-credit-audit.md).
<!-- PROVIDER-AUDIT-END -->

> **MODEL-01-MIGRATE DONE preparation** `194328-259319-gemini-migration-preparation`: profile candidate, sửa countTokens/system instruction và bỏ temperature;487tests PASS;Notebook15 clean RunAll5cells/0errors. Metadata2/2/count2/2PASS,105input/model;generation0. Chờ chốt candidate +USDcap đềxuất2USD;smoke vẫn1/3,tuần vẫn PARTIAL. [Report](../../2026-12-02/reports/194328-259319-gemini-migration-preparation.md).


<!-- CURRENT-ADJUDICATION-BEGIN -->
**DATA-REGISTRY-V2 — DONE phạm vi local**, checkpoint [151441-900989-data-registry-v2-handoff](../../2026-12-02/reports/151441-900989-data-registry-v2-handoff.md). V2 150506-226498-data-registry-v2: **2.995 câu**, MATH900/ViGSM8K1.000/ViMathQA900/VNHSGE195; train/val/test **2.008/493/494**. Native verify PASS; 101 ID vào/102 ra; 497 ID chung đổi split; group leakage0; không còn replacement chưa review. Registry1.168→1.439; V1 và160 artifacts giữ hash. Notebook12 clean IPython kernel RunAll5code cells/0errors/10,110s, visualQA PASS;379tests PASS/2,92s. DATA-02/03 và tuần1 vẫn PARTIAL,tuần2 chưa inference. [Checks](../../../data/processed/audits/2026-12-02/151441-900989-data-registry-v2-handoff/handoff-checks.json).
<!-- CURRENT-ADJUDICATION-END -->

> **Trạng thái thực tế: PARTIAL.** Guards DONE local,410tests PASS/3,36s;Notebook13 RunAll4cells/0errors/visualPASS. Local smoke1/3 PASS(39,128in/77out,11,70s);Gemini bịchặn chờmodel + USDcap,pilot0. [Report](../../2026-12-02/reports/160510-610925-model-run-guards.md).

> V2 hiện hành 150506-226498-data-registry-v2:2.995câu/MATH900,split2008/493/494;registry1439;nativeverify/Notebook12/379tests/visualQA PASS;replacementpending0. V1immutable;group leakage0.

**MODEL-01-GUARDS DONE local:** code/tests/notebook/localsmoke đã kiểm;không suy thành modelsmoke3/3 hoặc pilotDONE.

## Checklist DATA hiện hành

- [x] MODEL-01-PROVIDER-AUDIT và integration: provider/config/guard đã kiểm; Groq V2 pilot30/tier hoàn tất ở tuần02. Chưa benchmark toàn dataset.

- [x] Adjudication18/72 vàcompose171dispositions cótrace,không giao lại ID đã chốt.
- [x] Supersession5priorreviews;giữpriorfix4128;đính chính evidence ghépnhầm825.
- [x] Review106replacementdecisions mới;101selectedIDmới đều hash-bound,0pending.
- [x] Fullrawnormalize/translation902/regroup/dedup/groupedsplitV2;nativeverifyPASS24.753stagingrows.
- [x] Notebook12 clean IPython kernel5cells/0errors/10,110s;visualQA PASS;379testsPASS/2,92s;hash/link/diff/read-back trongfinalreport.
- [x] Ghi nhận human đã review data theo xác nhận của người dùng ngày 2026-12-02; không tự suy coverage hoặc đổi metadata theo từng dòng.
- [ ] Hoàn thiện hồ sơ scope/ID/hash review và danh sách 8 targeted MATH IDs khi có; DATA-03/FOLLOWUP giữ riêng, chỉ mở lại khi có evidence mới.
- [x] RESEARCH-01: đọc RouteLLM/FrugalGPT, ghi [related_work.md](../notes/related_work.md).
- [x] MODEL-01 preflight: venv/key/Ollama metadata đạt; PILOT-01 dry-run ba tầng cùng 30 train IDs/seed 42/nguồn 8/8/7/7.
- [x] MODEL-01-GUARDS: limits/latency/resume identity và410tests;Notebook13 cleanRunAll/visualPASS.
- [x] MODEL-01 local smoke:39 đúng,128in/77out,11,70s,1attempt.
- [x] MODEL-01-MIGRATE preparation: candidate opt-in, profile cache isolation, SDK serialization/countREST, contract/dry-run,487tests/Notebook15 PASS;không inference.
- [x] MODEL-01 cloudsetup mới: Groq20B/120B nativePASS39, FreeBilling verified;localpriorprobe/fingerprintkhớp.
- [x] PILOT-01-GROQ-V2: 30 train IDs/tier valid coverage; review 90/90 effective outputs, không human/independent. Full 2.995 responses và production labels còn TODO; xem [week02](week02.md) và [task tiếp](../next-steps.md).

[Report hiện hành](../../2026-12-02/reports/160510-610925-model-run-guards.md). Các checklist theo ngày dưới đây là lịch gốc/mốc lịch sử;dùng số liệu ở đầu trang cho version hiện hành.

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
- [x] Kiểm ngày 2026-12-02: `/api/tags` local reachable, có `qwen2.5:3b`; không cài/tải trong đợt này. Các lệnh thiết lập ban đầu dưới đây chưa được thực hiện lại:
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
- [x] RESEARCH-01: đọc **RouteLLM** (bài toán, metric §2.2, method/results §§3–4) và **FrugalGPT** (cascade); ghi [related_work.md](../notes/related_work.md) ngày 2026-12-02. Dùng lại cho chương 2; chưa reimplement/benchmark.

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

## Checkpoint QA trước đợt adjudication (lịch sử)

- [x] DATA-02 đợt hữu hạn:120 mẫu phân tầng mới +8 replacement được review;14+2 dòng sửa,1 goldD→C;2 targeted46/46cm được rà,tiếp tục quarantine. Không đánh dấu toàn bộ QA/review độc lập hoàn tất.
- [x] DATA-04: `114217-630176-data-qa-expansion-v2`,2.996 câu,quarantine838,registry135,verifyPASS;Notebook05 clean RunAll0 lỗi/visualQA PASS.
- [x] Kiểm bàn giao QA:331 test pass/2,09 giây,143 baseline hash giữ nguyên/5 thay đổi có chủ đích;link/hash/version/Git PASS.
- [x] DATA-05 census input900ID:84 trước+816 mới đủ900 quyết định;899retained reviewed/0pending,3goldfix,1newquarantine;review độc lập/human chưa có.
- [x] DATA-04 quota:release `153245-747204-data-task-completion` đạt MATH900/900,225 mỗi level;replacement đã giải/dịch/review riêng trước khi build.
- [x] DATA-05-FOLLOWUP release disposition:1026/627 đã excluded khỏi V2, không thuộc selected/quarantine; source ambiguity chưa giải quyết, chỉ mở lại khi có evidence mới.
- [x] DATA-05 batch28:7/level,4/topic,split10/9/9;28 gold khớp,3 NOTE/3 ID,0 sửa gold/content;registry163,version riêng verifyPASS,347 test vàNotebook06 cleanRunAll/visualQA PASS.
- [ ] Review assistant độc lập DATA-02 chưa chốt;DATA-02/03 vẫn PARTIAL,không suy chất lượng toàn nguồn từ release/tests.

Người dùng ưu tiên data trước model. Không Ollama/API/pilot/nhãn routing ở đợt QA. Các checkpoint tiến trình cũ bảo toàn trong [snapshot](../../../data/processed/audits/2026-11-30/114217-630176-data-qa-expansion/templates-before-final-summary.json). Tuần1 vẫn PARTIAL.

## Checkpoint DATA-05 batch01 đã đóng

Version `134215-339462-math-gold-review`,2.996 câu;ID/split/content hash giữ nguyên,chỉ28 metadata review đổi. Selected122 assistant_reviewed/2.874 not_reviewed;MATH28/872. Semantic quality not_certified;không API/Ollama/inference/nhãn routing. Batch28 DONE,task/tuần vẫnPARTIAL. [Plan](../plans/math-gold-review.md) · [Report](../../2026-11-30/reports/134215-339462-math-gold-review.md) · [Checkpoint trước hợp nhất](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/templates-checkpoints-before-consolidation.json). **Kiểm bàn giao cuối PASS** ([bằng chứng](../../../data/processed/audits/2026-11-30/134215-339462-math-gold-review/handoff-checks.json)).

## Checkpoint DATA-05 batch02 đã đóng

- [x] GIT-01:PR#3 MERGED vào main,commit`46f2f0c`,mergeđượcquan sátngoàiphiên;batch02 local`data/math-gold-batch02`chưa commit/push.
- [x] Batch02:28ID mới từ872 chưa rà,seed2026113006offset1,7/level4/topic,train/val/test9/10/9;28goldkhớp,2NOTE/2ID dấu phẩyVI,0sửagold/content.
- [x] Version`135849-968031-math-gold-batch02`verifyPASS,2.996câu giữID/split/contenthash;MATH56/844,selected150/2846,registry191,prefix163giữnguyên.
- [x] 354test PASS/2,87giây;Notebook07 cleanRunAll8,249giây/0lỗi,visualQA PASS.
- [x] Kiểm bàn giao batch02 PASS:173/177hashgiữnguyên,4đổiđúngphạmvi;link/Git/PRhead/read-backđạt. [Evidence](../../../data/processed/audits/2026-11-30/135849-968031-math-gold-batch02/handoff-checks.json).

DATA-05/tuần1vẫnPARTIAL;không inference/API/Ollama/nhãnrouting. [Plan](../plans/math-gold-review-batch02.md) · [Report](../../2026-11-30/reports/135849-968031-math-gold-batch02.md).

GIT-01 kiểm lại PRkhôngkhớp giảđịnhOPEN;metadata đãđọc:state=MERGED,head=46f2f0c,base=main. Giữbằngchứng,không lặptạo/push/merge;đangđốichiếu trạngtháithựctếtrướcbàngiao.

GIT-01 checkpoint cuối:GitHub xác nhận PR#3 MERGED lúc`2026-11-30T14:04:45+07:00`,mergecommit`4510619`,headvẫn`46f2f0c`. Phiênnày không thực hiện lệnhmerge;batch02vẫnlocal,chưacommit/push. Đây làthayđổitrạngtháitừlúc tạoOPEN,khônglặptạoPR.

## Checkpoint DATA-05 batch03 đã đóng (lịch sử)

- [x] Coverage28 mới không trùng56ID trước;seed2026113007offset2,7/level4/topic,splitinput9/9/10;27goldconfirmed/1unresolved.
- [x] Quarantine627 giữgold92;fixexplanation842 chỉ sửa dấu miền,gold54 giữ nguyên. 5findings/5ID không phải5goldsai.
- [x] Targetedreplacement13 được dịch/giải trướcgold và xác nhận riêng;901translationimport,900selected,225mỗi level.
- [x] Version`142549-300382-math-gold-batch03`verifyPASS,2.996câu,selectedMATH84/816,allselected178/2818;1IDra/1vào,1explanationđổi,37IDchungđổisplit;group leakage0.
- [x] Registry220,prefix191giữbyte;Notebook08 cleanRunAll19,854giây/0lỗi,visualQA PASS;28+1computationchecksPASS. Reuse354testbatch02vìcode/testhashgiữ nguyên.
- [x] Kiểm bàn giao batch03 PASS:188/189baselinegiữhash,registry220/prefix191,two-bundlehash/link/Git/read-backđạt. [Evidence](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/handoff-checks.json).

DATA-05/tuần1vẫnPARTIAL;review độc lập chưa có. Tiếp tục local,giữcácđổi batch02,khôngstage/commit/push/merge. [Plan](../plans/math-gold-review-batch03.md) · [Report](../../2026-11-30/reports/142549-300382-math-gold-batch03.md).

Lịch sử kế hoạch strata (đã được thay bằng census, không còn việc phải làm):đã kiểm metadata versionmới,cả3cyclicoffset đều thiếu ít nhất1stratum. Batch03khôngbịchặn;batch04phảicólịchexplicit theotừnglevel/topic hoặc mởrộngsampler cótest trước chọnmẫu,khôngretrychỉđổiseed. [Bằng chứng](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/next-batch-split-availability.json).

## DATA-05 full-pass hiện hành

- [x] Rà đủ816/816 còn lại:812 giữ gold,3fixgold,1quarantine;11findings/11ID gồm7NOTE. Cộng84trước=900ID input đã rà;không lặp sampling.
- [x] Registry220→1036,prefix giữ byte;3goldfix cóID/revision/hash/before-after/evidence.
- [x] Version `145009-472695-math-gold-full-pass` nativeverify PASS,2.995/MATH899,0MATHpending;0IDthêm/1ra,0IDchungđổisplit/question/explanation/gold_raw;quota-1 báo rõ.
- [x] Notebook09 cleanRunAll9.471s/0lỗi,visualQA PASS;4exactissuechecks,203/204baseline hash giữ,chỉregistryappend.354testreuse,không phải pytest mới.
- [x] Bàn giao cuối PASS:537 local links/0broken,hash/prefix/Git/read-back đạt.

[Report](../../2026-11-30/reports/145009-472695-math-gold-full-pass.md) · [Plan](../plans/math-gold-full-pass.md) · [Checkpoint đã lưu](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/templates-checkpoints-before-consolidation.json). DATA-05 census DONE;follow-up/quota vàtuần1 PARTIAL. Chưa API/Ollama/inference/nhãn;chỉlocal.

DATA completion IN_PROGRESS:`153245-747204-data-task-completion`;người dùng giao nốt các task DATA. Bổ sung1 MATH,sửa/đóng mọi hồ sơ followup,QA mở rộng/build/notebook. Không tự nhận reviewer độc lập. [Plan](../plans/data-completion.md).

DATA completion checkpoint:19hồ sơ đã có disposition (7fix,4exclude giữraw,8caveat);phát hiện thêm hệsốdiscriminant3→6ở763,đãsửa cùngsignnote. Replacement210 giải/dịchtrướcgold=2khớp,nativebundleaccept. Registry1036→1037,supersede11cótraceriêng;pin120VNQA mới40/source,0đãrà. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion.

VN QA checkpoint:40/120đãrà,cohort mới40/source;sourcegold kếtquảtrongdata/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-reviews-000.jsonl,không phải reviewer độc lập.

VN QA checkpoint:80/120đãrà,cohort mới40/source;sourcegold kếtquảtrongdata/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-reviews-040.jsonl,không phải reviewer độc lập.

VN QA checkpoint:120/120đãrà,cohort mới40/source;sourcegold kếtquảtrongdata/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-reviews-080.jsonl,không phải reviewer độc lập.

DATA completion:120/120 VN đã rà,106accept/3note/7fix/4exclude;thêmgate solution_trace_in_question(GSM),7regressiontests,100adapter/qualitytestPASS0.79s. Scanraw2tracerows,1selected;chưabuildbảncuối,chờreplacementVN4câu. Sourcegoldkhôngtựcoilàreviewđộclập.

DATA completion integration:120VNreviewgiữcohortriêng,14findings/14ID(7fix/4exclude/3note),0đổigold. Whole-selectedlanguagescanthêm2VGanswer-as-question→exclude;6VNselectedcầnbù. VNH2022_44khôiphụcdấutrừtừcôngthứchiệnrõtronglờigiảinguồnvàsửa2dòngđạisố,VNH2019_36sửađóngbiênCđúngm≤-3/4. Registry1159;chờpreflight/replacement/build. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/vn-review-summary.json.

NativepreflightPASS:giữ2989/2995inputIDs,6VNexcluded,thêmMATH210vàpin6VNreplacementchưarà;gate2rawtrace(327excluded,4722quarantine). Chưaxuấtversioncuốitrướckhireview6câu. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/preflight.json.

Fullsuite thựcchạyPASS361tests/2.96s,saucoregate+7regressioncases. Khôngreuse354nhưlượtmới. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/tests-full.json.

Replacementreview6:4accept,1fixgold2690(10→12,1/7phầncònlại14),1reject4033vìkèmlờigiải. Whole-poolprosescan31rawrows,1inputselected4359→exclude;gateproseđãbổsung,chờtestmới. Pin2replacementVGtiếp theo cùngranking,khôngchọnđộdễ;registry1166. Chưabuildrelease.

DATA completion replacementđãchốt:8VNcandidateđãrà,7accepted(1goldfix2690,1explanationwording4128),1reject4033;2additional4128/5334goldkhớp. Registry1168;105adapter/qualitytestsPASS0.75s với12regressioncasesmới. Chuẩnbịfinalbuild2996/MATH900vàkiểmtoànbộrelease.

DATA finalbuild/verifyPASS:`153245-747204-data-task-completion`,2996câu/MATH900(225mỗilevel),900reviewed/0pending. Giữ2988inputIDs,7ra/8vào,0commongold/split changes;14commoncontentchanges,1goldfixởreplacement2690. HaiGSMgateskhôngcòntrongselected. Registry1168;chờNotebook10/QA/report.

DATA buildchốtPASS2996câu,quotaMATH900đủ(225/level),0MATHpending;7inputra/8mẫumớivào,0commonsplitchanges. 366testsPASS2.90s(12regressionmới). Chuẩnbịpacketreviewđộclập2996IDtáchquestions/referencecóhash;chưareviewerđộclậpđượcrun. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/independent-review-packet/manifest.json.

DATA-02 independentassistantreviewđãđượcuserchophép;3math_reviewerread-onlykhácngữcảnhđangchạyfullVN2096rows. CheckpointVG250/1000,ViMathQA300/900,VNH60/196;tạmWARNcógold/content/OCRfindingschờparentđốichiếu,khôngsuyratoànbộđãsạch. ChưađổidatasetV1. Evidence:data/processed/audits/2026-11-30/153245-747204-data-task-completion/subagent-jobs.json vàindependent-review-progress.json.

Independentvimathqacheckpoint:525/900,lưu10findingscóhash/spanởdata/processed/audits/2026-11-30/153245-747204-data-task-completion/independent-findings/vimathqa-01.json;parentchưatíchhợp,spanvalidationlỗi0.V1giữimmutable.

## Checkpoint DATA release hiện hành

`153245-747204-data-task-completion`:2.996 câu,4 nguồn;MATH900 (225/level),split2.008/493/495;7 input ID ra/8 vào;common split change0;dataset SHA `8ab2dccc191dd214ec3ddf2104633f5d7198e2d9bfedaf7a3117b7eec550f5c4`. Native verify PASS và366 tests PASS (artifact đã lưu;không chạy lại trong checkpoint prose này). DATA-04 quota DONE;DATA-02 review độc lập chưa chốt. Xem [status report](../../2026-11-30/reports/201211-385132-data-review-status-check.md) và [next work](../next-steps.md).

DATA-02-IR resume checkpoint:ViGSM8K140/1000,ViMathQA201/900,VNHSGE70/196;32 provisional findings pending adjudication;ID/hash findings đã khớp packet. 8 targeted MATH chưa định danh;V1 giữ nguyên. [Report](../../2026-11-30/reports/211645-899095-data-review-checkpoint.md) · [coverage/finding artifacts](../../../data/processed/audits/2026-11-30/211645-899095-data-review-checkpoint/).

## Checkpoint 091212-965650-data-review-continuation (đã đóng)

- [x] Rà VNHSGE71–196: 126 câu mới, 124 reference matches/2 đề lỗi ký hiệu, 6 findings. Coverage 196/196 kết hợp trợ lý các phiên, 1 context-aware mới.
- [x] Adjudicate 40 ID: 32 findings cũ + 6 mới + 2 prior candidates explanation-only; đề xuất 29 fix/8 quarantine/3 caveat, gồm 5 gold changes. Native preview40 PASS, raw/split/group giữ nguyên.
- [x] 366 tests thực chạy PASS/2,85 giây; 15 protected hashes và 537 coverage ID/hash PASS.
- [ ] DATA-02 toàn VN: 537/2.096, còn 1.559; 8 targeted MATH chưa có ID. Registry/V1 không đổi; V2/Notebook10/final DATA report chưa hoàn tất.

Tuần1 vẫn PARTIAL, tuần2 không đổi. [Report](../../2026-12-01/reports/091212-965650-data-review-continuation.md) · [Task](../next-steps.md). Các checkpoint cũ phía trên là lịch sử đợt trước.

## Checkpoint hiện hành 092835-622446-vn-review-continuation

- [x] Thêm299 review:VG141–340 vàVM201–300, bỏ qua row273 đã rà;284 reference matches/15 mismatch hoặc unresolved. Coverage836/2096.
- [x] Đối soát41 candidates:38 findings/3 dismissed;23 fix/10 quarantine/5 caveat đề xuất,3 gold changes. Tổng81 ID không trùng, native preview81 PASS.
- [x] Sửa figure/prose gates,13 regression cases; scan24.753 rows thêm7 matches/5 selected. Targeted118 PASS/full379 PASS2,74 giây;44 protected hashes giữ nguyên.
- [ ] Review còn1.260 VN,8 targeted MATH thiếu ID; registry/V1 chưa đổi,V2/Notebook10/final DATA report chưa hoàn tất.

Tuần1 vẫn PARTIAL, tuần2 không đổi. [Report](../../2026-12-01/reports/092835-622446-vn-review-continuation.md) · [Task](../next-steps.md).


## Nhật ký checkpoint trước (lịch sử)

Các số coverage/trạng thái ở phần này là mốc cũ; dùng checkpoint hiện hành và task board ở đầu tài liệu để tiếp tục.

<!-- VN-REVIEW-100014-686231-vn-review-batch-next -->
DATA-02-IR IN_PROGRESS `100014-686231-vn-review-batch-next`: phạm vi ViGSM8K341–540 và ViMathQA301–500 (400ID dự kiến),questions-first/lưu hash trước reference. Kếthừa836coverage và81dispositions;V1/registry chưađổi. Core/testhash khớp lượt379PASS trước,không báolượtpytestmới. Tuần2 khôngđổi. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/session.json`.

Data-integrity checkpoint `100014-686231-vn-review-batch-next`: phát hiện batch rows741–760 ghép nhầm đáp án/ID. Dừng dùng kết quả đó;20rows giữ cờ context-aware, không tính questions-first/blind coverage. Lần audit phụ trợ đầu tiên không chạy vì `python` không có trong PATH; đã chuyển sang venv, không có thao tác nào bị thực hiện ở lần lỗi. Bằng chứng:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/context-audit-shell-failure.json`. V1/registry không đổi.

Review-integrity correction `100014-686231-vn-review-batch-next`:rows741–760,20rows mispaired đãđược giữ bảncũ và thay ledger hiệnhành bằngID/hash/question đúng. Do reference đãtruycập trước phát hiện,lần rà lại này context-aware,không tính blind/questions-first. Coverage unique không đổi1246;matches/flags cập nhật theo ledger mới. Trace:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-741-760.jsonl`;superseded ledger:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/reviews-superseded-before-correction.jsonl`. V1/registry khôngđổi.

Integrity correction rows691–730/750: post-reference arithmetic/answer-entry errors corrected by ID/hash; `data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-691-730-and-750.jsonl`. Affected records context-aware. Earlier mispaired rows741–760 and correction retained separately. Coverage IDs remain1256 unique; V1/registry unchanged.

Review integrity updates: all rows741–760 are post-reference context-aware;33 additional exact-ID answer/arithmetic corrections across691–730/750 saved in trace. Superseded ledger preserved. Blind/questions-first remains separate from corrected review count. Current coverage ledger unique IDs1256; current match count recomputed. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-691-730-and-750.jsonl`,`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-741-760.jsonl`.

Post-reference reconciliation checkpoint: current ledger has420 unique review IDs, including10 rows731–740 backfilled blind and20 rows741–760 corrected context-aware; previous answer-entry mismatches were preserved separately. Additional exact-ID review corrections are in `data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-correction-trace-all-candidates.jsonl`. Coverage remains1256. Counts updated in review-summary.json. V1/registry unchanged.

<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-BEGIN -->
**Checkpoint IN_PROGRESS `100014-686231-vn-review-batch-next`:** thêm 580 review questions-first;495 reference matches/85 mismatch hoặc unresolved. CoverageVN **1416/2096**:ViGSM8K920/1000,ViMathQA300/900,VNHSGE196/196. Còn680VN;findings mới đang đối soát,không suy mismatch thành gold sai. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/reviews.jsonl`,`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/review-summary.json`. Trợ lýcoordinator,không reviewerđộc lập/human mới;V1/registry và81adjudications trước không đổi;tuần2 không đổi.
<!-- VN-CHECKPOINT-100014-686231-vn-review-batch-next-END -->

Correction helper FAIL before writes: expected40 but exact batch contains39IDs. No ledger/V1/registry changed. Evidence:`data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next/correction-911-950-assertion-failure.json`.

Checkpoint `100014-686231-vn-review-batch-next`: ledger hiện tại580 ID,coverage1416;39 corrections911–950 và20 misalignment741–760 đều context-aware,trace đãlưu. Current matches495,mismatch/unresolved85. V1/registry vàprior81 dispositions không đổi.


Latest checkpoint `100014-686231-vn-review-batch-next`: coverage VN1416/2096 (VG920/1000, VM300/900, VNH196/196), còn680; run ledger580 rows,495 reference matches/85 mismatch-unresolved. Rows741–760 đãcorrected sau misalignment (20 context-aware), rows911–950 có39 post-reference corrections; traces ở `../../data/processed/audits/2026-12-01/100014-686231-vn-review-batch-next`. Prior81 dispositions/V1/registry giữ nguyên. Bước tiếp: ViGSM8K row921 và ViMathQA row301.

Checkpoint `111236-621759-vn-review-microbatch`: scope corrected from planned VG921–930 to actual uncovered VG791–810 + VM301–310. Blind micro-batch30 rows:29 matches,1 assistant arithmetic mismatch;post-reference correction trace saved. Coverage now1446/2096 (VG940/1000,VM310/900,VNH196/196),remaining650. V1/registry/prior81 unchanged. Evidence:`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/review-summary.json`,`data/processed/audits/2026-12-01/111236-621759-vn-review-microbatch/coverage-index.jsonl`.
