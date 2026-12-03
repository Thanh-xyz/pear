# GIT-02 — push và merge main theo yêu cầu

- Ngày 2026-12-03, Asia/Ho_Chi_Minh; run `114145-154081-git-publish-merge`; coordinator, không delegate.
- Người dùng yêu cầu **push và merge main**, sau đó chỉ định **Thanh-xyz**. Đây là ủy quyền Git cho đợt này; không thay hạn chế API trảphí hoặc tiến độ nghiên cứu.
- Repo `Thanh-xyz/pear`, branch `data/math-gold-batch02`, base `main`; **IN_PROGRESS**.
- Tài khoản ban đầu chỉREAD/403; đã chuyển keyring sangThanh-xyz theo yêu cầu, xác minhADMIN/dryrunPASS. Không đọc/ghi token vào report hoặc thay .env/project keys. GitHub commands bỏ override token trong process, không đổi env chung.
- Code/test/config khớp hashes của full652PASS/5,98s; origin/main mới là mergePR#3 và tree bằngbaseHEAD cũ. Không chạy lại model/notebook/tests chỉ vì Git/prose; nếu code integration đổi mới phải kiểm lại.
- Chỉ stage code/config/registry/notebooks đãlưuoutput/reports/templates hiện hữu; `.env`, `.venv`, raw/interim/processed/responses giữignore. Localartifact links cần dữ liệu local để mở; không force-add toàn bộ data.

| Bước | Việc | Tiêu chí | Trạng thái |
|---|---|---|---|
| 1 | Fetch/identity/permission/scope | Thanh-xyz ADMIN, correctremote, no sourcehash drift | DONE |
| 2 | Secret/index/link/diff/codehash checks vàcommit | Explicitpaths, no ignored/secrets, verified652 | DONE |
| 3 | Push branch, PR, merge normal | No force/admin bypass; match reviewedhead/checks | IN_PROGRESS |
| 4 | Ghi handoff sau merge, sync main vàverify | Remote refs/ancestry/cleanworktree, report/templates khớp | TODO |

[Report](../2026-12-03/reports/114145-154081-git-publish-merge.md) · [Progress](progress.md) · [Next steps](next-steps.md). Các lỗi/quyền/checks nếu có phải giữ trace; không báo remote success khi chưa xác minh.

## Checkpoint commit/push

**GIT-02 IN_PROGRESS — đã commit và push nhánh bằng Thanh-xyz.** Commit `dff6b0d` gồm 133 file; remote `origin/data/math-gold-batch02` đã khớp. Secret scan 0 findings, 1.170 local links hợp lệ, code/config/tests khớp bản 652 tests PASS. Tiếp theo: tạo PR và merge vào `main`; chưa ghi nhận merge thành công. Không gọi model/API trả phí.  Bằng chứng: `data/processed/audits/2026-12-03/114145-154081-git-publish-merge/push-content-verification.json`.

## PR đã mở

PR #4 đã mở từ `data/math-gold-batch02` vào `main`; content commit `dff6b0d` đã push và xác minh. Merge còn dở; không gọi model/API trả phí.

Kiểm tra metadata từng FAIL do một khoảng trắng cuối dòng trong checkpoint report; đã sửa đúng dòng, kiểm lại trước commit. Code không đổi.
