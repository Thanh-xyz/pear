# Nhiệm vụ hiện hành

**23/12/2026 13:54 — VIỆC TIẾP THEO (cập nhật):** (1) Lập proof Free Groq mới qua Chrome **trước 22:56 hôm nay** rồi chạy tiếp cascade. (2) Mở khoá pilot API: chạy `scripts/live_chain_pilot.py` và `scripts/live_cache_paraphrase_pairs.py --confirm-live-train` khi cascade xong hoặc khi có khóa nhà cung cấp riêng (khi đó sửa ràng buộc nhà cung cấp trong script, đánh giá lại). (3) Chọn hướng Kaggle (bundle v2: 724 nhãn train, 0 val/test). (4) Phát hiện cần cân nhắc cho báo cáo: router local yếu (AUC ≈0,64–0,67 trên train-CV), đặc trưng thủ công không giúp; nhiều nhãn hơn vẫn cải thiện AUC. (5) Duyệt `unknown_review`, áp `adjudicate-v1`. (6) Báo cáo/slide còn nhiều PENDING; dùng `scripts/export_report_results.py` để xuất `report/results/`.

**23/12/2026 10:42 — VIỆC TIẾP THEO (offline đã cạn, phần còn lại cần người/nhãn/API):** (1) **Trước 22:56 hôm nay** lập proof Free Groq mới qua Chrome, rồi chạy tiếp cascade với `--proof/--proof-sha` mới. (2) Chọn hướng nhãn val: chờ ≥ 6 ngày với 100 req/24h, nâng gói Groq khi nút Developer mở lại, hoặc đổi nhà cung cấp (cần duyệt). (3) Chọn hướng Kaggle: chạy chẩn đoán với bundle v2 (724 nhãn train, `SMOKE_TEST=True`) hoặc chờ nhãn val rồi chạy PhoBERT thật. (4) Duyệt `unknown_review` và quyết định áp `adjudicate-v1`. (5) Viết báo cáo/slide: còn 112 chỗ PENDING/TODO, chưa có `report/results/`. (6) Mở PR thứ hai cho các thay đổi sau PR #15 (đợt sửa FIX, ghi templates) khi người dùng yêu cầu. (7) Chỉ chạy lại autopilot khi có hướng việc mới đóng được ô checklist.

**23/12/2026 08:40 — VIỆC TIẾP THEO:** (a) **Trước 22:56 23/12** lập proof Free Groq mới qua Chrome rồi chạy tiếp cascade với `--proof/--proof-sha` mới (script `cascade_loop2.sh` dùng proof cũ). (b) Quyết định hướng nhãn: chờ cascade ra đủ nhãn val (Kaggle PhoBERT thật + benchmark) hoặc nâng gói Groq/đổi nhà cung cấp (cần người dùng duyệt; Groq báo nâng gói Developer tạm không khả dụng). (c) Kaggle: nếu muốn chạy chẩn đoán sớm với 724 nhãn train (`SMOKE_TEST=True`, fold 0) thì tải bundle v2 lên dataset `nlp-math-router` bản mới — cần người dùng chọn. (d) Xử lý 117 FIX: ưu tiên nhóm liên quan ô checklist chưa đóng (notebook cần lưu output, README command inventory lỗi fingerprint theo AP5005); chỉ giao khi có lợi cho checklist. (e) Ô PARTIAL của tuần 4–8 (xem `artifacts/AP5001..AP5005/`) là việc offline có thể giao worker tiếp theo; ô LIVE cần nhãn/API/Kaggle/video. (f) Duyệt các slot `unknown_review` và quyết định áp `adjudicate-v1`. Chưa commit/push thay đổi mới.

**23/12/2026 07:52 — VIỆC TIẾP THEO sau khi autopilot dừng:** (1) **Trước 22:56 hôm nay (23/12)** lập proof Free Groq mới qua Chrome (xem `data/processed/audits/2026-12-22/cascade-collection/free-plan-20261222.json`), rồi để vòng bọc cascade chạy tiếp (script `cascade_loop2.sh` dùng proof cũ; khi proof mới có phải đổi `--proof/--proof-sha` và chạy tag mới). (2) Phân xử các task bị chặn có kết quả dùng được bằng review độc lập, ưu tiên nhóm liên quan checklist tuần 4–7; chỉ tick ô khi có bằng chứng chạy thật. (3) Việc thật sự đẩy tuần 4–8: nhãn val/test (cascade + duyệt `unknown_review`), áp `adjudicate-v1` (cần duyệt), Kaggle R4 PhoBERT, benchmark/ablation thật, README/Run All/báo cáo/slide. (4) Chỉ khởi động lại autopilot (xoá `STOP` trong run dir) nếu có hướng việc đóng ô checklist; hiện tại hạn chế lập thêm task offline vì giá trị giảm dần. Chưa commit/push.

**22/12/2026 23:10 — VIỆC TIẾP THEO (chạy xuyên đêm, không cần hỏi):** (a) Autopilot + watchdog tự chạy; mỗi vài giờ đọc `data/processed/autopilot/20261222-sol2/autopilot.log`, cập nhật bảng hợp nhất bằng script coordinator, tick ô checklist chỉ khi có kết quả chạy thật + review. (b) Cascade: xem `run-loop.status`/`run-d22*.json`; **trước 22:56 ngày 23/12 phải lập proof Free mới qua Chrome** (xem proof ở `…/cascade-collection/free-plan-20261222.json`) rồi chạy tag mới; khi `pending`=0 thì dừng và chạy rà `unknown_review` (nhãn cần người duyệt). (c) Việc còn mở cần quyết định: áp nhãn `adjudicate-v1`; xử lý nhóm task `blocked` còn lại (42, nhiều task đã có kết quả tốt nhưng chưa đủ review); lấy output Kaggle R4 khi có nhãn. Chưa commit/push.

**22/12/2026 10:55 — CASCADE `d22` TẠM DỪNG THEO YÊU CẦU NGƯỜI DÙNG:** đã dừng PID 68715 khi không có attempt đang gửi; không có slot `uncertain`. Lần đếm gần nhất theo split (10:54): val 413 xong/80 `unknown`; test 76 xong/409 còn/9 `unknown`. Chỉ chạy lại khi người dùng yêu cầu: cần proof Free còn dưới 24 giờ (proof hiện tại hết khoảng 22:38 ngày 22/12) và `--tag` mới. Nhãn `adjudicate-v1` chưa áp. Chưa commit.

**22/12/2026 10:29 — CASCADE `d22` HẾT HẠN MỨC GROQ, ĐANG CHỜ:** HTTP 429, `retry-after` 864 s (khoảng 1 request/14,4 phút), tiến trình PID 68715 tự chờ rồi chạy tiếp. Test: 74 xong, 9 `unknown`, 411 còn; val: 413 xong, 80 `unknown`. Slot: complete 774, skipped 703, pending 1.233, unknown_review 250, deferred 1. Proof Free hết hạn khoảng 22:38; `MAX_COOLDOWNS=60` cũng sẽ dừng driver nếu chờ đủ 60 lần. Chưa tick checklist.

**22/12/2026 ~10:15 — LUẬT CHẤM LƯỢT HAI `adjudicate-v1` (chưa áp):** `src/answer_adjudicate.py` + `tests/test_answer_adjudicate.py` (26 pass), offline, không nằm trong `runtime_pins`, không đụng ledger. Trên 80 `unknown` val: đúng 14 (11 local, 3 flash), sai 18 (local), chưa quyết 48; không mâu thuẫn với đề xuất chấm tay (21 câu, trong đó 7 câu luật không quyết). Kết quả `not_reviewed`: `data/processed/audits/2026-12-22/cascade-collection/val-unknown-adjudicate-v1.jsonl`. Luật viết sau khi đã xem lỗi của val (chưa kiểm độc lập); áp cho test phải giữ nguyên luật. Cascade 10:09: complete 748, pending 1.283, skipped 683, unknown_review 245, không `uncertain`. Chưa tick checklist.

**22/12/2026 ~09:50 — RÀ 80 `unknown` VAL (chỉ đọc, chưa đổi nhãn):** 68 ở local, 12 ở flash; 8 response flash không có nội dung. Coordinator đọc gold/đáp án trích: 21 câu trông trả lời đúng nhưng `strict-output-v3` từ chối (17 local, 4 flash); 59 câu còn lại chưa kết luận (nhiều câu trông sai). Đề xuất, `not_reviewed`: `data/processed/audits/2026-12-22/cascade-collection/val-unknown-review.jsonl`. **Không sửa `src/answer_extract.py` khi job còn chạy** (file nằm trong `runtime_pins`); áp nhãn cần người dùng duyệt. Chưa tick checklist.

**22/12/2026 09:37 — CASCADE `d22`: VAL ĐÃ CHẠY HẾT LƯỢT:** val 493 = 413 xong + 80 `unknown`/defer (16%), không còn câu chờ; test 494 chưa câu nào xong. Slot: complete 657, skipped_cascade 595, pending 1.481, unknown_review 226, deferred 1. Groq còn 41/100 request; tiến trình PID 68715 vẫn chạy. Việc tiếp: rà nhóm `unknown` của val (không tốn quota). Chưa tick checklist.

**22/12/2026 09:03 — CASCADE `d22` VẪN CHẠY:** val xong 348/493, còn 76, `unknown`/defer 69; test 494 chưa bắt đầu. Slot: complete 555, skipped_cascade 500, pending 1.709, unknown_review 195, deferred 1, không có `uncertain`. Groq còn 74/100 request. Chưa tick checklist.

**22/12/2026 ~08:50 — CASCADE ĐANG CHẠY NỀN (người dùng duyệt):** đã apply defer `math-geometry-520/flash` (`APPLIED_DEFERRED_NO_REQUEUE`; sao lưu `data/processed/audits/2026-12-22/cascade-collection/ledger-before-defer.sqlite`), rồi chạy `scripts.run_cascade` tag `d22` (PID 68715, `run-d22.json`/`.out` cùng thư mục). Sau ~11 phút: complete 485→521, skipped_cascade 446→477, unknown_review 174→189, pending 1.855→1.772, không có `uncertain`; Groq còn 88/100 request trong cửa sổ hiện tại. Proof Free hết hạn khoảng 22:38 ngày 22/12, sau đó tiến trình sẽ dừng và cần proof mới. Chưa tick checklist.

**22/12/2026 ~08:45 — CASCADE: ĐÃ CHUẨN BỊ GỠ SLOT `uncertain`, CHỜ NGƯỜI DÙNG DUYỆT APPLY:** (1) Đính chính mục 00:10: slot `math-geometry-520/flash` **có** bản ghi HTTP generation (http_id 924, không status/transport body), không phải "chưa có bản ghi". (2) Gọi lại flash 1 lần ngoài ledger (tốn 1 request Groq): không lỗi transport, 3,7 s, `finish=incomplete`, rỗng → lỗi tối 21/12 được coi là tạm thời, nguyên nhân gốc vẫn chưa biết. (3) Code: defer nhận thêm lý do `cascade_error`; cascade/`pending_ids` bỏ qua ID đã defer (không gửi lại); CLI defer có `--registry`; 128 test cascade/ledger pass, `git diff --check` sạch. (4) Đề xuất defer (chưa áp dụng): `data/processed/audits/2026-12-22/cascade-collection/defer-math-geometry-520.json`, sha256 `09466da9…`. (5) Đếm theo split: val 307 xong / 125 còn / 61 `unknown_review` (52 không chấm được ở local, 9 ở flash); test 494 chưa chạy. (6) BGE-M3: 2995×1024, ID duy nhất, norm 1,0, phủ đủ 987 ID held-out, bản ở `data/processed/` trùng hash. (7) Thêm cell `HF_TOKEN` vào `notebooks/kaggle_train_phobert_template.ipynb` (84 test liên quan pass, chưa chạy lại trên Kaggle). Proof Free hiện tại hết hạn khoảng 22:38 ngày 22/12. Chưa tick checklist. Report: `docs/2026-12-22/reports/0845-cascade-unblock-prep.md`.

**22/12/2026 ~00:10 — CASCADE GROQ NỀN: ĐÃ ĐĂNG NHẬP, PROOF MỚI, NHƯNG LẦN CHẠY ĐẦU DỪNG VÌ 1 SLOT `uncertain`:** đăng nhập Groq qua Chrome (người dùng chọn tài khoản Google; không nhập mật khẩu), thấy Free $0 'Current Plan', Personal/Default Project → proof mới `data/processed/audits/2026-12-21/cascade-collection/free-plan-20261221.json` (sha256 `06585f8b…`, `validate_free_evidence` OK, key Groq còn hợp lệ: GET /models = 200). `run_cascade.py` tag `d21` (log `…/run-d21.out`): ID `math-geometry-520` xong tầng local (qwen2.5:3b, sai) rồi **attempt flash bị `cascade_error` trước khi có bản ghi HTTP nào** (slot `math-geometry-520/flash` = `uncertain`) → ledger chặn `unresolved_attempts_require_reconciliation`; driver dừng sau 3 lần. Số slot lúc dừng: complete 485, pending 1.855, skipped_cascade 446, unknown_review 174, uncertain 1. Client flash/fingerprint khớp contract; lỗi gốc chưa xác định (traceback không được ghi). Không còn tiến trình chạy; không gọi Groq completion nào thành công. **Việc tiếp:** tái hiện lỗi flash (không đụng ledger), rồi reconcile slot `uncertain` bằng cơ chế `src/collection_recovery.py` — sửa ledger nên cần người dùng duyệt. Chưa tick checklist.

**21/12/2026 ~23:50 — CASCADE GROQ NỀN (phương án 2) BỊ CHẶN Ở PROOF:** (1) Job `resumable-labels-cascade-v1` chỉ chứa 987 ID held-out (val 493 + test 494, `scripts/prepare_cascade_job.py:45`) nên **không cần lọc ưu tiên val/test** — cả job đã là val/test. Ước tính cascade ~465 call cloud (plan §1) ≈ 4–5 ngày ở ~100 call/24h (chưa kiểm). (2) Proof Groq Free `free-plan-20261220.json` đã quá 24 giờ; mở lại console.groq.com/settings/billing/plans bằng Chrome của coordinator thì **chưa đăng nhập** (trang đòi login) nên không tạo được proof mới, chưa chạy `run_cascade.py`. Người dùng cần đăng nhập Groq trong Chrome (Claude in Chrome) rồi báo; coordinator ghi proof mới (org/project đọc từ trang) và chạy nền. Chưa gọi API live. Chưa tick checklist.

**21/12/2026 ~23:30 — PHƯƠNG ÁN GẮN NHÃN KHÔNG CẦN GROQ TRẢ PHÍ (coordinator, chưa chạy live):** nút thắt là nhãn val/test; cascade cloud bị quota Groq Free (~100 request/24h, còn ~1.928 slot pending). Tầng flash/pro được định nghĩa bằng model `openai/gpt-oss-20b` / `openai/gpt-oss-120b` (`configs/models.yaml`), nên **không đổi model** (đổi = đổi định nghĩa nhãn, cần người dùng duyệt). Đề xuất theo thứ tự: (1) ưu tiên chỉ ID thuộc val/test trước, train sau (cần đếm pending theo split — chưa đo); (2) cùng model, host khác: OpenRouter bản `:free` của gpt-oss-20b/120b (key có sẵn trong `.env`; hạn mức/ngày và độ khớp lượng tử hoá chưa kiểm — phải ghi provider vào provenance của nhãn); (3) vẫn dùng Groq nhưng chạy nền 24/7 để hết quota mỗi 24h là ~100 call, ưu tiên val/test; (4) KHÔNG dùng: nhiều tài khoản Groq (lách quota), Gemini/nemotron thay tầng (đổi nhãn). Chưa gọi API live nào trong đợt này. **Sự cố:** một lệnh kiểm key của tôi lỡ in giá trị 4 key (Gemini, Groq, OpenRouter, relay) ra phiên làm việc — khuyến nghị xoay (rotate) các key đó. Chưa tick checklist.

