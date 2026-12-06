# FULL-RESPONSE-AUX-GUARD/PREP — DONE offline

- Run `101744-973699-auxiliary-http-guard-prep`, tuần02, ngày 06/12/2026, Asia/Ho_Chi_Minh; coordinator thực hiện, không delegate.
- Bắt đầu sau GIT-04 DONE: PR#6, merge `d10e350356e14aff1a2ca17f6ead38f44d253814`.
- **DONE phạm vi guard/preparation offline.** Chưa tạo packet mới, live-admission hoặc collection mới.
- [Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Week02](../../templates/weeks/week02.md) · [Plan](../../templates/plans/auxiliary-http-guard.md).

## Triển khai thực tế

`src/auxiliary_http.py` thêm `AuxiliaryHttpClient`. Mỗi metadata HEAD/GET tiêu một slot phụ và một slot shared RunLimits trước khi gửi. Journal exclusive ghi, flush và fsync reservation trước transport; không thể mở lại cùng journal để reset lượt. Timeout được giới hạn bởi deadline. Non-200, lỗi transport hoặc journal sẽ dừng shared run và giữ nguyên reservation.

Client chỉ cho các route metadata đã khai báo: Ollama loopback, catalog GET của Groq/Gemini. Không chạy subprocess, tự retry hoặc theo redirect. Journal không ghi headers, key, query, response body hoặc exception text.

`ollama_status()` gửi HEAD heartbeat rồi GET `/api/ps`, đếm hai request riêng. `scripts/check_setup.py` trước đó gọi Ollama tags trước khi kiểm limits; nay kiểm limits/output trước mọi metadata, yêu cầu journal và cap phụ, dùng cùng counter với generation. Gemini catalog được phân trang có giới hạn, mỗi page tiêu một slot. Native Groq metadata/generation trong llm_client và RunLimits giữ nguyên.

CLI `scripts/audit_auxiliary_http.py` chỉ có chế độ offline. Notebook28 gọi chung `run_offline_audit`. Fixture pin 200 native + 2 preflight + HEAD + GET so với total cap203 / auxiliary cap3. Mock chỉ cho hai preflight và HEAD, rồi **chặn GET cuối trước transport tại 203/203**. Mô phỏng này không sửa kết quả train40 cũ: **actual204/cap203 HTTP — FAIL1**.

## Kết quả đã kiểm chứng

| Kiểm tra | Kết quả thực chạy |
|---|---|
| Targeted tests | 67 passed / 1,05s |
| Full suite | **831 passed / 0 failed / 6,70s**, gồm 36 tests mới |
| CLI với socket guard | 3/3 probes PASS; không request mạng/model thật |
| Notebook28 | Clean Run All từ `.venv/bin/python`: 5 code cells / 0 lỗi / 4 bảng HTML / 2,553s |
| CLI và notebook | Kết quả khớp, network guard runtime probe PASS |
| Visual QA | Đã xem ảnh Chrome headless từ HTML output đã lưu; 4 bảng đọc được, không clipping/overlap |
| Bảo toàn dữ liệu | **833 protected files**, 0 drift / 0 missing |
| Code sau full suite | 74 file source/config/test khớp hash đã kiểm |

Tests bao phủ HEAD+GET, auxiliary/shared caps, zero allocation, timeout/deadline, non-200/redirect/retry, lỗi journal/mở lại journal, concurrency, metadata trước limits, catalog pagination, CLI parity và không ghi đè output. Các lần lỗi vẫn giữ spent; cap exhaustion không gửi thêm HTTP.

833 file được pin gồm dataset versions, responses, audits ngày05/12 và PROGRESS-CHECK đầu ngày06/12. Dataset V2 giữ SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`. Audit 70 train IDs, 9 sources và các review ledgers giữ nguyên. Không có response, gold review, production labels, benchmark hoặc router training mới.

Kernel do NotebookClient sở hữu đã đóng theo context. Không model/live-metadata HTTP trong task guard; các lượt GitHub network thuộc GIT-04 trước đó, không tuyên bố toàn phiên có 0 HTTP.

[Targeted tests](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/tests-targeted-first.json) · [Full suite](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/tests-full.json) · [CLI probes](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/offline-cli.json) · [Notebook execution](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/notebook-execution.json) · [Visual QA](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/visual-qa.json) · [Protected pins](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/protected-before.json) · [Final verification](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/verification.json).

## Recovery và giới hạn

Patch đầu bị từ chối do format. Đã đọc lại ba target files và xác nhận chúng chưa tồn tại, không có write từ patch lỗi, rồi mới sửa và áp dụng. Targeted tests đạt ở lượt chạy đầu.

Optional exporter nbconvert không có trong `.venv`; lỗi import xảy ra trước khi khởi kernel. Không cài thêm dependency: dùng nbclient có sẵn để execute, rồi render trực tiếp HTML tables/streams đã lưu. Failure/recovery artifacts được giữ riêng. Full suite đạt ở lượt đầu, không chạy lại chỉ vì đổi prose/output.

Guard là **interface per-process**, không phải sandbox mạng hệ thống, bộ chặn CLI ngoài hoặc dịch vụ quota cross-process. Launcher train40 cũ là bằng chứng bất biến, không sửa/chạy lại. Packet tiếp theo phải nối mọi metadata/diagnostic qua guard; dùng chung limits hoặc các allocation đã pin có tổng trong cap; có claim exclusive và đối soát spent/receipts. Không reset namespace. Giá/quota/billing hiện tại chưa kiểm, giữ unknown/null.

## Bàn giao và Git

Đã cập nhật dashboard/progress/next-steps/week02/plan/index: guard DONE offline; `FULL-RESPONSE-BUDGET/NEXT` TODO ưu tiên1, chưa chuẩn bị/launch. Tuần02 vẫn PARTIAL, thiếu coverage cho 1.938 train / 493 val / 494 test. Tuần01/03 không tích thêm checklist vì chưa có kết quả mới thuộc phạm vi đó.

Thêm guard module, offline CLI, test fixture/tests và Notebook28; sửa các đường auxiliary trong check_setup cùng tài liệu bàn giao. Không đổi model/config/prompts/dataset. PR#6 trước đó đã push/merge bằng Thanh-xyz, local main ở `d10e350`. **Guard và bàn giao sau merge chỉ local, chưa stage/commit/push.** Kết quả kiểm link/hash/diff/secret/read-back cuối nằm trong verification.

Kiểm cuối: 833 protected files và 74 file code/config/test khớp hash; kiểm navigation trên 169 file Markdown và toàn bộ notebook, không link thiếu. Secret scan trên 289 file tracked/untracked hợp lệ không có key thật hoặc credential pattern; `.env` vẫn ignored. `git diff --check` PASS, index trống, main giữ `d10e350`. Không lặp full suite sau khi chỉ đổi prose/output.
