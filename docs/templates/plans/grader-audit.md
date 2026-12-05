# LABEL-01-GRADER-PREP — audit bộ chấm offline

- Task/tuần/writer: LABEL-01-GRADER-PREP / 02 / coordinator; không delegate.
- Run `095045-696061-grader-offline-audit`, 2026-12-03, Asia/Ho_Chi_Minh; **DONE — offline**.
- Chỉ offline; không gọi model/API, không sửa dataset/gold/registry/split/old logs/notebooks. Giữ `parse_number` legacy vì adapter dữ liệu đang dùng; output model được chấm bằng đường strict riêng.
- [Report](../../2026-12-03/reports/095045-696061-grader-offline-audit.md) · [Progress](../progress.md) · [Next steps](../next-steps.md).

## Phạm vi

Tạo fixture ID/hash tính tay cho số/MCQ/expr: supported correct/wrong, ambiguous/missing final, malformed và unsupported. Lưu code/hash trước sửa và kết quả trước/sau. Sửa lỗi đã tái hiện tại grader, giữ nhãn routing và generation config. Thêm diagnostics để phân biệt incorrect với không chấm được; không tự coi unknown là model sai. Không tự chứng nhận symbolic equivalence khi thiếu verifier, hoặc diễn giải locale/unit theo ngữ cảnh chưa có.

Test shared label join/baseline propagation bằng fixtures; notebook là giao diện chính, Run All sạch/network guard, seed/hash/bảng/hình. Realpilot vẫn0response, không nhãn/benchmark. Chuẩn bị checklist kiểm tay khi có pilot; không báo đã làm review đó.

| Bước | Việc | Tiêu chí | Trạng thái |
|---|---|---|---|
| 1 | Đọc bàn giao/Git và pin trước sửa | baseline hashes + initial probes | DONE |
| 2 | Fixtures, diagnostics, local fixes và tests | Có ID/hash/evidence; không đổi parse_number legacy | DONE |
| 3 | Audit CLI/Notebook17/integration | Run All sạch, unknown không thànhlabel3, visualQA PASS | DONE |
| 4 | Full tests/report/templates/hash/link/diff | 211protected hashes/1112links/0broken/diff/read-back PASS | DONE |

## Hợp đồng sau sửa

`grade` trả tuple nullable: (pred,True/False) chỉ khi có verdict đã kiểm, (None,None) khi chưa chấm được. Diagnostics giữ candidate/status/method/version. Numeric exactrational; canonical pred có thể là phân số thay vì decimal. Không tolerance hoặc tự đoán dấu phân nhóm một dấu chấm/phẩy với ba chữ số; ambiguous/unit/unsupported giữ unknown. Source `parse_number`, `_latex_to_plain`, `numbers_equal` không đổi AST. `exprs_equal` là helper legacy; đường grade strict không tự dùng backend symbolic optional chưa pin.

Runner ghi grader version và count ungraded riêng; console accuracy chỉ trên graded observations, không phải full-scope benchmark. Existing shared join giữ unknown hoặc block logged-grade mismatch, không tự relabel. Mọi verdict/format thay đổi từ log cũ cần regrade/review có trace; không tự re-infer hoặc ghi đè.

Manual checklist ở [grader-pilot-checklist.md](../checklists/grader-pilot-checklist.md) mới PREPARED ONLY. V2/model logs/labels không đổi; giới hạn này không được chuyển thành DONE cho nhãn hoặc benchmark thật.

## Kết quả cuối

93/93syntheticcontracts PASS (31correct/11incorrect/51unknown); full649PASS/5,91s,112tests mới. Notebook17 externalcleankernel7cells/0errors/8tables/1PNG/2,102s, runtimeguard/visualQA PASS. Giữ hash211/211tệp bảo vệ,6function AST bất biến, links1112/0broken,diffPASS. Three allowed code edits được lưu bản trước, không ghi đè dữ liệu/gold/logs. Manual review/labels/modelbenchmark chưa làm; actualpilot30assigned0/unknown30/results0. Tuần02 vẫnPARTIAL.