**21/12/2026 ~23:00 — KAGGLE PhoBERT smoke Version 3 PASS (115,3 s, T4 x2, output 540,11 MB):** `vinai/phobert-base-v2` tải được sau khi tài khoản HF được cấp quyền. `SMOKE_TEST=True`, **chỉ diagnostic, KHÔNG phải kết quả chính thức** (344 nhãn train, `label_format=unknown`, 0 nhãn val/test): chạy 1/5 fold (fold 0, 275 train / 69 val, 0 nhóm trùng), 2 epoch, val_loss 0,2345→0,2271; ROC-AUC fold 0 local 0,6382, flash 0,8806, pro null (quá ít mẫu âm). `pos_weight` [0,9366; 0,0148; 0,0148] vì nhãn flash/pro gần như toàn đúng (98,3%/98,8%) — số này không dùng để kết luận chất lượng router. Artifact: `oof_predictions_phobert.jsonl` (69 dòng, sha256 `1471b2e3…`), `phobert_router_fold0.pt` (sha256 `cea9c2db…`). **Chưa tải về repo** (checkpoint ~540 MB, diagnostic nên chưa cần); chưa sửa `notebooks/kaggle_train_phobert_template.ipynb` trong repo để có cell `HF_TOKEN`. PhoBERT thật (`SMOKE_TEST=False`) vẫn chờ nhãn val/test. Chưa tick checklist.

**21/12/2026 ~22:30 — KAGGLE PhoBERT smoke Version 2 FAILED (45,3 s, 0 B output):** token đã được nhận (lỗi đổi từ 401 sang **403 GatedRepoError**: "you are not in the authorized list" cho `vinai/phobert-base-v2`). Nguyên nhân: tài khoản HuggingFace của người dùng chưa được cấp quyền model. Việc người dùng làm: mở https://huggingface.co/vinai/phobert-base-v2 bằng đúng tài khoản tạo token, bấm yêu cầu/đồng ý truy cập, chờ duyệt, rồi báo để chạy lại (không cần sửa code). Chưa có checkpoint. Chưa tick checklist.

**21/12/2026 ~22:00 — KAGGLE PhoBERT smoke chạy lại (coordinator, qua Chrome):** Secret `HF_TOKEN` đã có và được bật cho notebook `nlp-train-phobert-smoke` (token không in/ghi vào repo). Notebook gốc không đọc secret nên đã thêm 1 code cell đầu trên Kaggle: nạp `HF_TOKEN` từ `UserSecretsClient` vào `os.environ` (chưa đồng bộ vào `notebooks/kaggle_train_phobert_template.ipynb` trong repo — việc còn dở). Đã Save & Run All (Commit) = Version 2; sau 12 phút vẫn **Queued** (chờ GPU T4 x2), chưa có kết quả. Việc tiếp: kiểm log/output Version 2, nếu pass thì tải `phobert_router`, nếu vẫn 401 thì kiểm quyền truy cập model trên HF. Chưa tick checklist.

**21/12/2026 21:25 — KAGGLE LẤY OUTPUT (coordinator, qua Chrome):** (1) `nlp-encode-bge-m3` Version 1 **COMPLETE** (T4, encode 58,24 s; GPU 1 câu p50 20,75 ms, CPU p50 309,6 ms): đã tải về `data/processed/kaggle-outputs/2026-12-21/bge-m3/` gồm `emb_bge-m3.npy` (2995×1024 float32, 12.267.648 B), `emb_bge-m3_ids.json` (2995 ID), `emb_manifest.json`; **sha256 npy `f551a9da…` và ids `4ff5ff22…` khớp manifest** (ids/manifest ghi lại từ nội dung trang vì Chrome mở JSON thành tab, byte khớp 88.269/984). Chưa kiểm số ID duy nhất/norm (môi trường thiếu numpy) và chưa nối vào R3. (2) `nlp-train-phobert-smoke` Version 1 **FAILED sau 55,8 s**, 0 B output: `AutoModel/Tokenizer` tải `vinai/phobert-base-v2` bị HuggingFace trả **401 GatedRepoError** (cần token HF/quyền truy cập; Kaggle Internet đang on). Train đọc được 344 dòng/335 nhóm, 5 fold không rò nhóm. **Chưa có checkpoint PhoBERT.** Việc người dùng phải làm: thêm HF token vào Kaggle Secrets (tôi không nhập secret) hoặc attach model PhoBERT làm dataset/Kaggle Model, rồi chạy lại smoke. Chưa tick checklist nào.

**21/12/2026 (đêm 20→21) — KAGGLE (coordinator, qua Chrome, tài khoản người dùng):** dùng lại dataset private `nlp-math-router` (3 file JSON, 405 kB, khớp bundle 10/12; không tạo dataset trùng). Nhập và chạy nền 2 notebook, GPU T4 x2, Internet on, kiểu Save & Run All (Commit): `nlp-encode-bge-m3` (BGE-M3, 2.995 câu, không dùng nhãn) và `nlp-train-phobert-smoke` (PhoBERT, `SMOKE_TEST=True`, chỉ 344 nhãn train diagnostic, 0 nhãn val/test nên KHÔNG phải kết quả chính thức). Cả hai Version 1 đang Queued lúc ghi. Việc tiếp: mở trang Code trên Kaggle lấy output (`emb_bge-m3.npy`, `emb_bge-m3_ids.json`, `emb_manifest.json`; checkpoint `phobert_router`), kiểm sha256 theo manifest trước khi đưa vào repo. PhoBERT thật (`SMOKE_TEST=False`) chờ nhãn val/test. Chưa tick checklist nào.

**20/12/2026 23:16 — WORKER (gpt-6.1-sol, medium):** AP007 PASS (6 phút 43 giây, lần chạy sau khi người dùng duyệt phương án (b)). Worker báo H5 pre-dispatch ĐÃ được sửa sẵn trong thay đổi local: `src/collection_ledger.py` (mtime 11:30 cùng ngày, trước AP007) nên worker không sửa thêm gì; lỗi trước generation ghi `not_sent` (dòng 349), lỗi sau generation vẫn `uncertain`. Tôi chạy lại `pytest tests/test_collection_ledger.py` = 46 passed, `git diff --check` sạch. Chưa xác định: các job (`v1`, `heldout-v1`, `cascade-v1`) có cần làm lại `runtime_pins` không, vì worker không đọc `plan.json` và cấu trúc pin tôi tra chưa khớp; không sửa pin/plan. Cascade cloud: 478 complete / 1.874 pending (bản code cũ đang chạy). Hàng đợi worker trống. Chưa tick checklist nào.

**20/12/2026 21:36 — WORKER (gpt-6.1-sol):** AP010 PASS (16 phút, lần 1): `eval/plots.py` có `compute_reliability_bins` (ECE/MCE/Brier, lọc cặp None/NaN) và `plot_reliability_diagram` (nhiều đường, backend Agg). Worker nêu hai file đã có thay đổi từ trước nên không tách được diff riêng của AP010. Tôi chạy lại `pytest tests/test_eval_plots.py` và `git diff --check` (kết quả trong báo cáo chat). Hàng đợi worker trống; AP007 (class B, file pin `src/collection_ledger.py`) chờ người dùng duyệt. Worker chuyển sang `model_reasoning_effort=medium` trong `scripts/relay_queue.py` cho lần chạy mới. Cascade cloud: 459 complete / 1.922 pending, vẫn bị quota Groq Free. Chưa tick checklist nào.

**20/12/2026 21:26 — WORKER (gpt-6.1-sol):** AP009 PASS ở lần chạy thứ 3 (lần 1 và 2 timeout relay, không sửa file nào): `scripts/run_cascade.py` đếm `rate_limit_cooldown` đúng (M1, dừng exit 2 khi vượt MAX_COOLDOWNS) và ghi log nguyên tử, sao lưu JSON hỏng thành `.corrupt.*` (L1). Tôi chạy lại `pytest tests/test_run_cascade.py tests/test_cascade_transport.py` và `git diff --check`; kết quả ghi trong báo cáo chat. Tiến trình cascade đang chạy dùng bản code cũ (đã nạp trước khi sửa). AP010 đang chạy. Cascade cloud: 457 complete / 1.925 pending, vẫn bị quota Groq Free. Chưa tick checklist nào.

**20/12/2026 17:55 — WORKER (gpt-6.1-sol):** T5 PASS (31 phút): `report/results/` không tồn tại nên không đối chiếu được số; còn 112 tag PENDING/TODO (draft 95, slides 17), checker FAIL; report `docs/2026-12-20/reports/T5-report-numbers-check.md`. AP019: `src/routers/cascade.py` có Cách A (self-consistency) và Cách B (verify), test phủ cả hai; worker không ghi kết quả vào `queue.jsonl` (hàng đợi bị dừng giữa chừng) nên coi là tự kiểm: `pytest tests/test_cascade_router.py tests/test_heldout_eval.py` = 37 passed, `git diff --check` sạch. AP020: `scripts/run_heldout_eval.py` đã có R1/R3/R7 và cột `router_latency_ms_p50`, `acc_at_30pct_b2_cost` (chưa xác định phần nào do worker, vì file đã có thay đổi từ trước); không chạy lại. Cascade cloud: 420 complete / 1.997 pending, vẫn bị quota Groq Free. Chưa tick checklist nào.

**20/12/2026 15:42 — WORKER (gpt-6.1-sol):** T4w4–T4w7 PASS (kiểm toán chỉ đọc checklist tuần 4–7, report ở `docs/2026-12-20/reports/T4w*-checklist-audit.md`; checklist KHÔNG sửa, chưa tick). Tổng worker báo (coordinator chưa kiểm từng ô): tuần 4 A0/B23/C1; tuần 5 A1/B18/C3; tuần 6 A1/B17/C2; tuần 7 A2/B16/C2 (số train532 chỉ diagnostic). AP022 PASS (`eval/cache_eval.py`: kiểm entry gốc cho TP paraphrase, đếm riêng `wrong_entry_hits`, khử trùng synthetic, ghi `require_same_numbers=True` trong tiêu đề latency + test); coordinator chạy lại `pytest tests/test_cache.py tests/test_cache_eval.py` = 10 passed, `git diff --check` sạch; chưa chạy CLI `--synthetic-demo`. AP019 đang chạy, AP020 chờ. Cascade cloud 15:40: 391 complete / 2066 pending (quota Groq Free 100 req/24h).
**20/12/2026 13:15 — T1 (coordinator tự làm), cascade chậm, T4 chia nhỏ:** (1) Cascade cloud chậm vì **giới hạn quota Groq Free**: header 429 ghi `x-ratelimit-limit-requests: 100`, `remaining: 0`, `reset: 24h`, `retry-after: 864 s`; driver ở trạng thái `rate_limit_cooldown` (chunk 29–30 chỉ xong 3 và 1 ID). Ledger 12:57: 366 complete / 2119 pending; 16 lần 429 trên 412 generation 200. Không xong trong ngày; để driver tự cooldown, không đổi guard. (2) Đối chiếu local-labels với tầng local cũ của `heldout-v1` (read-only, script ngoài repo): 45 ID giao nhau (không phải 70), 35 khớp correct, 0 lệch, 10 có unknown ở một phía; 40/45 cùng văn bản response. Chưa phải bước 4 đầy đủ (cloud). (3) T4 BLOCKED vì vượt 6 lệnh → chia T4w4–T4w7 (mỗi tuần một task), đang chạy tuần tự. Chưa tick checklist.
**20/12/2026 11:55 — WORKER gpt-6.1-sol (relay duduplus, 1 worker tuần tự):** T3 PASS (kiểm toán chỉ đọc tuần 8, `docs/2026-12-20/reports/T3-week8-readiness-audit.md`, 3520 s): chưa có PDF/pptx/mp4, `report/results/` trống, nhiều notebook có code cell thiếu output; chưa kiểm chất lượng nội dung. T2 PASS (AP023, WARN tách riêng trong `src/worker_brief.py` + test; coordinator chạy lại `pytest -k worker_brief` = 33 passed, `git diff --check` sạch). T1 BLOCKED lần 2 (đối chiếu local-labels với nhãn 3-slot cũ: replay chỉ xử lý ID đủ 3 slot, snapshot JSONL có dòng quá dài; chưa có số liệu khớp/lệch). T4 (kiểm toán checklist tuần 4–7) đang chạy. Cascade cloud: 272 complete / 2344 pending lúc 11:54.
**20/12/2026 10:50 — CASCADE CLOUD CHẠY LIVE (người dùng xác nhận Free + cho chạy, giới hạn không OOM):** proof `free-plan-20261220.json` (sha `7200dac2…`; validator đòi org/project nên đã đọc Personal/Default Project từ console). Chunk thử `live16b-0001`: 8 ID, 4,5 phút, **0 lỗi 429**; ledger cascade-v1: complete 77, pending 2.799, skipped_cascade 74, unknown_review 11 (150 HTTP). Đang chạy nền `run_cascade.py --start 2 --count 200 --ram-mib 6144` → log `data/processed/audits/2026-12-20/cascade-collection/run-full.out`. Ước tính ~1,8 ID/phút → ~8 giờ cho ~917 ID còn lại (chưa chắc, dừng sớm nếu gặp 429/TPD). **Chưa làm:** bước 4 đối chiếu, export nhãn cascade, eval.

**20/12/2026 — PROOF GROQ FREE MỚI:** quan sát Chrome đăng nhập (Browser 1) tại console.groq.com/settings/billing/plans: Free $0 'Current Plan', Developer 'temporarily unavailable'; người dùng xác nhận Free. Ghi `data/processed/audits/2026-12-20/cascade-collection/free-plan-20261220.json` (org/project/quota = null, chưa quan sát). **Chưa chạy cascade cloud** — chờ người dùng đồng ý chạy live. Worker `gpt-6.1-sol` (`scripts/relay_queue.py`, 1 worker): T1 BLOCKED (brief sai job, đã sửa, xếp chạy lại), T3/T2 đang chạy.

**20/12/2026 10:25 — BENCH RELAY MODEL (key trong `~/.codex/config.toml`, provider `api.duduplus.cv`, key không in/ghi):** 21 model trong catalog; `scripts/bench_relay_models.py` (3 câu ngắn không dữ liệu dự án; kết quả `data/processed/audits/2026-12-20/model-bench/`). **Chỉ họ GPT trả lời được:** `gpt-6.3-astra` 3/3 đúng, trung vị 35,9 s; `gpt-5.6-sol` 3/3, 66 s; các GPT khác 1–2/3 vì 429/timeout, 31–88 s. **9 model non-GPT (deepseek/glm/kimi/minimax/qwen) đều HTTP 400/502**; body 400 = "đã đạt giới hạn đồng thời" (cả `/responses` và `/chat/completions`, kể cả chạy tuần tự) → **chưa kết luận được** chúng nhanh hay không; nghi key đang bị chiếm slot bởi `opencode serve`/Codex daemon chạy sẵn. **Chưa làm:** chưa giao worker nào chạy liên tục; chưa đo chất lượng trên bài toán thật.

