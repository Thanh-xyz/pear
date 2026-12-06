# FULL-RESPONSE-AUX-GUARD/PREP — guard HTTP phụ

- Task/tuần/ownership: FULL-RESPONSE-AUX-GUARD/PREP / 02 / coordinator, không delegate.
- Ngày 06/12/2026, Asia/Ho_Chi_Minh; **DONE offline** sau GIT-04 DONE (PR#6,merge`d10e350`).
- Input: datasetV2/hash giữ nguyên; train40 actual204/cap203HTTP. Pin833file dữ liệu/response/audit cũ trong [protected-before](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/protected-before.json).
- [Report](../../2026-12-06/reports/101744-973699-auxiliary-http-guard-prep.md) · [Task board](../next-steps.md).

## Phạm vi và tiêu chí

| Bước | Việc | Tiêu chí | Trạng thái |
|---|---|---|---|
| 1 | Guard metadata với shared RunLimits + auxiliary cap, journal exclusive ghi trước dispatch | TừngHEAD/GET tiêu1slot; fail/timeout giữ spent; không redirect/retry ẩn; hếtcap khôngsend | DONE |
| 2 | Port setup metadata và thay chẩn đoán OllamaCLI bằng HEAD+GET trực tiếp | Validate limits/output trước request; cùngcounter; khôngsubprocess; boundedcatalogpages | DONE |
| 3 | Mock regression và offline accounting CLI/notebook dùng chung | Fixture200native+2preflight+HEAD/GET dưới203chặnGET cuối; timeout/deadline/journalfailure/concurrency | DONE |
| 4 | Fullpytest, notebook sạch, hash/link/diff/read-back vàtracking | Dữliệucũkhôngđổi; giữFAIL1cũ; chưa packet/generation mới | DONE |

Interface này là per-process, không sandbox chặn HTTP từ chương trình ngoài hoặc dịch vụ quota cross-process. Futurepacket phải dùngguard chung và one-timeclaim/reconciliation của chính packet; không chạy lại launcher train40 cũ hoặc resetnamespace. Giới hạn cần nêu rõ khi bàn giao, không coi mockPASS là đã live-admitted.

Notebook28 là giao diện kiểm offline; CLI cũng gọi chungrun_offline_audit. Tất cảnetwork trongverification/mock bịchặn. Không sửa model/prompts/labels, không productionlabels hoặc benchmark. Sau guardđạt tasktiếp làFULL-RESPONSE-BUDGET/NEXT, chưa launch.

Checkpoint: targeted67PASS/1,05s;fixture mới200native+2preflight+HEADchặnGETcuối,spent203không204. Patch lần đầu bị từ chối doformat,hếtwrite0đãkiểmtrướcretry;khôngrollback. Fullsuite/notebook/hash-finalcònmở.

Checkpoint: full831testsPASS/6,70s (36mới). Optionalnbconvertexporterthiếu trước khistartkernel;recoverydùngnbclienthiệncóvàHTMLtừoutput,khôngcài dependency. Notebook/visual/hash-finalcònmở.

FinalcheckpointDONEoffline:831testsPASS/6,70s;Notebook28clean5code/0errors/4tables/2,553s;CLIparity3/3probes vàvisualPASS;833protectedhashes/0drift. Nextpacket chưa chuẩn bị/launch. [Verification](../../../data/processed/audits/2026-12-06/101744-973699-auxiliary-http-guard-prep/verification.json).