**19/12/2026 23:20 — LOCAL-ONLY PASS XONG (không worker, RAM đỉnh ~13 GB):** 888 ID chạy lượt này trong 6.437 s (8 ID/phút), file `local-labels.jsonl` 943 dòng: 758 complete, 130 `unknown_review` (14,6%, đưa review, không gán nhãn 3), 0 lỗi, 362 đúng → tỉ lệ nhãn 0 = 0,4776 (trên 888 ID lượt này). Đã `ollama stop qwen2.5:3b`. `replay_cascade_check.py` (đọc snapshot 88 ID đủ slot): 76 assigned khớp 100%, 0 mismatch, 12 both_unknown; tiết kiệm ước tính 51,9% call (cloud 77,8%). **Chưa làm:** đối chiếu bước 4 đầy đủ trên 70 nhãn bằng cascade chạy cloud (chặn: proof Groq quá hạn); chưa viết report riêng cho lượt này; chưa kiểm chéo local-labels với 70 nhãn.

**19/12/2026 21:15 — CHẠY LẠI LOCAL-ONLY PASS (không worker, RAM ≤10 GB):** pass cũ đã dừng ở 55/943 dòng; relaunch resumable (PID `pgrep -f local_only_pass`, `RamGuard` 6144 MiB, ~20 s/ID → còn ~883 ID ≈ 5 giờ). RAM hệ thống dùng 8,7/23 GiB. `tests/test_collect_cascade.py` (untracked) **21 passed** → có thể `git add` để mở AP007/AP009/AP010. Chưa xong: đối chiếu 70 nhãn, cascade cloud (proof Groq hết hạn).

**18/12/2026 11:55 — HẾT QUOTA GEMINI, CHUYỂN SANG BƯỚC 1 CASCADE (local-only).** Autopilot `20261218-1119`: 13 done / 3 blocked / 1 waiting_approval / 3 `paused_quota`, tự resume khi quota reset **14:27 VN** (`07:27:34Z`). Đang chạy nền: `scripts/local_only_pass.py` (PID 283626) → `data/processed/audits/2026-12-18/cascade-local-pass/local-labels.jsonl`, 943 ID, ~15 s/ID. Việc tiếp: (1) chờ pass xong rồi đối chiếu 70 nhãn cũ (bước 4, phải khớp 100%); (2) `ollama stop qwen2.5:3b` khi xong để trả 2,2 GiB; (3) xử `tests/test_collect_cascade.py` untracked để mở AP007/AP009/AP010; (4) duyệt AP008; (5) xuất lại proof Groq billing mới nếu muốn chạy cascade cloud. Report: [cascade-local-pass](../2026-12-18/reports/115544-177356-cascade-local-pass.md).

**18/12/2026 11:20 — NHÓM A TỰ DUYỆT (người dùng quyết định):** từ nay chỉ cần `autopilot.py start --run-dir <run trống>`; planner tự lập queue, task A tự chạy, nhóm B (AP007/AP008 file pin) vẫn chờ `approve`. Còn chờ người dùng: chọn cách xử lý AP003 (giữ monkeypatch / skip có lý do / packet mới); thử DeepSeek trong OpenCode tự `start`.

<!-- AUTOPILOT-20261218-1119-BEGIN -->
**AUTOPILOT — CHECKPOINT 10, RUN `20261218-1119` (18/12/2026)** — 23/23 task qua cổng: **15 PASS, 3 BLOCKED vì phạm vi ghi, 5 FAILED hạ tầng** (`agy` lỗi, 0 token, không ghi file). [Report đợt](../2026-12-18/reports/112545-049947-autopilot-run.md) · [plan](plans/autopilot.md).

1. **AP021 PASS (review PASS)** — 7 call site kiểm `input_pins`+`runtime_pins` đã chuyển sang `verify_job_pins(ledger.plan, ledger.job_dir)` trong `src/collection_recovery.py` (2), `src/collection_cloud_defer.py` (2), `src/collection_local_recovery.py` (3); 3 test hồi quy; **77/77 passed**. **Việc tiếp:** chạy suite collection rộng hơn; cân nhắc nhánh `ALREADY_APPLIED` (`collection_local_recovery.py:238-244`) chưa kiểm pin trước khi trả (tồn tại từ trước, không phải hồi quy).
2. **AP018 PASS (review PASS)** — `src/routers/phobert.py` hỗ trợ `pytorch` (mặc định) / `pytorch_int8` / `onnx`, fail-closed, `benchmark_latency_ms` ghi `backend`; **65/65 passed** offline. **Việc tiếp:** đo latency CPU thật khi có checkpoint Kaggle/ONNX; thêm case dtype int64 của feed ONNX.
3. **AP017 PASS (review PASS)** — gỡ heuristic tự bỏ mẫu theo cột `label` trong `_row_tier_label` (`src/routers/threshold.py`), chỉ skip khi `skipped_cascade`/`None`/`NaN`; test mới giữ đủ 3 tầng; **11/11 passed**. **Việc tiếp:** `fit_calibration` chỉ trên `val` tách khỏi train của base router (tránh leakage); đo Brier/ECE + reliability diagram trên val thật.
4. **AP019/AP022/AP020/AP023/AP024 FAILED hạ tầng — việc chưa làm, không phải hồi quy** — `result=null`, `gate=null`, `review=null`, 0 token, không artifact: AP019 (w04, cascade Cách A/B), AP022 (w05, 3 rủi ro AP011 trong `eval/cache_eval.py`), AP023 (w08, tách verdict WARN trong `render_human_summary` của `scripts/worker_brief.py`), AP024 (w08, kiểm toán chỉ đọc readiness repo/notebook/file thừa tuần 8) lỗi `agy` `empty prompt` (2 attempt); AP020 (w04, `run_heldout_eval.py` R1/R3/R7 + tổng hợp val) `STALE` `authentication failed or timed out` (4 attempt). **Việc tiếp:** sau khi quota `agy` reset 14:27 VN, xếp lại 5 task này vào queue run mới; không cần sửa code.
5. **Còn chờ người dùng:** (a) AP009/AP010/AP007 (BLOCKED phạm vi ghi); (b) AP003 (monkeypatch `rglob`); (c) `approve` task class B (AP008); (d) `tests/test_collect_cascade.py` untracked.
6. **Chưa đo:** chi phí/task `unknown`; 3 task PASS trên đều offline, chưa có số liệu thật/GPU.
<!-- AUTOPILOT-20261218-1119-END -->

<!-- AUTOPILOT-20261218-1100-END (ckpt 2 đã gộp vào khối 1119; chi tiết: report `110256-138183-autopilot-run.md`) -->

**MỚI (18/12/2026 10:50) — AUTOPILOT `agy` SẴN SÀNG, CHƯA CHẠY QUEUE THẬT** ([plan](plans/autopilot.md) · [report](../2026-12-18/reports/105014-156519-autopilot-agy-design.md))
1. `R=data/processed/autopilot/<YYYYMMDD-HHMM>`; `.venv/bin/python scripts/autopilot.py plan --run-dir $R` (Neon-high scout, chỉ đọc) → **người dùng duyệt** `queue.proposed.jsonl` → `accept`.
2. Chạy thử có giới hạn: `start --run-dir $R --max-hours 2` → đo quota/task, kiểm checkpoint DeepSeek cập nhật templates đúng; chỉnh regex lỗi quota nếu cần.
3. Đạt thì `start` chạy đến hết quota (Gemini tuần còn ~37%, reset 23/12). Task class B (vd. H5, file pin) chờ `approve`.
4. Mục `agy` worker bên dưới (bước 2–4) **đã xong** bằng backend `agy` trong `worker_run.py`.

**MỚI (18/12/2026 09:56) — TUỲ CHỌN: DÙNG `agy` LÀM KÊNH WORKER THỨ BA** — `agy` headless đã kiểm live: exit 0, 12,5 s/turn, JSON schema đúng, sandbox không ghi file, cache 68%. Việc còn lại nếu người dùng muốn dùng thật, theo thứ tự:
1. ~~Smoke test `agy -p`~~ ✅ xong (`scripts/agy_smoke.py`, report `docs/2026-12-18/reports/095608-275289-agy-worker-smoke.md`).
2. **Chưa làm — cần quyết định:** `scripts/agy_worker.py` theo khuôn `worker_run.py` (`setsid`, `state.json` atomic, heartbeat, retry backoff qua `--conversation`, `result.json` để `worker_status.py --wait` đọc chung). Hoặc thêm `--backend agy|opencode` vào supervisor hiện có. Chưa có thì **không dùng `agy` tự động được**, chỉ gọi tay.
3. **Chưa kiểm:** `--conversation` resume (cần cho backoff), `--mode accept-edits` (quyền ghi + phạm vi), `--model`/`--effort` đo `thinking_tokens`, exit code khi cạn quota/429 (để phân loại `PROVIDER_DOWN`).
4. Nếu chốt dùng: cập nhật mục "Điều phối worker" trong `AGENTS.md` (hiện chỉ nói `opencode run`) + quy tắc một file một writer giữa hai kênh.

**HƯỚNG (b) ĐÃ CHỐT: DỒN SANG CASCADE. T17 CHẶN LIVE — CẦN EXPORT NHÃN RIÊNG (15/12/2026 14:45)**

**Đã xong:** job cascade thứ ba tồn tại (`data/responses/resumable-labels-cascade-v1`): **987 ID (493 val + 494 test, 0 train), 2.961 slot pending, 0 HTTP**, `collection_mode='cascade'`, registry riêng `data/processed/label-collection-cascade-registry.json`. Job 3-tier đã dừng sạch, giữ **88 ID đủ cả 3 tầng** làm bộ chuẩn đối chiếu miễn phí.

**Chặn hiện tại (T17: 1 BLOCKER + 3 HIGH) — CHƯA ĐƯỢC CHẠY LIVE:**
- **BLOCKER:** `export_collection` trả `label=null` khi dừng sớm (`src/labeling.py:228`), `run_heldout_eval.py:124-131` tính unknown → **phải có export cascade riêng**, đọc nhãn trực tiếp từ ledger cascade.
- **HIGH:** `src/answer_extract.py:353-418` trả `(None,None)` cho response rỗng/malformed; `collect_one` ghi `complete` rồi `next_tier` raise `ValueError` → **resume lặp lỗi vô hạn**. Phải xử lý unknown theo ID: lưu lý do, đưa review, không gọi tier tiếp, không gán nhãn 3.
- **HIGH:** 88 ID đủ slot **chưa chắc** đủ grade hợp lệ — phải replay tách riêng assigned / prefix-unknown / suffix-unknown.
- **HIGH (đã sửa trong plan):** train trên 987 heldout là leakage. Đúng: fit train 724 / chọn val 493 / test một lần.

**Bước tiếp theo thứ tự ưu tiên:**
1. ~~Export nhãn, `grade=None`, replay, fix 429, eval, driver, bằng chứng Free~~ ✅ xong (T20/T21/T23/T24 + Coordinator).
2. ~~**QA audit độc lập + sửa 6 lỗi**~~ ✅ **T27 → T28/T29/T30** — 1 BLOCKER + 5 HIGH đã áp, **66 passed**, pins 39/39.
3. **Quyết định H5** — `src/collection_ledger.py:383-394` ghi `uncertain` thay `not_sent` khi lỗi trước generation → khoá job. **File bị pin.** Hai lựa chọn: (a) chấp nhận rủi ro, chạy tiếp; (b) làm lại 13 runtime_pins để sửa. **Cần người dùng chọn.**
4. **Driver đang chạy** (PID 47341, từ 09:48) — 44 complete, 47 skipped, 3 unknown_review, 72 HTTP. Đích 20 ID đã vượt; đang cooldown đến **10:32:43**.
5. **Sau khi driver dừng**: export `labels-cascade.jsonl` → `eval_cascade.py` đo thật (giờ đã sửa M2, số liệu dùng được).
6. **Chạy toàn bộ 987 ID** nếu kết quả ổn. Ước tính ~1.400 call, cloud ~440.
7. **Val đủ 493** → eval; **test đủ 494** → `--mode test --confirm-test-once` một lần.
8. **T26 BLOCKED** — 3 xfail (M1×2 + H2) cần sửa `src/resumable_collection.py` (bị pin). Cùng nhóm quyết định với H5.

**Quy ước giao việc (cập nhật 15/12 18:47):** `scripts/worker_run.py launch …` rồi `scripts/worker_status.py --wait …` (xem `AGENTS.md`); **không dùng `worker_retry.sh` nữa**. Việc dở: T31–T33 (session trong `coord-tasks/worker-retry.log`) relaunch bằng `--session` khi Codex hết 503; thêm pytest cho `worker_run.py`. **Kiểm "Phạm vi ghi" trong brief** trước khi giao — mặc định theo role, không khớp file cần sửa thì worker trả patch. Worker qua `opencode run` ổn định hơn subagent (3/3 xong trong ~5 phút).

**Số liệu cascade đã kiểm chứng (T21, tự chạy lại):** 88 ID val, 265 slot complete, 264 raw response chấm lại, 0 grade lệch. 76/76 nhãn khớp. prefix-unknown 12 (9 thiếu grade local + 3 thiếu flash), suffix-unknown 0. Call 264→127 (-51,89%), cloud 176→39 (-77,84%). Snapshot `49baf93e…`, labels sha `2cf9f13a…`.

**Quy tắc mới:** job cascade dùng **registry riêng**, không dùng DEFAULT. `export_collection` **không dùng được** cho cascade. Job 3-tier **không chạy lại** — giữ làm bằng chứng đối chiếu.

**Ghi chú license (không phải việc phải làm):** `source-licenses.json` đã có: 2/4 nguồn MIT (1.900 dòng), 2/4 unknown (1.095 dòng: `vimathqa` 900 + `vnhsge` 195). Chỉ cần khi public repo/dataset. Paper chỉ cần 1 dòng: tên nguồn + revision + license.

**Ràng buộc phải nhớ:** job cũ **chỉ export**, không collect. Muốn thu thêm 1.154 train phải tạo job thứ ba `splits=('train',)`.

**RỦI RO THU TRÙNG: job cũ còn 493 val + 494 test pending (15/12/2026 11:35)** — Job cũ `resumable-labels-v1` **vẫn còn sống và vẫn collect được** (`verify_job_pins` PASS sau T7). Ledger cũ còn **6.422 slot pending**, trong đó theo split: **train 1.154 / val 493 / test 494**. Nghĩa là **987 ID held-out tồn tại ở CẢ HAI job**. Nếu ai đó chạy `collect` trên job cũ, sẽ thu **trùng đúng 987 ID** đã/đang thu ở job mới → **tốn tiền 2 lần** và tạo 2 bộ nhãn song song không rõ dùng bộ nào.

**Quy tắc bắt buộc từ nay:** job cũ **CHỈ dùng để giữ 724 nhãn train đã chốt và export** — **KHÔNG chạy collect trên job cũ nữa**. Mọi việc thu nhãn mới chỉ chạy trên `resumable-labels-heldout-v1`. Ledger cũ giữ nguyên làm audit trail (2.351 complete + 6.422 pending vĩnh viễn pending).

**Nếu sau này cần thu thêm train** (1.154 ID còn thiếu), phải tạo **job thứ ba** với `splits=('train',)` — không dùng lại job cũ, để tránh dẫm lên 987 slot held-out.

**Thứ tự `ordered_ids` job cũ (đã xác minh):** tổng 2.925 ID, **val đầu tiên ở index 1.938**, **test ở index 2.431**, có **1.938 ID train xếp trước val**. Đây chính là lý do phải tách job — đi theo thứ tự cũ sẽ mất ~242 chunk mới chạm test.

**Tiến độ heldout hiện tại: 71 nhãn val** (chunk 001–013), 238 complete slot / 2.723 pending, cost modeled ~$6. Driver đang chạy tiếp.

 — `resumable-labels-heldout-v1` hoạt động. Chunk 001 `rc=0`, +8 nhãn val (`0: 6 / 1: 2`), snapshot `bc016a7a...`, cost $0,568. `test` vẫn 0/494.

**Kế hoạch tiếp (thứ tự phụ thuộc):**
1. **Chạy tiếp chunk val** trên job heldout: dùng `run_chunks.py` với `--job data/responses/resumable-labels-heldout-v1`, proof `e236288c...`. Mỗi chunk ≤8 ID. Đã có 485 val + 494 test = 979 ID còn lại → **~123 chunk**.
2. **Làm mới bằng chứng Free mỗi 24h** — hạn hiện tại 16/12 09:15 (`free-plan-20261215.json`, `cefa1283...`).
3. **Khi val đủ 493** → `scripts/run_heldout_eval.py --mode val`, chọn ngưỡng, khoá cấu hình.
4. **Khi test đủ 494** → `--mode test --confirm-test-once` đúng một lần; Kaggle PhoBERT `SMOKE_TEST=False`.
5. **Fix 3 gap H1/H2/M1** từ T4b — H2 đã có bằng chứng thực nghiệm khi dừng driver (2 process con sống sót).
6. **Cuối đợt** → report ngày 15/12 + `docs/2026-12-15/README.md`.

**Giới hạn phải nhớ:** cách 2 cô lập **kiểm hash**, không cô lập **thực thi**. Sửa hành vi trong `resumable_collection.py` sau này vẫn ảnh hưởng job cũ dù pin "khớp". Muốn cô lập thật cần loader/subprocess riêng.

**Cần bạn cấp khi tới hạn:** xác nhận Groq Billing vẫn Free $0 để tôi tạo `free-plan-<ngày>.json` mới.

 — Nhãn chốt **724/2.995**, `val`/`test` = 0. Job cũ hiện **không export được** vì runtime pin lệch sau T6; đã sao lưu bản đúng pin (`data/processed/audits/2026-12-15/runtime-pin-backup/`) nên phục hồi được.

**T7 (`data_engineer`) đang chạy:** snapshot 13 file runtime vào `<job>/runtime/`, `verify_pins` kiểm snapshot của job, tương thích ngược khi không có `runtime/`.

**Kế hoạch tiếp theo sau T7 (theo thứ tự phụ thuộc):**
1. **T7 xong** → kiểm hợp đồng + tự chạy lại pytest + tự xác minh `plan.json` job cũ vẫn `1f9c00ff...`.
2. **Nếu T7 PASS** → giao `source_curator`/`data_engineer` **tạo job heldout thật** bằng Python API `prepare_collection(..., splits=('val','test'))`: 987 ID / 2.961 slot, `<job>.view` identity riêng. Chưa chạy collect ở bước này, chỉ tạo + kiểm 987 ID.
3. **Sau khi tạo** → xác minh Job heldout: `plan.json` mới, `dataset_sha256` riêng, registry có 2 job, `verify_pins` PASS.
4. **Rồi mới thu nhãn** val/test bằng chunk loop (dùng lại `run_chunks.py` với `--job` mới), mỗi chunk ≤8 ID, làm mới bằng chứng Free mỗi 24h.
5. **Sau khi có nhãn val/test** → chạy `scripts/run_heldout_eval.py --mode val` rồi `--mode test --confirm-test-once`; Kaggle PhoBERT `SMOKE_TEST=False`.
6. **Fix 3 gap từ T4b** (H1/H2/M1) khi job không còn khoá code — hiện H2 đã có bằng chứng thực nghiệm khi dừng driver.
7. **Cuối đợt** → giao `report_writer` viết report ngày 15/12 + cập nhật `docs/2026-12-15/README.md`.

**Cần bạn cấp lại khi tới bước 4:** xác nhận Groq Billing vẫn Free $0 để tôi tạo `free-plan-<ngày>.json` mới (hạn 24h tính từ `observed_at`).

 — Nhãn **717/2.995** (`val` 0/493, `test` 0/494). Chunk 98 và 99 đều `rc=0`; driver `run_chunks.py` chạy tiếp 100–108.

**T5 đã chứng minh Phương án B không làm được bằng cấu hình.** Ba chặn tôi đã tự kiểm chứng:
1. `src/collection_ledger.py:217-218` — registry từ chối job trùng `dataset_sha256`; registry đang giữ `4fc89fd8...` của job hiện tại.
2. `_lock()` dùng `LOCK_EX|LOCK_NB` trên registry chung → hai job **buộc tuần tự**, không song song.
3. Loader từ chối manifest rỗng; manifest cũ có **0 ID held-out** → tạo được 0 slot.

→ Muốn có `val`/`test` phải **sửa code**: thêm tham số lọc split vào `prepare_collection`, hỗ trợ manifest nguồn rỗng, cấp `dataset_sha256` riêng cho view 987 ID. Đây là việc lập trình, không phải thao tác dữ liệu.

**Ràng buộc thứ tự bắt buộc:** 13 file `runtime_pins` bị khóa SHA-256 cho job đang chạy. Sửa code = job chết. Thứ tự phải là: **dừng chunk loop → sửa code → chạy lại test → dựng job heldout**.

**Hai phương án:**
- **A** — chạy tiếp ~139 chunk theo thứ tự đóng băng để tự tới val (chunk 147) và test (chunk 209). Không cần sửa code, rất lâu, ~10M token.
- **B′ (khuyến nghị)** — dừng loop, sửa code (lọc split + manifest rỗng + dataset allocation riêng), chạy T4b, dựng job heldout 987 ID. Nhanh hơn nhiều nhưng cần một đợt làm code cẩn thận.

Bước tiếp:
1. Chờ chunk loop 100–108 xong (hoặc dừng sớm nếu chọn B′).
2. T4b (`model_engineer`) đang viết test hồi quy H1/H2/M1.
3. Chờ chọn A hay B′; nếu B′ tôi soạn brief cho `data_engineer` sửa `resumable_collection.py`.

**COORD-HMS · CHI PHÍ TOKEN ĐÃ SỬA (15/12/2026 09:04)** — 1 câu hỏi trạng thái từng đốt **3,27M token**. Nguyên nhân: HMS không có prompt cache (`cache.read=0`) + 68 step/107 tool call + `AGENTS.md` buộc đọc hết ~91k token mỗi lượt. Đã thêm luật **≤6 tool call/câu hỏi** vào `AGENTS.md` và `hms-coordinator.md`; cấm `opencode api`/`debug`/`find` để khám phá; câu hỏi trạng thái không audit hạ tầng. Kiểm lại: **56.068 token (−98%), 3 step, 4 tool call**. [Report](../2026-12-15/reports/090401-556064-hms-token-budget-fix.md). Bước tiếp của luồng: kiểm lại luồng 3 worker sau luật mới để chắc không bị chặn; xử lý 3 lỗ hổng hợp đồng H1–H3.

**CHUNK 98 DONE — QUYẾT ĐỊNH CẦN DUYỆT: tách job val/test (15/12/2026 09:12)** — Nhãn **711/2.995**, `val` 0/493, `test` 0/494. Chunk 98 `rc=0`, 433,6s, +7 nhãn, snapshot `5eba35c9...`; attempt kẹt từ 14/12 đã tự đóng an toàn.

**Vấn đề chiến lược (T1 định lượng):** `ordered_ids` đóng băng xếp 1.172 ID train trước val → **phải ~147 chunk mới có nhãn val đầu tiên**. Bằng chứng Free hết hạn **15/12 15:12**.

**Hai phương án, chờ chọn:**
- **A — giữ nguyên:** chạy tiếp chunk 99, 100… theo thứ tự đóng băng. Trung thực protocol nhưng không kịp val/test hôm nay.
- **B (khuyến nghị) — job mới `resumable-labels-heldout-v1`:** plan riêng chỉ 987 ID val+test (val trước), không sửa plan cũ, audit trail giữ nguyên, hai job độc lập. Cần **~124 chunk**, dự trù **10.106.880 output token**. Muốn kịp hôm nay phải gia hạn `free-plan-20261215.json` trước **15:12**.

Bước tiếp:
1. Chờ T2 (`qa_reviewer`) xác nhận `_recover()` an toàn ở 3 kịch bản kill -9 — bằng chứng thực tế đã có: chunk 98 tự hồi phục đúng.
2. Nếu chọn B: brief cho `data_engineer` + `source_curator` dựng job mới (không đụng ledger cũ).
3. Gia hạn bằng chứng Free nếu chạy tiếp hôm nay (cần bạn đăng nhập Groq Billing).
4. Giao T3 (`report_writer`) viết report ngày 15/12 khi chốt số liệu.

**COORD-HMS · KIỂM TÍCH HỢP DONE scoped (15/12/2026 08:46)** — Luồng điều phối OpenCode chạy thật: **3 subagent song song PASS 3/3**, `--validate`/`--summarize`/`--route`/brief đạt, 30 test PASS, `git diff --check` sạch. **Bước tiếp cho phần điều phối (đặt sau ưu tiên LABEL):** (1) bịt **H1** — brief phải yêu cầu worker ghi `<artifact>/result.json` + test khẳng định brief chứa chuỗi đó; (2) bịt **H2** — validator FAIL khi vai trò `read_only` khai `files_changed` khác rỗng hoặc writer ghi ngoài `ROLE_WRITE_SCOPE`; (3) sửa **H3** — thêm khối cảnh báo đầu `SKILL.md` trỏ về `plans/hms-worker-flow.md`; (4) chạy lại E2E một việc thật 2 worker để xác nhận `--summarize` đọc được `result.json` do worker ghi. [Report](../2026-12-15/reports/084632-387860-coord-integration-check.md).

**AUDIT-TRẠNG-THÁI · ƯU TIÊN 1: CỨU CHUNK 97 + GIA HẠN BẰNG CHỨNG FREE (15/12/2026 08:35)** — Nhãn đứng **704/2.995** từ 14/12 15:20; **17 giờ không có process nào chạy**, `chunk-097-cli.json` 0 byte, attempt `a70584aa...` còn `started`, slot `vigsm8k-test-540/flash` còn `reserved`. Bằng chứng `free-plan-20261214.json` **hết hạn 2026-12-15T15:12:10+07:00 (hôm nay)**.

Bước tiếp theo, đúng thứ tự:
1. Mở ledger một lần (`CollectionLedger` trên `data/responses/resumable-labels-v1`) để `_recover()` đóng attempt `started` → `not_sent`/`uncertain` đúng nhánh, ghi `stopped_chunks`; **không tự gửi lại**, không reset/refund.
2. Export/regrade lại chunk `d5819924...` để **4 response đã `complete` (HTTP 200) vào snapshot** — hiện 2 ID `math-geometry-658`, `vigsm8k-test-540` vẫn `label: null`.
3. Nếu còn muốn thu tiếp: **xác minh lại Billing Free + pin mới trước 15:12 hôm nay**, rồi chạy chunk ≤8 ID/1.800s cùng cumulative caps; fail-closed ngay khi 429/quota/block/cooldown.
4. **Chuyển trọng tâm sang phủ `val` (493) và `test` (494)**: hiện 0 nhãn ở cả hai split, nên R1–R7 held-out, Kaggle PhoBERT (`SMOKE_TEST=False`) và `scripts/run_heldout_eval.py --mode val|--confirm-test-once` đều chưa thể chạy thật. Thu `train` thêm không mở khoá được kết quả nào.
5. Commit/PR phần điều phối đang treo (8 file modified + `.opencode/`, `docs/2026-12-14/`, `worker_brief.py` ×2, test) khi người dùng yêu cầu.

**COORD-HMS · GIỚI HẠN ĐÃ ĐO (14/12/2026 23:41)** — Spawn thật 2 subagent song song; 3 worker song song PASS 3/3. Chi phí: ~12k/lượt, ~71k/việc-2-worker, ~91k nếu đọc trọn tài liệu bắt buộc. **OpenCode bỏ im lặng file > ~600 KiB** → cấm `--file` >100 KB. [Report mới nhất](../2026-12-14/reports/234152-237842-hms-limit-probe.md) · [Luồng chi tiết](plans/hms-worker-flow.md). Bước tiếp: (1) kiểm coordinator spawn **3** subagent; (2) xác minh ngưỡng 600 KiB trong mã/issue OpenCode; (3) tiếp tục ưu tiên `LABEL-01` bên dưới. `codex exec` không dùng.

**COORD-HMS · DONE scoped (14/12/2026)** — Hạ tầng điều phối OpenCode đã dựng và kiểm E2E 1 worker. [Report](../2026-12-14/reports/223237-962866-hms-opencode-worker-flow.md).

**COORD-DS** — HMS đạt 3/3 bài nhỏ; độ ổn định phiên dài vẫn chưa kiểm.

<!-- AGY-WORKER-COORD-BEGIN -->
**`LABEL-01` chunk 96 DONE sạch (`704/2.995` nhãn, `2.275` complete, `manual_blocked: false`) & đang chạy tiếp wave chunks 97–100 với `free-plan-20261214.json` (`sha256: 912b69fc...`, hạn `2026-12-15T15:12:10+07:00`), 14/12/2026.** Bước tiếp theo: (1) Tiếp tục thu nhãn `LABEL-01` từng wave hữu hạn (dừng fail-closed ngay khi gặp 429/quota/block/cooldown) và cập nhật templates + báo cáo ngày `2026-12-14`; (2) Review & merge **PR #15** khi sẵn sàng; (3) Khi phủ đủ nhãn `val`/`test`, chạy Kaggle R4 PhoBERT chính thức (`SMOKE_TEST = False`) và `scripts/run_heldout_eval.py --mode val` → `--mode test --confirm-test-once` đúng một lần. Bàn giao trước (13/12): [Report PR14/15+CloudDefer+Chunks 93–95](../2026-12-13/reports/213255-583844-pr14-merge-cloud-defer-chunks93-95-and-pr15-publish.md).
<!-- AGY-WORKER-COORD-END -->

<!-- CONTINUOUS-FULL-BEGIN -->
**LABEL-01/FULL-DATASET — RUNNING_CONTINUOUS, 08/12/2026**, run `135646-587208-continuous-full-labels`, chunk018. Shared reviewed export **226/2.995 nhãn / 2769 unknown**; baseline113. Job **528 completed responses / 907 HTTP / 8247 pending slots**, uncertain=0,blocked=0,manualblock=False. Cùngjob/cumulativecaps,khôngrefund;mọinhãnđãgánởsnapshottrướcgiữnguyên. Receipt/exportsave,workerreaped=True;continuechỉkhiadmissionđạt. Nativebody/semanticreview vànotebookcuốicònlàm,khôngclaimfullLABELDONE. Parserdecisionscũkếthừahash. Localcancelrecovery1eventđãapplyđúngjournalPOST500/cancel/idle;timeoutlocal180sgiữgenerationpayload/pins,125targetedPASS. FreshFreeevidence08/12cópin,remainingquota/resetunknown. Chỉlocal,R2/R3hoãn. Artifact: `data/processed/audits/2026-12-08/135646-587208-continuous-full-labels/state.json`.
<!-- CONTINUOUS-FULL-END -->

<!-- COLLECTION-20261208-BEGIN -->
**LABEL-01/FULL-DATASET — PARTIAL_READY_TO_CONTINUE, 08/12/2026.** Đã thu thêm **24 responses / 8 train IDs / 41 HTTP đều 200 trong 458,656s**. Nhãn tăng **106 → 113/2.995 trên 111 nhóm**; còn **2.882 unknown** = 2.878 IDs chưa thu + 3 incomplete cũ + 1 output vector chưa chấm. Nhãn 0/1/2/3 = **55/56/2/0**; tất cả thuộc train, còn 1.895 train / 493 val / 494 test. Có **30 findings / 25 IDs** (27 kế thừa + 3 mới), không phải 30 dòng lỗi.

**Kiểm chứng:** 141 DB/export/native bodies khớp text/model/usage; 106 nhãn cũ × 97 fields và 118 attempts / 202 HTTP cũ giữ nguyên. 95 pins + 141 native receipt pins và shared/CLI byte parity PASS (exit 2 INCOMPLETE đúng). Hai parser gaps có quyết định assistant kèm ID/hash/provenance; không human/independent semantic review. Notebook47 final clean **5 code / 0 errors / 10 tables / 2,032s**, network denied, kernel shutdown; 10/10 saved tables và 4 visual panels đạt, đủ 24 previews / 95 full hashes. Đã sửa cách hiển thị effective_pred/boolean, giữ trace đầu. Fullsuite gần nhất giữ rõ **1.384 PASS / 1 legacy inventory FAIL**, không chạy lại runtime không đổi. Public modeled cost mới **$0.00920313**; billed/hardware unknown.

**Tiếp:** cùng canonical job hiện **141 complete / 243 HTTP / 8.634 pending**, không blocked/reserved/cooldown; worker đã reap, không daemon. Thu chunk ≤8 IDs/1.800s cùng cumulative caps; giữ 351 physical records, không tự gửi lại 4 response unresolved. Free evidence gốc hết hạn 14:57:11+07 ngày 08/12, sau đó xác minh Billing/pin mới. R2/R3 tiếp tục hoãn; tuần02 vẫn PARTIAL. [Report](../2026-12-08/reports/133752-495347-label-collection-continuation.md) · [Notebook47](../../notebooks/47_label_collection_continuation.ipynb) · [Nhãn113](../../data/processed/audits/2026-12-08/133752-495347-label-collection-continuation/reviewed-final/labels.jsonl). Kiểm cuối PASS: 17 documentation tests; link/hash/diff/readback đạt, 451 protected paths có 444 giữ hash + 7 tài liệu đổi đúng scope, không missing; 95 checkpoint pins + 141 native receipt pins không drift. Chỉ local, không stage/commit/push/merge.
<!-- COLLECTION-20261208-END -->

<!-- UNSENT-RECOVERY-BEGIN -->
**Snapshot lịch sử 07/12; hiện trạng mới nhất xem COLLECTION-20261208 phía trên.**
**UNSENT-RECONCILIATION DONE scoped; LABEL-01 PARTIAL_READY_TO_CONTINUE**, run `221656-958167-unsent-reconciliation`. Đã apply 1 audited recovery event; 94 responses, attempts/history/counters và 36 pins cũ giữ nguyên, không reset/refund. Thu tiếp **23 responses /8 IDs /40 HTTP đều200 trong 428,111s**. Job hiện **117 complete /202 HTTP /8.658 pending**, không blocked/reserved/cooldown; worker đã reap.

**Nhãn hiện hành:106/2.995 trên104 nhóm;2.889 unknown**, nhãn0/1/2/3 = **53/52/1/0**. Tất cả106 thuộc train; còn1.902train/493val/494test. Có27 findings/22 IDs (26 kế thừa +1 mới), không phải27 dòng lỗi. Giữ3 incomplete unknown, gồm math-precalculus-737/flash text rỗng; không tự regenerate hoặc coi là nhãn3. Toàn bộ99 nhãn cũ ×97 fields giữ nguyên;117 DB/export khớp,71 pins và shared/CLI byte parity PASS (exit2INCOMPLETE đúng).

**Kiểm chứng:**34 recovery tests/independent preapply QA PASS,4P1 đã đóng. Fullsuite **1.384 PASS /1 legacy inventory FAIL (19,88s)**, guard/packet cũ giữ nguyên. Notebook46 final clean **5 code /0 errors /10 tables /1,327s**, network denied, kernel shutdown; đã xem4 render panels đủ23 previews/71 pins. Initial pandas truncation đã sửa bằng display options và chạy lại; trace ban đầu giữ riêng. Helper đầu dùng nhầm slots.jsonl đã sửa slots.json, final audit PASS. Final checks PASS:17 docs tests/0,19s;209 Markdown/49 notebooks không link thiếu;71 pins và392 protected paths đạt (384 giữ hash,8 docs đổi đúng scope),diffcheck đạt. Independent actual/saved-output QA PASS36/36:117/117 DB-native-export,99nhãn/9.603fields nguyên vẹn,10/10savedtables,23/23previews,71fullpins; không semantic-review claim.

**Tiếp:** thu bounded chunk≤8IDs/1.800s cùng canonical job/caps và còn hạn Free evidence; không lặp recovery đã apply hoặc gửi lại327 physical records. Public modeled cost mới$0.008055; billed/hardware unknown. R2/R3 tiếp tục hoãn. [Report](../2026-12-07/reports/221656-958167-unsent-reconciliation.md) · [Notebook46](../../notebooks/46_unsent_reconciliation.ipynb) · [Nhãn106](../../data/processed/audits/2026-12-07/221656-958167-unsent-reconciliation/reviewed-final/labels.jsonl).
<!-- UNSENT-RECOVERY-END -->

<!-- COLLECTION-CONTINUE-BEGIN -->
**Mốc99nhãn trước recovery; manualblock đã được giải bằng audited transition theo checkpoint UNSENT-RECOVERY phía trên.**
**LABEL-01/FULL-DATASET — PARTIAL / BLOCKED_PRE_GENERATION_METADATA_TRANSPORT**, run `213521-162283-label-collection-resume`, 07/12/2026. Hiện có **99/2.995 nhãn trên 97 nhóm, 2.896 unknown**; nhãn0/1/2/3 = **50/48/1/0**. Tất cả99 thuộc train; còn1.909train/493val/494test chưa có nhãn. Có **26 findings trên21 IDs** (21 kế thừa +5 từ các chunk trước; chunk mới0), không đồng nghĩa26 dòng lỗi. [Report](../2026-12-07/reports/213521-162283-label-collection-resume.md).

**Đã tiếp tục thực chạy:** phục hồi75 responses từ phiên trước, review baseline93 nhãn, rồi thu **19 responses mới/7 IDs (6 triples+1 Local), 334,063s**. Có33 HTTP reservations:32 status200 +1 metadataGET không có response; không quan sát429. Cumulative job: **94 completed responses/162 HTTP reservations**, **8.680 pending slots +1 blocked**; không reserved/uncertain hoặc worker còn chạy. Response thiếu/lỗi không phải nhãn3.

**Block cần xử lý:** `vimathqa-vimathqa_test_v1-880/flash`, attempt `3e144be3e0d04b7898cf11e0fe71f6f8`: metadataGET `/models` lỗi trước generation, **0 POST cho attempt này**; exception detail chưa được runner lưu nên root cause mạng vẫn unknown. Giữ manual block và counters; không retry/reset/bypass frozen pins. Hai incomplete2019_48Flash/2019_38Local giữ unknown. Hai decisions geometry741 kế thừa +một Tully7≠60 có provenance/hash; assistant review, không human/independent semantic review.

**Kiểm chứng:** independent actualQA PASS94/94 DB-export-native,41 pins,79 nhãn cũ/7.663 fields nguyên vẹn; shared/CLI byte parity PASS (exit2INCOMPLETE đúng). Notebook45 final clean **5code/0errors/9tables/1,321s**, network denied, kernel shutdown; đã xem4 render panels. Independent saved-output QA **9/9 bảng PASS**, gồm preview19/19 và cảnh báo manual block. Documentation **17 PASS/0,23s**;208Markdown/48notebooks không link thiếu;391 protected paths có382 giữ hash+9 thay đổi đúng scope,0missing/unexpected,41pins/diffcheck đạt. Ghi chú HTML chỉ có bảng đã xử lý bằng full-output export có warning/stream; không rerun notebook. Public modeled cost mới **$0.00291166**, billed/hardware unknown; cumulative reserve$2.20112896 không phải hóa đơn.

**Ưu tiên tiếp:** `LABEL-01/RESUMABLE-COLLECTION/UNSENT-RECONCILIATION` — triển khai/kiểm durable transition cho metadata-only failure, giữ attempt history/counters và có protocol pin-migration rõ ràng trước resume. FullLABEL chưa DONE; R2/R3 tiếp tục hoãn. [Notebook45](../../notebooks/45_full_label_collection_continuation.ipynb).
<!-- COLLECTION-CONTINUE-END -->

<!-- RESUMABLE-BEGIN -->
**Mốc triển khai trước (27 responses/79 nhãn), giữ làm bằng chứng lịch sử; hiện trạng99 nhãn ở checkpoint phía trên.**
**LABEL-01/RESUMABLE-COLLECTION — DONE implementation + live acceptance, 07/12/2026.** Durable ledger/registry, transport, CLI, supervisor, immutable export và Notebook44 đã triển khai và chạy thật. Fullsuite **1.351 PASS/17,11s**; independent implementation QA **134 PASS/6,41s**, finding auxiliary 429 đã sửa/đóng. Không thay model/prompt/profile hoặc reset old packet/counters.

**Kết quả thật:** 2 chunks (1 + 8 train IDs), **27 response mới /47 HTTP, tất cả200**, không retry/error/429. First chunk7,768s; chunk8 mất435,695s. Snapshot hiện **79/2.995 nhãn /2.916 unknown**; phân bố0/1/2/3 =**40/38/1/0**. 70 nhãn cũ giữ nguyên;21 findings kế thừa,0 finding mới. Đã đọc27 finals/9 câu và lưu assistant observations theo ID/hash; không human/independent semantic review, không override gold/grade.

**Usage/caps:** 5.314 input,2.994 visible output +3.427 reasoning; public modeled actual **$0,00406622**, billed/hardware unknown. Cumulative reserved output92.160 và modeled$0,63903744; HTTP47/18.110, generation27/8.805, aux2/500. Canonical job `data/responses/resumable-labels-v1` còn **8.748 slots /2.916 IDs** (1.929train/493val/494test). No cooldown/manual block hiện tại; quota remaining/reset vẫn unknown. Worker/kernel/server/browser tabs đều kết thúc, không daemon chạy nền.

**Notebook44 PASS:** clean5code/0errors/8tables/1,569s, network denied; đã xem4renderpanels đủ27previewrecords, coverage/usage/pins. Full LABEL task vẫn **PARTIAL_READY_TO_CONTINUE**, chưa phải2.995labelsDONE. Ưu tiên tiếp: tiếp tục cùng job/cumulative caps, chunk≤8IDs/1.800s, regrade/review/export mỗi đợt; R2/R3 tiếp tục hoãn theo yêu cầu LABEL trước.

[Report](../2026-12-07/reports/145609-780789-resumable-label-collection.md) · [Plan](plans/resumable-label-collection.md) · [Notebook44](../../notebooks/44_resumable_label_collection.ipynb) · [Nhãn hiện tại](../../data/responses/resumable-labels-v1/snapshots/cea26428b1304d70bb86f825b717873d/labels.jsonl) · [Actual audit](../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/collection-final-audit.json).
**QA cuối PASS:** 27 DB/native/export hashes và shared byte parity;70 nhãn cũ/6.790 fields giữ nguyên,0 duplicates/0 findings mới,9 whole groups train. Cloud intervals tối thiểu60,004s;2workers đã reap. Reviewer khớp Notebook44savedoutputs,36 input/runtime+6implementation pins; [evidence](../../data/processed/audits/2026-12-07/145609-780789-resumable-label-collection/qa-final.json).
**Kiểm cuối PASS:** 17 documentation tests;204 Markdown/47 notebooks không link thiếu;114 source/config/test freeze pins không drift. 3.309 protected paths:3.308 giữ hash,1 launcher đổi đúng phạm vi; không missing. Diff/index/readback đạt, chỉ local. Link-order FAIL ban đầu tới verification chưa tạo đã được sửa/recheck; giữ trace, không rerun runtime.
<!-- RESUMABLE-END -->

<!-- LABEL-DIAGNOSIS-BEGIN -->
**LABEL blocker đã xác định, 143733-169579-labeling-blocker-diagnosis: runner tự từ chối admission; chưa có generation mới bị provider trả quotaerror.** `quota_admission.py` yêu cầu proof cho native fullinput/framing, exact remaining/reset/quota pools và exclusivity. Fresh [Groq docs](https://console.groq.com/docs/rate-limits) mô tả standard requestheaders=RPD/tokenheaders=TPM và429/retry-after; không lấy TPMheader chứng minh remainingTPD. Đây là design/protocol blocker cần xử lý trong runner, không mặc định buộc user muaquota hoặc xin chứngnhận provider.

**Bước thực hiện để hoàn tất LABEL:** chốt và triển khai contract thu nhỏ từngđợt cópersistentcounters/checkpoint/resume, stop429/quota/deadline/error vàno paid/modelfallback; không âmthầm bypass guard hayresetoldspent. Sau đó thu8775missingresponses→regrade/review→xuất2995nhãn đủ. Đây là checkpoint chẩn đoán trước implementation; collector mới và2 livechunks đã đạt theo checkpoint RESUMABLE phía trên. Oldpacket/caps giữ nguyên. R2/R3 cóthểsoạncode/fixture hoặc thửtrain70 nhưng chưanghiệmthuval/test/generalization; user ưu tiênLABEL trước nênchưa mở routermới. [Report](../2026-12-07/reports/143733-169579-labeling-blocker-diagnosis.md).
<!-- LABEL-DIAGNOSIS-END -->

<!-- FULL-LABELS-BEGIN -->
**Snapshot export141759 trước collector; hiện trạng79labels ở RESUMABLE phía trên.**
**LABEL-01/FULL-DATASET — PARTIAL/BLOCKED_MISSING_RESPONSES, ưu tiên trước router.** Đã kiểm toàn bộ dataset V2 và xuất bảng đủ **2.995 IDs /2.932 nhóm**: **70 nhãn thực, 2.925 null**, không có nhãn suy đoán. CLI exit2INCOMPLETE đúng dự kiến. Toàn bộ field của70nhãn cũ và ID/gold chuỗi giữ nguyên;21findings/17IDs kế thừa. Inventory13rawJSONL/270physicalrecords chỉ210records khớp contract hiện hành, không tìm thêm ID ngoài70.

**Khoảng thiếu:** **8.775 response slots** =2.925local+2.925Flash+2.925Pro; theo IDs là1.938train/493val/494test. Queue cóID/group/questionhash/model/config, không có nhãn giả. Mục tiêu gắn đủ2995nhãn **chưa đạt**, không gọi export toàn bộrows là all-labelDONE. Tại checkpoint export141759 chưa dispatch; hiện collector đã thu thêm27responses theo protocol mới (xem RESUMABLE phía trên); packet32/spent/caps không thay đổi. R2/R3 tạm hoãn theo ưu tiên người dùng.

**Kiểm chứng:** Notebook43 clean4code/0errors/4tables/2,243s; output/visual và CLI byte+summary parity dưới networkdeny đạt, kernel shutdown. Không sửa runtime/test/config hoặc dữ liệu cũ; không projectAPI/generation mới. Kiểm cuối hash/link/diff ghi trong verification.

[Report](../2026-12-07/reports/141759-054742-full-dataset-labels.md) · [Bảng đủ2995IDs](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/labels-all.jsonl) · [Thiếu responses](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/missing-response-slots.csv) · [Coverage verification](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/coverage-verification.json) · [Notebook43](../../notebooks/43_full_dataset_label_coverage.ipynb).
**Final checks:** docs17PASS/0,19s;3285protectedpaths/105testedsourcepins giữnguyênhash. [Verification](../../data/processed/audits/2026-12-07/141759-054742-full-dataset-labels/verification.json). Goal vẫnINCOMPLETE; khônggeneration hoặcGitwrite.
<!-- FULL-LABELS-END -->

<!-- TASK-CLOSEOUT-BEGIN -->
**LABEL-01 train70 export DONE; đối soát tám task hoàn tất — 07/12/2026.** Đã xuất **70 nhãn /69 nhóm /210 targets /0 unknown**, nhãn0/1/2/3 =35/34/1/0; nguồn18/18/17/17. File nhãn giữ ID/gold chuỗi và đầy đủ lineage/review attribution. Đây là development export từ review assistant có sẵn, chưa phải canonical full2995 hoặc review mới. Đối chiếu toàn bộ210targets/70labels và CLI roundtrip khớp;21findings/17IDs kế thừa vẫn giữ.

**Trạng thái rõ hơn:** ADMISSION-FIX implementation DONE offline; quota/reference local DONE nhưng provider proof BLOCKED; train40 FAIL_CLOSED vì204/cap203HTTP (dữ liệu đã thu/review xong, không rerun để xóa lỗi). LABEL/EDA tổng thể vẫn PARTIAL vì còn **2.925 IDs thiếu responses** (1.938train/493val/494test); BASELINE blocked heldout responses; DATA follow-up blocked8IDs/scopehash. Không đổi tiêu chí toàn dự án hoặc mở router mới trong đợt này.

**Kiểm chứng:** Notebook42 clean Run All **4code/0errors/4tables/1,889s**, output đã xem, kernel shutdown đạt; CLI parity dưới network deny. Code runtime giữ nguyên; dùng lại fullsuite1.287PASS theo hash, không lặp tests cũ. Helper ban đầu dùng sai booleanidentity, đã sửa check và giữ trace; nhãn không đổi.

[Report](../2026-12-07/reports/140503-319987-partial-task-closeout.md) · [Nhãn train70](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/labels-train70.jsonl) · [Notebook42](../../notebooks/42_train70_label_export.ipynb) · [Export verification](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/export-verification.json) · [Task dispositions](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/task-dispositions.json). Chỉ local; project API/generation mới0, chưa commit/push/merge.
**Final checks:** documentation17PASS/0,22s;3.265protectedfiles và105testedsourcepins giữhash; link/diff/readback tại [verification](../../data/processed/audits/2026-12-07/140503-319987-partial-task-closeout/verification.json).
<!-- TASK-CLOSEOUT-END -->

<!-- R1-DEV-BEGIN -->
**ROUTER-01/R1-DEVELOPMENT — DONE scoped, 07/12/2026.** Fixed v1 evaluated only on train70; no model/API, fitting, tuning or heldout. [Plan](plans/r1-rule-development.md) · [Report](../2026-12-07/reports/105225-838134-r1-rule-development.md).
R1 actual QA 61/70 vs B0 35/70, B1 67/70, B2 68/70; Local/Flash/Pro calls 11/48/11. R1 modeled total/mean cost $0.01649515/$0.000235645 vs B1 $0.01571869/$0.0002245527, so v1 has no observed advantage over always-Flash; frozen rules retained. Independent actual QA PASS; Notebook40 clean Run All/root output+visual QA PASS (7 code/0 errors/9 tables/1 chart); final 111 source pins/0 drift; fullsuite 1,264 PASS/11.42s; final docs/navigation 17 PASS/0. [Actual QA](../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/agent-qa-actual.json) · [Notebook review](../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/notebook-output-review.json) · [Fullsuite](../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/pytest-full-final2.json).
R1 tree đã đóng scoped ở checkpoint hiện hành; R2/R3, Pareto and heldout remain open. Current highest project gate is provider attestation; EDA expansion/baselines remain gated on admissible responses and labels. No new task started in this closeout.
<!-- R1-DEV-END -->

<!-- R1-TREE-BEGIN -->
**ROUTER-01/R1-TREE-DEVELOPMENT — DONE scoped train70, 07/12/2026.** Ba cây độc lập depth4/seed42, 22 question-text features, 70 train IDs /69 nhóm /210 targets. Dispatch τ=0,5: in-sample **63/70**, GroupKFold OOF **50/70** (Local46/Flash23/Pro1), B1 Flash **67/70**, B2 Pro **68/70**. OOF modeled total **$0.00630466**, B1 **$0.01571869**; giảm chi phí đi kèm giảm độ chính xác. Nhãn vẫn diagnostic/noncanonical; Pro chỉ có hai negative, billing/hardware unknown. Chưa tune hoặc đánh giá heldout.

**Kiểm chứng:** independent actual QA khớp 420 scores, tám bảng, năm fold không giao nhóm và model roundtrip; saved-output QA khớp chín bảng/một PNG. Fullsuite **1.287 PASS /14,01s**; Notebook41 final clean **7 code /0 errors /9 bảng /1 chart /2,384s**, exact shared/saved/CLI parity dưới network deny, kernel shutdown đạt. Coordinator xem ba render panels. Snapshot 3.210 paths: 3.206 giữ hash, bốn thay đổi đúng scope, không missing/unexpected; 105 source freeze pins không drift. Initial test/presentation traces giữ riêng; các findings đã đóng. Documentation/navigation **17 PASS /0,20s**; final link/diff/readback ghi trong verification.

[Plan](plans/r1-tree-development.md) · [Report](../2026-12-07/reports/134616-563024-r1-tree-development-closeout.md) · [Notebook41](../../notebooks/41_r1_tree_development.ipynb) · [Audit](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/analysis/audit.json) · [Actual QA](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-actual.json) · [Notebook QA](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-notebook.json) · [Verification](../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/verification.json).

**Còn lại:** coverage 70/2.008 train; còn 1.938 train /493 val /494 test. Provider attestation BLOCKED_EXTERNAL_EVIDENCE. Bước offline tiếp là R2 TF-IDF development với protocol đóng băng trước fit; heldout/tuning chờ dữ liệu/nhãn phù hợp. Project API/generation mới bằng 0; chỉ local, bảo toàn thay đổi trước phiên; chưa stage/commit/push/merge.
**Final-check checkpoint:** link/hash đạt; driver ban đầu gán nhầm `git diff --no-index --check` exit1 là lỗi dù diagnostic rỗng. Đã sửa diễn giải exit code và kiểm lại đạt, giữ trace trong verification-initial-driver.json. Git thực tế là `5010090` (docs commit sau PR#8), đồng bộ origin/main; không có Git mutation trong phiên.
<!-- R1-TREE-END -->

<!-- CONTINUOUS-BEGIN -->
**OFFLINE CONTINUATION — scoped tasks DONE, 07/12/2026.** DATA reconciliation, ROUTER interface/simulator PREP, and question-features PREP have current reports. The router and feature tasks are complete only within their preparation scope. No router has been fit or tuned, and heldout benchmarking has not started. Provider attestation remains blocked.

**GIT-06 DONE:** PR#8 merged as `31e5c784f6a710f40f14d6ab34ac65168d8de38f`; main is synchronized. No GitHub CI checks were reported. [Report](../2026-12-07/reports/102057-247763-git-pr-merge-closeout.md).

[DATA reconciliation](../2026-12-07/reports/084327-005290-data-open-items-reconciliation.md) · [Simulator PREP](../2026-12-07/reports/084327-005618-router-simulator-preparation.md) · [Features PREP](../2026-12-07/reports/084327-005863-question-features-preparation.md) · [Plan](plans/offline-continuation.md).

**Latest checks:** full suite 1,208 PASS; targeted QA 114 PASS; doc layout 17 PASS; static render review and agent config check PASS. Data coverage remains 70 train IDs; unresolved DATA inputs and provider evidence are recorded below. The next model task remains gated by appropriate data/labels and its protocol.
<!-- CONTINUOUS-END -->


<!-- QUALITATIVE-BEGIN -->
**EDA-01-ROUTING/QUALITATIVE — DONE trong phạm vi 21 ví dụ, 07/12/2026.** Seed42 chọn tối đa10/nhãn từ70train: 10 nhãn0 / 10 nhãn1 / 1 nhãn2; nhãn3 chưa quan sát. Nguồn MATH6 / ViGSM5 / ViMath4 / VNHSGE6. Packet ban đầu21not_reviewed; ledger riêng ghi21assistant_observed sau khi đọc thực toàn văn, cóID/casehash/questionhash/excerpt/notes. Không có quyết định chấm đáp án mới hoặc đổi gold/nhãn.

**Kiểm chứng:** fullsuite **1.139 PASS / 11,15s**, gồm20tests mới; shared/CLI audit +4CSV khớp dưới network deny. Notebook37 clean Run All **7code / 0errors / 5bảng / 21cards / 1,699s**, kernel đã shutdown. QA độc lập tái dựng selection và kiểm21notes,30upstreampins+3codepins,5savedtables/21cards;0finding. Đã xem11Chrome renders, đủ21cards/5bảng/49tagrows; 2.905protectedfiles +84existingPythonfiles và3newcodefiles không lệch hash. Driver notebook ban đầu trỏ sai basename trước khi mở kernel, đã sửa/chạy đạt và giữ trace; không lặp tests/kernel sau prose.

**Giới hạn:** chỉ quan sát đặc trưng câu hỏi trên mẫu train có sẵn; tag có thể chồng lặp, không chứng nhận feature dự đoán nhãn hoặc accuracy toàn bộ. Coverage vẫn70train, còn1.938train/493val/494test; EDA tổng thể PARTIAL, baseline heldout chưa có, provider attestation **BLOCKED_EXTERNAL_EVIDENCE**. Qwen2.5:3B là tầng suy luận local; chưa huấn luyện hoặc có trọng số mới.0API/generation/training mới; chỉ local, chưa stage/commit/push/merge.

[Report](../2026-12-07/reports/082648-380944-train70-qualitative-examples.md) · [Notebook37](../../notebooks/37_train70_qualitative_examples.ipynb) · [Audit](../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/analysis/audit.json) · [QA](../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/agent-qa-final.json) · [Verification](../../data/processed/audits/2026-12-07/082648-380944-train70-qualitative-examples/verification.json) · [Plan](plans/train70-qualitative.md).

**Kiểm cuối PASS:** 191 Markdown / 40 notebooks không thiếu local link; tracked/new-file diff check đạt. Đã đọc lại9file bàn giao/tracking/index;20file kiểm prefix credential đã biết không finding. Hash code/notebook/packet/ledger giữ nguyên; không rerun tests/kernel sau prose.
<!-- QUALITATIVE-END -->


<!-- TRAIN70-EDA-BEGIN -->
**EDA-01-ROUTING/TRAIN70-DIAGNOSTIC — DONE trong phạm vi train70, nghiệm thu 07/12/2026.** Audit + 11 CSV và Notebook36 đã chốt: 70 train IDs / 69 nhóm / 210 responses; nguồn 18/18/17/17, nhãn 0:35 / 1:34 / 2:1. Local/Flash/Pro đúng 35/67/68 trên 70; có 2/70 câu local đúng nhưng Pro sai. Giữ riêng 21 response findings / 17 IDs kế thừa với 0 finding QA mới.

**Kiểm chứng:** tái sử dụng bằng chứng đã pin: 25 targeted tests PASS, Notebook36 clean Run All 7 code / 0 lỗi / 12 bảng / 4 hình. Phiên này QA độc lập kiểm 50 hash, 12 bảng và 4 PNG khớp; đã xem 7 Chrome renders phủ đủ bảng và 48 dòng token summary. Fullsuite **1.118 PASS / 1 FAIL** do thiếu README ngày mới; đã sửa mục lục và recheck **17tests tài liệu PASS / 0,16s**, giữ trace, không báo một lượt fullsuite green. 2.873 protected files + 91 code/config/test cũ + 3 file EDA mới và audit/11 CSV không lệch hash. Kiểm 189 Markdown / 39 notebooks không thiếu local link; diff và đọc lại bàn giao PASS. Source/tests/Notebook36 không đổi trong phiên; không rerun kernel/collection.

**Phần còn:** EDA tổng thể PARTIAL; coverage 70/2.008 train (3,49%), còn 1.938 train / 493 val / 494 test. Baseline heldout và production labels chưa có; provider attestation vẫn **BLOCKED_EXTERNAL_EVIDENCE**. Cloud cost chỉ là ước tính trong log, billed/hardware unknown; latency gồm limiter/counting/retries. Bước tiếp ở next-steps; không lặp diagnostic đã chốt. Chỉ local, 0 API/generation mới, chưa stage/commit/push/merge.

[Report](../2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md) · [Notebook36](../../notebooks/36_train70_routing_diagnostic.ipynb) · [Audit](../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/analysis/audit.json) · [QA](../../data/processed/audits/2026-12-06/220547-652230-train70-routing-diagnostic/agent-qa-resume-final.json) · [Verification](../../data/processed/audits/2026-12-07/081736-971191-train70-routing-diagnostic-closeout/verification.json) · [Plan](plans/train70-routing-diagnostic.md).
<!-- TRAIN70-EDA-END -->


<!-- GIT05-BEGIN -->
**GIT-05 — DONE:** [PR#7](https://github.com/Thanh-xyz/pear/pull/7) MERGED bằngThanh-xyz lúc22:04:32VN, merge`2aee1fd14076b74faf5cda3ae6be4618407a26ed`. Published61files/contentf7633ff/head3f878f1; exactheadguard, khôngforce/adminbypass. GitHub0checks, khôngtuyênCIPASS. Localmain đãfastforward/sạch trướccontinuation,91testedcodehashes giữnguyên.

**Kiểm chứng:** full1094PASS/9,86s; fixturefresh-export69PASS/1optionalSKIP (local70PASS); QA findingHIGH đãđóng bằngcoordinatorcode/hash+testevidence, independentfinalreview unavailable đãghi rõ.2853protected0drift;secret/index/link/diffPASS; ignoreddata/.env khôngpublish. Providerattestation vẫnblocked, khônginference mới. Tiếp EDA-01-ROUTING/TRAIN70-DIAGNOSTIC offline. [Report](../2026-12-06/reports/215104-494415-git-admission-evidence-publish.md) · [Plan](plans/git-admission-evidence-publication.md).
<!-- GIT05-END -->


<!-- PROVIDER-EVIDENCE-BEGIN -->
**PROVIDER-EVIDENCE — DONE trong phạm vi metadata; NEXT32 vẫn BLOCKED_EXTERNAL_EVIDENCE.** Run `205920-193858-provider-evidence-probe` thực chạy một lượt lúc 21:34:30 VN, 06/12: **2 GET / 2×200 / 0,406s; generation0, output0, questions0, claims0**. GPT-OSS20B và120B active, context131072/maxcompletion65536; Ollama qwen2.5:3b có digest đã pin. Cả19 rate/reset/retry fields trong allowlist đều vắng ở catalog response; remainingTPD/reset/framing vẫn null. Catalog không attest quota pool hoặc inference.

**Kiểm chứng:** 19 scoped mock checks PASS sau sửa fixtureclose (trace FAIL giữ riêng); independent QA actual/receipt/11 primary snapshots PASS,0finding. Notebook35 clean Run All **5code/0errors/8tables/1,218s**, audit CLI parity dưới network deny, kernel shutdown; visual4Chrome panels/8tables PASS, tabs đã đóng; documentation17PASS/0,16s; final hash/link/diff PASS. Existing2822 protected và91code/config/test files không drift. Full1094PASS của đợt trước chỉ reuse theo hash, không rerun.

**Research:** đã rà API reference và17SDKmethods, chưa thấy documented count-only/Freequotaquery trong phạm vi này. Metrics là Enterprise, không probe; requestheaders=RPD/tokenheaders=TPM. Raw SDK pin contentSHA/ETag/time; commitunknown do publicGitHub429. Không suy endpoint chưa công bố không tồn tại.

**Task tiếp: `FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-ATTESTATION` — BLOCKED_EXTERNAL_EVIDENCE.** Cần provider proof cho full native input/framing của đúng Responses payload trên cả2cloudmodels, current daily remaining/reset/pool và bounded concurrent organization usage. Không lặp GET/tokenizer/PREP/tests để thay bằng chứng này. Metadata snapshot cần refresh khi đủ proof theo contract tương lai. **2HTTP evidence đã spent, phải reconcile trước live; không grant164+extras hoặc reset/refund.** Packet32/70pins/roots/4claims giữ nguyên, coverage70train; train40 vẫn204/cap203HTTP FAIL1. Billed/hardware unknown.

[Report](../2026-12-06/reports/205920-193858-provider-evidence-probe.md) · [Notebook35](../../notebooks/35_provider_metadata_evidence.ipynb) · [Audit](../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/provider-evidence-audit.json) · [QA](../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/agent-qa-final.json) · [Plan](plans/provider-evidence-probe.md). Chỉ local, không stage/commit/push/merge.

**Kiểm cuối PASS:**2822protected/91runtime-config-tests giữhash;183Markdown/38notebooks không thiếu local link,327file credential-pattern scan không finding;diffcheckPASS. Packet70pins/roots/4claims đúng, HEADd10e350/indextrống;chỉlocal. [Verification](../../data/processed/audits/2026-12-06/205920-193858-provider-evidence-probe/verification.json).
<!-- PROVIDER-EVIDENCE-END -->

<!-- QUOTA-PROOF-BEGIN -->
**FULL-RESPONSE-NEXT/ADMISSION-FIX/QUOTA-PROOF — PARTIAL: local-reference evidence DONE; provider evidence còn BLOCKED.** Run `200954-469378-quota-proof-evidence` đã tải4officialHFassets (27.900.469bytes, khôngweights) tại revision`b5c939de8f754692c1647ca79fbf85e8c1e70f8a`, lưulicense/hash;3tooldeps cài riêng/tmp, khôngđổi.venv/requirements.

**120B local reference:** packet32 input6855 + outputreserve196608 =203463; proposal28 input5844 + output172032 =177876. Đây làLOCAL_REFERENCE_COUNTS_NOT_PROVIDER_ATTESTED: khôngsuyactualGroq32vượtquota, khôngadmit28, khôngreusecho20B. Cả32ID/messagehashes/31wholegroups và28/27groups khớp; khôngtạo28packetmới.

**Kiểm chứng:** fullsuite **1094PASS/7,47s**, independentQA new16PASS/0,37s/0finding; sharedCLIexactparity dưới networkdeny. Notebook34 clean **6code/0errors/10tables/1PNG/2,708s**, visual4panelsPASS sau sửalegend đèbar; tracebeforefixgiữriêng. Kernelshutdown.

ConsoleđãđọcFree$0CurrentPlan, org30RPM/1000RPD/8000TPM/200000TPD mỗiGPT-OSS, projectinherits; TPMhoverchỉ8000/khôngsplitbreakdown. Dec6UTCUI0request/input/output nhưnglag15phút, **khôngphải exactremaining/reset**. Browser tabsđãđóng. CònGroqframing/nativecount, currentremaining/reset/pool/concurrentusage vàfreshmodelmetadata; **NEXT32 vẫnBLOCKED**. ProjectHTTP0/generation0/newresponse0/claim0, coverage70train;unknownkhôngquythành0.

[Report](../2026-12-06/reports/200954-469378-quota-proof-evidence.md) · [Notebook34](../../notebooks/34_quota_proof_evidence.ipynb) · [Audit](../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/quota-evidence-audit.json) · [QA](../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/agent-qa-token-final.json) · [Verification](../../data/processed/audits/2026-12-06/200954-469378-quota-proof-evidence/verification.json) · [Plan](plans/quota-proof-evidence.md). Task tiếp chỉbổsungprovider/account evidence; khônglặplocaltokenizer/oldPREP hoặccollectionđãđóng. Chỉlocal.

**Kiểm cuối PASS:**2772protectedfiles và88runtime/config/testfiles cósẵn giữhash,91testedfiles đãpin; documentation17PASS/0,16s,181Markdown/37notebooks khôngthiếulocallink. Knowncredential-patternscan309files khôngfinding; tracked/newfilediffcheckPASS. Packet70pins/roots/4claimsvắng; HEADd10e350/indextrống/localonly. Khôngreruncode/kernel sau khi chỉ sửa prose.
<!-- QUOTA-PROOF-END -->

<!-- ADMISSION-FIX-BEGIN -->
**FULL-RESPONSE-NEXT/ADMISSION-FIX — PARTIAL: implementation/QA offline DONE; real quota proof chưa đủ.** Run `194342-295174-next-admission-fix` đã tạo launcher packet-driven và validator quota; đóng **5legacyfindings +5integrationgaps**, independentQA **138targetedtestsPASS/0,97s**,0findingmở. Bind packet/caps/4claims/frozenproof, clockgốc/sharedauxjournal, watchdog/stopgate, terminate→kill→reap vàworkerartifact-only; kiểm receipt/raw/journal vàusage so proofbound.

**Kiểm chứng:** fullsuite đầu **1077PASS/1FAIL/7,79s**; lỗi duy nhất là Notebook33 link tới report chưa tạo. Đã tạo report, recheck đúngnavigationtest **1PASS/0,13s**; giữtrace, khôngreruncode vìprose. Native3tiersdryrun/CLIverify/probemissingproofPASS. Notebook33 clean **6code/0errors/12tables/1,651s**, sharedCLIparity/visual4rendersPASS, đọc đủ32IDs. Không dùng testmock thaybằngchứngquota thật.

Packet32/31wholegroups/8mỗi nguồn/70pinrows giữ nguyên; khôngpacket28mới. **NEXT32 vẫn BLOCKED_BEFORE_DISPATCH**: thiếu nativeinput/framing vàcurrentremaining/reset/pool/concurrentusage/exclusivity/freshmodelFreeproof. Probe từchối trướcclient/claims, runtime/response rootsvắng; **projectHTTP0/generation0/newresponses0/claims0**, coverage70train; bill/quota hiệnunknown/null. Train40giữ204/cap203HTTP FAIL1.

[Report](../2026-12-06/reports/194342-295174-next-admission-fix.md) · [Notebook33](../../notebooks/33_next_admission_fix.ipynb) · [Audit](../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/admission-fix-audit.json) · [QA](../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/agent-qa-final.json) · [Verification](../../data/processed/audits/2026-12-06/194342-295174-next-admission-fix/verification.json) · [Plan](plans/next-admission-fix.md). Task tiếp chỉ hoànthiệnrealproof củaADMISSION-FIX, khônglặpPREP/tests/collectionđãđóng; localonly.

**Kiểm cuối PASS:** 2.729 protected files và 82 file code/config/test có sẵn giữ nguyên hash; 88 file đã test không đổi. Documentation17PASS; 179Markdown/36notebooks không thiếu local link, known-credential-pattern scan303files không finding; tracked/new-file diffcheckPASS. HEAD`d10e350`, indextrống, chỉlocal. Trace fullsuite1077PASS/1linkFAIL và navigation recovery giữ riêng; không báo một lượtfullsuitegreen.

**Handoff readback PASS:** đã đọc lại9file report/tracking/plan/index;4trackingviews trỏ đúng report hiện hành,0local link thiếu. Điều chỉnh scope của check tựđộng về đúngtrackingviews; traceở`final-readback.json`.
<!-- ADMISSION-FIX-END -->

<!-- NEXT32-LIVE-BEGIN -->
**FULL-RESPONSE-RUN/NEXT32 — BLOCKED_BEFORE_DISPATCH.** Đã kiểm admission ngày06/12: tài khoản Free $0; project kế thừa **30RPM/1.000RPD/8.000TPM/200.000TPD** cho mỗi GPT-OSS. Public models/pricing khớp profile. Quota còn lại, reset window, exact input tokens và server framing chưa xác minh; usage UI có độ trễ tốiđa15phút. Authenticated catalog/local digest chưa probe.

Pro32×6.144=**196.608output**, chỉ còn**3.392input** nếu200.000TPD chưa dùng. Prompt32 có12.399chars/16.177UTF8bytes; bytebound+output vượtquota **không chứng minh actual sẽ vượt**, nhưng chưa có bằng chứng đủ để admit. QA phát hiện5điểm cần sửa khi dùng launchertrain40 cho packet mới: schema/caps/claims, cleanup timeout, auxiliary/clocks, RAMwatchdog vàtracking.

Đã kiểm70pins và32IDs/31wholegroups/8source; **projectHTTP0/generation0/newresponses0/claims0**, coverage vẫn70train. Proposal**28IDs/27groups/7source** có13.523contentbytes+172.032Prooutput=185.555, chỉconditional trước framing/priorusage; packet32 giữ nguyên. Ba subagent đã hoàn tất reviewcode/quota/input/Notebook32; QA cuối tái dựng audit khớp100%.

**Notebook32 PASS:** clean6code/0errors/7bảng/1,403s; đã xem3Chrome renders, đọc đủ32IDs. Fullsuite940PASS thuộc đợt trước, không chạy lại runtime vì không đổi code. [Report](../2026-12-06/reports/151710-062944-next32-live-admission.md) · [Notebook32](../../notebooks/32_next32_live_admission.ipynb) · [Admission audit](../../data/processed/audits/2026-12-06/151710-062944-next32-live-admission/admission-audit.json) · [Plan](plans/next32-live-admission.md).

**Trace kiểm link ban đầu đã đóng:** lượt đầu phát hiện1link tới chính verification.json trước khi file được ghi; sau khi tạo file, recheck đã PASS. Giữ bằng chứng trong `verification-first-link-order.json`; không chạy lại pytest/kernel/model.

**Kiểm cuối PASS:**2.700protectedfiles/82testedcode-config-testfiles giữhash;177Markdown/35notebooks không link thiếu sau recheck,0credentialpattern trong phạm vi327files đã scan;diffcheckPASS. Trace link-order ban đầu giữriêng. HEADd10e350/indextrống; chỉlocal. Admission vẫnBLOCKED, task tiếp ADMISSION-FIX; khôngprojectAPI/generation.
<!-- NEXT32-LIVE-END -->

<!-- NEXT-REFRESH-BEGIN -->
**FULL-RESPONSE-BUDGET/NEXT-REFRESH — DONE offline.** Packet-v4 pin grader `strict-output-v3`, 9 derived review ledgers và 9 file quyết định gốc: **70 pin rows / 61 paths** đã đối chiếu. Scope giữ **32 train IDs / 31 whole groups**, 8 câu mỗi nguồn, seed42; ID/group overlap với prior70 bằng0. Tất cả32 mẫu mới `not_reviewed`; coverage thực vẫn70 train.

**Đề xuất:** 96 generations; native160 + auxiliary4 = **164 HTTP**; output reserve327680; modeled required2,27213312 USD / ceiling2,28 USD. Quota/bill/account usage hiện tại unknown/null. Giữ13receipts:270 physical generations/470 nativeHTTP khác210effectiveoutputs; original remainingHTTP0, legacy6pending córaw; train40 vẫn204/cap203 FAIL1.

**Kiểm chứng:** **940 tests PASS / 7,05s**, 50 targeted PASS; native dry-run3tiers và factory probe4slots/chặn5 đạt. Notebook31 clean Run All **7 code / 0 errors / 10 bảng / 2,766s**, CLI/shared rebuild/whole groups/lineage/visual PASS. Hai reviewer code/evidence đạt; coordinator tích hợp, chạy fullsuite rồi kernel tuần tự. 2.661 file dữ liệu/notebook cũ giữ hash.

**Chưa live-admitted:** v2/v3 giữ nguyên và bị guard từ chối; v4 validate PASS, response/runtime/claims vắng. Task tiếp `FULL-RESPONSE-RUN/NEXT32` cần metadata/model/Free/quota(input+output), admission, exclusive claims, deadline và RAM trước dispatch. [Report](../2026-12-06/reports/133014-213053-next32-grader-v3-refresh.md) · [Notebook31](../../notebooks/31_next_response_grader_v3_refresh.ipynb) · [Packet-v4](../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/packet-v4/packet.json) · [Verification](../../data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/verification.json).

**Kiểm cuối PASS:** 2.661 protected files và82tested code/config/test files giữ hash;175Markdown/34notebooks không link thiếu;338file pattern scan không phát hiện credential pattern;diffcheckPASS. HEADd10e350/indextrống, chỉlocal.
<!-- NEXT-REFRESH-END -->


<!-- GRADER-FOLLOWUP-BEGIN -->
**LABEL-01-GRADER-FOLLOWUP — DONE phạm vi triage/sửa hỗ trợ offline, 06/12/2026.** Đã xử lý đủ **12 grading-gap records / 11 IDs**: `strict-output-v3` tự chấm thêm **5** (3 MCQ đúng, 2 tuple sai); **7 giữ unknown/review_required**. Không nới `44.99 = 45`, không lấy box cuối của final mơ hồ. Semantic review bởi subagent assistant khớp 4 đúng / 8 sai; không human/blind, không sửa gold.

Audit **210 responses / 70 train IDs**, tạo **9 derived ledgers**, 5 automatic snapshot changes; giữ original raw/decisions/provenance. Current shared CLI train40 **40 assigned / 0 unknown**, union70 **70 / 0**, nhãn **0:35 / 1:34 / 2:1**. Coverage vẫn70train, còn1.938train/493val/494test; chưa productionlabels hoặc heldoutmetrics.

Notebook30 clean Run All **6 code / 0 errors / 9 bảng / 1 PNG / 3,091s**; CLI/shared parity và visual QA PASS. Đã kiểm 2,587 protected files, drift0; **fullsuite 936 tests PASS / 6,79s**. Ba subagent đã thực hiện parser, math và QA; parser agent tiếp tạo notebook, coordinator thực thi/tích hợp.

**Packet-v2 train32 nay `SUPERSEDED_DO_NOT_LAUNCH`.** Guard bổ sung grader version và4 evaluation code pins; refresh offline đã đạt ở checkpoint mới phía trên; v4 còn cần live admission. Không model/API/generation mới, không reset budget; train40 vẫn204/cap203HTTP FAIL1. [Report](../2026-12-06/reports/125942-833368-train40-grader-followup.md) · [Notebook30](../../notebooks/30_train40_grader_followup.ipynb) · [Verification](../../data/processed/audits/2026-12-06/125942-833368-train40-grader-followup/verification.json).

**Kiểm cuối PASS:** 2.587 protected files và82tested code/config/test hashes khớp;173Markdown/33notebooks không link thiếu,365file patternscan không credentialpattern, diffcheckPASS. HEADd10e350/indextrống;chỉlocal.
<!-- GRADER-FOLLOWUP-END -->


<!-- NEXT-PACKET-BEGIN -->
**FULL-RESPONSE-BUDGET/NEXT — checkpoint PREP trước grader; packet-v2 nay SUPERSEDED.** Packet-v2 pin **32 train IDs / 31 whole groups**, 8 câu mỗi nguồn, seed42; không trùng ID/nhóm với70câu đã phủ, val493/test494 giữ ngoài scope. Tất cả32mẫu mới `not_reviewed`; coverage thực tế vẫn70train.

**Đề xuất giới hạn:** 96 generations; native160 + auxiliary4 = **164 HTTP**; output reserve327.680; modeled ceiling **2,28USD**, bill/quota hiện tại unknown. Đã đối soát13receipts:270physicalgenerations/470nativeHTTP khác210effectiveoutputs, originalHTTPremaining0. Giữ legacy pending6 đã córaw và actualtrain40 **204/cap203FAIL1**; khôngresetbudget/namespace.

**Kiểm chứng:** 872testsPASS/6,65s (41mới),97targetedPASS; native dry-run3tiers vàfactoryguardprobePASS. Notebook29 cleanRunAll6code/0errors/6tables/3,561s,CLIcoreparity/wholegroups/visualPASS;848protectedfiles/0drift,77testedcode/config/testhasheskhớp. Hai agent nhẹ đã hoàn tất: code reviewer phát hiện2lỗi đã sửa/recheckPASS; metadatareviewPASS với giới hạn đã nêu. Chạyfullsuite rồinotebook tuần tự; peaknotebookprocess-treeRSS345MiB,MemAvailablemin19.000,2MiB(~18,6GiB),0RAMstop.

Khôngmodel/API/generation/productionlabels mới; response roots/runtimeclaims vắng. **Task tiếp: `FULL-RESPONSE-RUN/NEXT32` — live-gated; packet-v4 refresh đã đạt ở checkpoint mới phía trên.** Chạytrain32 là taskgated riêng, cầnmetadata/quota/admission mới vàclaim trước launch. [Report](../2026-12-06/reports/104731-916406-next-response-budget-prep.md) · [Notebook29](../../notebooks/29_next_response_budget.ipynb) · [Verification](../../data/processed/audits/2026-12-06/104731-916406-next-response-budget-prep/verification.json).
<!-- NEXT-PACKET-END -->

<!-- AUX-GUARD-BEGIN -->
**FULL-RESPONSE-AUX-GUARD/PREP DONE — phạm vi offline, 06/12/2026.** Mỗi HEAD/GET được đếm vào cap phụ và shared HTTP counter; journal được ghi bền vững trước khi gửi. Hết cap, timeout hoặc lỗi sẽ dừng; không hoàn lại lượt, tự retry hoặc theo redirect. Setup metadata/catalog đã dùng guard; chẩn đoán Ollama dùng HEAD + GET trực tiếp.

**Kiểm chứng:** 831 tests PASS / 6,70s (36 tests mới); Notebook28 clean Run All 5 code cells / 0 lỗi / 4 bảng / 2,553s; CLI khớp notebook, 3 probes và visual QA PASS. 833 file dữ liệu/response/audit cũ cùng 74 file code/config/test đã kiểm giữ nguyên hash. Không gọi model hoặc metadata thật; actual train40 vẫn **204/cap203 HTTP — FAIL1**.

**Bước sau guard:** packet32 đã được chuẩn bị offline ở checkpoint mới phía trên; chưa launch. Packet tiếp tục phải qua live gates. Guard hiện là interface per-process, không chặn chương trình ngoài. [Report](../2026-12-06/reports/101744-973699-auxiliary-http-guard-prep.md) · [Notebook28](../../notebooks/28_auxiliary_http_guard.ipynb) · [Verification](../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/verification.json).
<!-- AUX-GUARD-END -->

<!-- GIT04-BEGIN -->
**GIT-04 DONE:** PR [#6](https://github.com/Thanh-xyz/pear/pull/6) đã merge bằng Thanh-xyz 2026-12-06T03:17:05Z; content `8e1c3d0`, PRhead `398d633`, merge `d10e350`. Local main fast-forward đúng merge, working tree sạch trước task guard; 70 file code/config/test giữ nguyên hash. GitHub không báo CI checks. Guard sau merge chỉ local. [Report](../2026-12-06/reports/101509-795851-git-train40-publish-merge.md).
<!-- GIT04-END -->

<!-- STATUS-CHECK-BEGIN -->
**PROGRESS-CHECK DONE — checkpoint đầu phiên 06/12/2026 (ưu tiên đã được thay bằng kết quả guard phía trên):** đã đối soát 70 train IDs/9 sources/9 review ledgers, 373 lượt so SHA256 trên 365 file không lệch. Ba mục trạng thái lỗi thời đã được đồng bộ; chưa triển khai task kỹ thuật mới. Tại thời điểm kiểm tra, guard còn TODO; nay đã đạt theo checkpoint mới phía trên, tiếp đến packet mới và grader follow-up. Còn 1.938 train / 493 val / 494 test; không restart batch40. [Report kiểm tra](../2026-12-06/reports/100516-850331-progress-next-task-check.md) · [Verification](../../data/processed/audits/2026-12-06/100516-850331-progress-next-task-check/verification.json).
<!-- STATUS-CHECK-END -->

<!-- TRAIN40-HANDOFF-BEGIN -->
**FULL-RESPONSE-RUN — train40 collection/review/audit đã hoàn tất; budget phụ FAIL1, task tổng PARTIAL.**120generations/200nativeHTTP đúng cap;auxiliary4/cap3 nên tổng204/cap203. Audit mới40READY,union70trainREADY;nhãn0:35/1:34/2:1. RAMmin8852.8MiB/0memorystop. [Report](../2026-12-05/reports/150838-633639-full-response-train40.md) · [Verification](../../data/processed/audits/2026-12-05/150838-633639-full-response-train40/verification.json). Không restart invocation đã đóng.
<!-- TRAIN40-HANDOFF-END -->

Cập nhật ngay sau mỗi kết quả mới, gồm PARTIAL/FAIL/BLOCKED. [Progress](progress.md) · [Lộ trình](project.md).

**Mốc trước: FULL-RESPONSE-BUDGET/PREP DONE offline**, run [144727-716013-full-response-budget-prep](../2026-12-05/reports/144727-716013-full-response-budget-prep.md). Pin40trainIDs/39groups,10/source,overlap0 với pilot;795tests/Notebook26/native dry-run vàbudgetprobesPASS. **Đợt PREP không generation/API.** PR [#5](https://github.com/Thanh-xyz/pear/pull/5) đãmerge bằng Thanh-xyz trước task này, main `afc3412`.

## Ưu tiên tiếp theo

1. **`LABEL-01/FULL-DATASET` — ưu tiên cao nhất.** Hiện 113/2.995 nhãn, 2.882 unknown; còn 8.634 slots chưa thu trên 2.878 IDs và 4 responses unresolved đã lưu cần quy trình riêng (3 incomplete + 1 vector; unknown theo split: 1.895 train / 493 val / 494 test). Tiếp tục cùng canonical job/whole groups/seed42/contract; giữ 351 physical records đã có. Recovery implementation/audited apply đã DONE; không lặp PREP/recovery đã nghiệm thu. [Plan và lệnh resume](plans/resumable-label-collection.md).
2. **Thu/chấm/review/export từng chunk hữu hạn.** Tối đa8IDs/24generations/41 physical HTTP (cap48), output81.920, modeledcap$0,64, deadline1.800s;1worker và1RPM/cloudmodel. Cumulative caps của job là nguồn chuẩn, không tạo root/job mới để reset. Dừng429/cooldown/auth/model/usage/error/RAM/deadline; unknown reset/uncertainPOST phải đối soát thủ công. Hiện không provider rejection/cooldown/manual block. Free evidence phải còn hạn24h; sau hạn, xác minh Billing bằng browser rồi pin bằng chứng mới cùng organization/project. Không chờ old packet quota attestation để chạy protocol mới.
3. **Sau full labels mới mở rộng EDA/baseline/router.** DATA follow-up vẫn chờ8IDs/scopehash/source evidence; R1rules/tree DONE scoped train70. R2/R3 hoãn theo ưu tiên LABEL toàn bộ; chưa có heldout outputs/metrics. Không mở router mới để thay phần collection còn thiếu.

## Trạng thái task

| Task ID | Tuần | Trạng thái | Bằng chứng / phần còn |
|---|---|---|---|
| GIT-05 |02|DONE — PR#7/merge2aee1fd|61files/1094PASS;main đồngbộ, continuationlocal |
| GIT-06 |02/03|DONE — PR#8/merge31e5c78|41files/1208PASS;main=origin/main;GitHub không báo CI checks. [report](../2026-12-07/reports/102057-247763-git-pr-merge-closeout.md) |
| GIT-04 |02|DONE — PR#6 / merge d10e350|Đã push/merge batch train40 và tracking; [report](../2026-12-06/reports/101509-795851-git-train40-publish-merge.md) |
| PROGRESS-CHECK |02|DONE — 06/12/2026|Đối soát artifact/hash; sửa 3 mục trạng thái lỗi thời; [report](../2026-12-06/reports/100516-850331-progress-next-task-check.md) |
| GIT-03 | Chung | DONE | PR#5merged bằngThanh-xyz,mainafc3412 |
| DOCS-04 | Chung | DONE | Ngoàicùng4file,lịch sửgiữtronghistory |
| PILOT-01-GROQ-V2-RUN |02|DONE — train30|[V2 report](../2026-12-05/reports/110654-731957-groq-v2-qualification27.md),reviewed30READY;khôngrerun |
| FULL-RESPONSE-BUDGET/PREP |02|DONE — offline|40 IDs / 39 nhóm / 10 câu mỗi nguồn,scope/caps/dryrun/probes/Notebook26/795testsPASS |
| FULL-RESPONSE-RUN |02|FAIL_CLOSED — data DONE; budget FAIL1|120 completed/reviewed;70trainREADY;204/cap203HTTP là lỗi lịch sử đã đóng, không rerun để xóa lỗi|
| FULL-RESPONSE-AUX-GUARD/PREP |02|DONE — offline|831tests/Notebook28/CLI3probes/hash833/visualPASS;không API |
| FULL-RESPONSE-BUDGET/NEXT |02|DONE — offline|PREP lịch sử đạt; packet-v2 nay superseded sau grader v3, chưa liveadmitted |
| FULL-RESPONSE-BUDGET/NEXT-REFRESH |02|DONE — offline|Packet-v4/9originaldecisions;940tests/native3/probe/Notebook31/reviews/visual/hashPASS;chưaliveadmitted |
| FULL-RESPONSE-NEXT/ADMISSION-FIX |02|DONE — implementation/QA offline|5legacy+5integration gaps đóng;138targeted/Notebook33; live gate theo PROVIDER-ATTESTATION riêng|
| FULL-RESPONSE-NEXT/ADMISSION-FIX/QUOTA-PROOF |02|BLOCKED_PROVIDER_EVIDENCE — reference DONE|Official120Bcounts/Notebook34 đã xong; thiếu provider framing/quota, không lặp tokenizer|
| FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-EVIDENCE |02|DONE — bounded metadata evidence|2GET/2×200;19mockchecks/Notebook35/QA;19quotaheadersabsent, không liveadmission |
| FULL-RESPONSE-NEXT/ADMISSION-FIX/PROVIDER-ATTESTATION |02|BLOCKED_EXTERNAL_EVIDENCE — legacy packet only|Native framing/fullinput, dailyremaining/reset/pool/concurrentorgusage; reconcile2spentHTTP trước live |
| FULL-RESPONSE-RUN/NEXT32 |02|BLOCKED_BEFORE_DISPATCH|Launcherđãsửaoffline; chưarealquota admission,0API/claims; giữpacket32 |
| LABEL-01-GRADER-FOLLOWUP |02|DONE — offline, 7unsupported giữ review|12records triaged:5automatic/7review_required;derived210/sharedjoin70/Notebook30PASS |
| LABEL-01 |02|PARTIAL — 113 nhãn thực|351 physical records / 117 triples; 2.882 unknown, gồm 4 unresolved và 2.878 IDs chưa thu; chưa full LABEL. |
| LABEL-01/FULL-DATASET |02|PARTIAL_READY_TO_CONTINUE — 113/2995|2.882 unknown; 8.634 pending slots, không block/cooldown. [Report](../2026-12-08/reports/133752-495347-label-collection-continuation.md) |
| LABEL-01/RESUMABLE-COLLECTION/UNSENT-RECONCILIATION |02|DONE scoped — audited apply + live resume|34tests/QA4P1closed;1event,94oldresponses/counters/36pins giữ nguyên;23responses mới,Notebook46 clean. [Report](../2026-12-07/reports/221656-958167-unsent-reconciliation.md) |
| LABEL-01/RESUMABLE-COLLECTION |02|DONE —implementation +2livechunks|1.351tests/QA/Notebook44 đạt;27responses mới/47HTTPall200; còn full collection là task phía trên. |
| LABEL-01/TRAIN70-EXPORT |02|DONE — development70|70labels/210targets/0unknown;Notebook42/CLI parity vàhash đạt. [report](../2026-12-07/reports/140503-319987-partial-task-closeout.md) |
| EDA-01-ROUTING |02|PARTIAL — train70 DONE; fullcoverage BLOCKED|Diagnostic70+qualitative21 hoàn tất; chờ labels mới; không rerun train70|
| EDA-01-ROUTING/TRAIN70-DIAGNOSTIC |02|DONE — offline train70|70IDs/69groups/210responses,audit+11CSV,Notebook36/QA/hash/visual đạt; [report](../2026-12-07/reports/081736-971191-train70-routing-diagnostic-closeout.md) |
| EDA-01-ROUTING/QUALITATIVE |02|DONE — 21 ví dụ train|10/10/1/0;21question-onlyobservations,Notebook37/1.139tests/QA/visual/hash đạt; [report](../2026-12-07/reports/082648-380944-train70-qualitative-examples.md) |
| DATA-OPEN-ITEMS/RECONCILE |01|DONE — scoped, QA PASS|18pins/2excludedcases/8IDs missing; hồsơhuman scopehashchưapin |
| ROUTER-01/INTERFACE-SIMULATOR-PREP |03|DONE — scoped PREP|Notebook38 6/0/9 tables; B2 replay parity on 70 train; independent QA/static render PASS. No fitted router/heldout. [report](../2026-12-07/reports/084327-005618-router-simulator-preparation.md) |
| ROUTER-01/FEATURES-PREP |03|DONE — scoped PREP|22 fixed text-only features; Notebook39 7/0/7 tables; 1,540-value independent QA/static render PASS. No predictive claim. [report](../2026-12-07/reports/084327-005863-question-features-preparation.md) |
| BASELINE-01 |02|BLOCKED_HELDOUT_RESPONSES|Code/baselines train70 có sẵn; thiếu493val/494test reviewed outputs theo protocol|
| ROUTER-01/R1-DEVELOPMENT |03|DONE scoped — fixed rules/train70|R1 61/70 vs B1 67/70; independent actual QA, Notebook40 clean Run All/root visual review, fullsuite 1,264 PASS; no tuning/heldout. [plan](plans/r1-rule-development.md) · [report](../2026-12-07/reports/105225-838134-r1-rule-development.md) |
| ROUTER-01/R1-TREE-DEVELOPMENT |03|DONE scoped — train70 diagnostic|63/70 in-sample,50/70 GroupOOF;1287tests/Notebook41/independentQA đạt. [report](../2026-12-07/reports/134616-563024-r1-tree-development-closeout.md) |
| ROUTER-01 |03+|TODO|R1/R2/R3,baseline vàlabels phù hợp |
| DATA-02-IR / DATA-05-FOLLOWUP |01|BLOCKED_INPUT_EVIDENCE|Thiếu8IDs/scopehash;2MATHcases đãexcluded; giữ unresolved source ambiguity|

**Yêu cầu Kaggle ghi nhận 07/12:** khi đến task huấn luyện, ưu tiên notebook `.ipynb` chạy Kaggle và export checkpoint để nạp local. Kế hoạch hiện dùng Qwen2.5:3B cho inference; phần train router R4/PhoBERT ở tuần04 chưa thực hiện. Không tạo weights hoặc chuyển sang fine-tune Qwen trong đợt EDA này.

## Quy tắc tiếp tục

[Plan model](plans/free-model-integration.md), [pilot](plans/groq-pilot.md), [grader checklist](checklists/grader-pilot-checklist.md). LocalQwen2.5:3B→Groq20B→Groq120B;OpenRouterfreeopt-inriêng,khôngsilentfallback. Billedfeeunknown/null,publicmodeledcostbáoriêng. Task/checkpointcũở[history](history/next-steps-before-layout-2026-12-05.md);khôngdùngTODOcũ làmhiệntrạng.

PR#8 đã merge simulator/features PREP và tiến độ train70 vào `main` tại `31e5c78`; working tree sạch tại thời điểm xác minh. [GIT-06 Publication](../2026-12-07/reports/102057-247763-git-pr-merge-closeout.md).
